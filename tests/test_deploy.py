import hmac
import json
import os
import runpy
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from flask import Flask

import deploy
from deploy_config import ROOT

CLIENT = runpy.run_path(str(ROOT / ".github/deploy.py"))
KEY = b"temporary-fixture-only" * 2
REPO = "tanishqmudaliar/Weather-Monitoring-System"


class DeployTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.root = base / "checkout"
        self.origin = base / "origin"
        self.state = base / "state"
        self.state.mkdir(mode=0o700)
        self.secret = self.state / "secret"
        self.secret.write_bytes(KEY)
        self.secret.chmod(0o600)
        self.wsgi = base / "wsgi.py"
        self.wsgi.write_text("# preserved")
        os.utime(self.wsgi, (1000000000, 1000000000))
        deploy.git(base, "init", "-b", "master", "origin")
        self.start = self.commit(self.origin, "one")
        deploy.git(base, "clone", "--no-hardlinks", "origin", "checkout")
        self.target = self.commit(self.origin, "two")
        self.client = self.worker()

    def worker(self):
        app = Flask(__name__, template_folder=str(ROOT / "templates"),
                    static_folder=str(ROOT / "static"))
        app.testing = True
        deploy.register_deployment(app, self.root, self.wsgi, self.state)
        from app import home
        app.add_url_rule("/", view_func=home)
        return app.test_client()

    def commit(self, root, value, file="demo.txt"):
        (root / file).write_text(value)
        deploy.git(root, "add", file)
        deploy.git(root, "-c", "user.name=Test", "-c", "user.email=test@example.org",
                   "commit", "--no-gpg-sign", "-m", value)
        return deploy.git(root, "rev-parse", "HEAD")

    def post(self, key=KEY, raw=None, **changes):
        payload = dict(repository=REPO, ref="refs/heads/master",
                       sha=self.target, timestamp=int(time.time()))
        payload.update(changes)
        body = raw if raw is not None else json.dumps(payload).encode()
        headers = {"X-Hub-Signature-256": "sha256=" + hmac.digest(key, body, "sha256").hex()} if key else {}
        return self.client.post("/github-webhook", data=body, content_type="application/json", headers=headers)

    def unchanged(self):
        self.assertEqual(deploy.git(self.root, "rev-parse", "HEAD"), self.start)
        self.assertEqual(self.wsgi.stat().st_mtime, 1000000000)

    def test_reload_and_idempotence(self):
        self.assertEqual(self.post().json["result"], "reload requested")
        self.assertEqual(deploy.git(self.root, "rev-parse", "HEAD"), self.target)
        stamp = self.wsgi.stat().st_mtime
        self.assertGreater(stamp, 1000000000)
        self.assertEqual(self.wsgi.read_text(), "# preserved")
        self.assertEqual(self.client.get("/health").json["revision"], self.start)
        self.client = self.worker()
        self.assertEqual(self.client.get("/health").json["revision"], self.target)
        self.assertEqual(self.post().json["result"], "already running")
        self.assertEqual(stamp, self.wsgi.stat().st_mtime)
        for name in ("history.log", "runtime.log"):
            self.assertIn(self.target, (self.state / name).read_text())
        self.assertFalse(deploy.git(self.root, "status", "--porcelain"))

    def test_bad_metadata(self):
        for change in [dict(key=b""), dict(key=b"wrong"), dict(repository="owner/fork"),
                       dict(ref="refs/heads/main"), dict(timestamp=1), dict(timestamp=True),
                       dict(timestamp=int(time.time()) + 400), dict(sha="HEAD"), dict(sha=None)]:
            with self.subTest(change=change):
                self.assertEqual(self.post(**change).status_code, 403)
        for body in [b"[]", b"{", b"{}", b"null"]:
            self.assertEqual(self.post(raw=body).status_code, 400)
        self.assertEqual(self.post(extra=True).status_code, 400)
        self.assertEqual(self.post(raw=b"x" * 2049).status_code, 413)
        self.unchanged()

    def test_unconfigured(self):
        self.secret.write_bytes(b"short")
        self.assertEqual(self.post().status_code, 503)
        self.secret.unlink()
        self.assertEqual(self.post().status_code, 503)
        self.unchanged()

    def test_dirty(self):
        extra = self.root / "extra"
        extra.write_text("personal")
        self.assertEqual(self.post().status_code, 409)
        extra.unlink()
        local = self.root / "demo.txt"
        local.write_text("private")
        self.assertEqual(self.post().status_code, 409)
        deploy.git(self.root, "add", "demo.txt")
        self.assertEqual(self.post().status_code, 409)
        self.assertEqual(local.read_text(), "private")
        self.unchanged()

    def test_superseded_and_wrong_branch(self):
        self.commit(self.origin, "newer")
        self.assertEqual(self.post().status_code, 409)
        deploy.git(self.root, "checkout", "-b", "other")
        self.assertEqual(self.post().status_code, 409)
        self.unchanged()

    def test_diverged(self):
        self.start = self.commit(self.root, "local")
        self.assertEqual(self.post().status_code, 409)
        self.unchanged()

    def test_lock(self):
        with deploy.deployment_lock(self.state):
            self.assertEqual(self.post().status_code, 409)
        self.unchanged()

    def test_conflict_details_stay_private(self):
        with patch("deploy.update", side_effect=deploy.Conflict("private diagnostic")):
            response = self.post()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json, {"error": "Deployment conflict. Check private history"})
        self.assertIn("private diagnostic", (self.state / "history.log").read_text())
        self.unchanged()

    def test_missing_wsgi(self):
        self.wsgi.unlink()
        self.assertEqual(self.post().status_code, 409)
        self.assertEqual(deploy.git(self.root, "rev-parse", "HEAD"), self.start)

    def test_failed_touch_and_retry(self):
        with patch("deploy.os.utime", side_effect=OSError("sensitive")):
            response = self.post()
        self.assertEqual(response.status_code, 500)
        self.assertNotIn(b"sensitive", response.data)
        self.assertIn("failed OSError", (self.state / "history.log").read_text())
        self.assertEqual(self.post().json["result"], "reload requested")

    def test_fetch_failure(self):
        deploy.git(self.root, "remote", "remove", "origin")
        self.assertEqual(self.post().status_code, 500)
        self.unchanged()

    def test_dependency_guard(self):
        self.target = self.commit(self.origin, "Flask==3.1.3", "requirements.txt")
        self.assertEqual(self.post().status_code, 409)
        self.unchanged()
        blob = deploy.git(self.origin, "rev-parse", "HEAD:requirements.txt")
        (self.state / "requirements.blob").write_text(blob)
        self.assertEqual(self.post().status_code, 200)

    def test_actions_to_flask(self):
        paths = []

        def send(request, timeout):
            path = request.selector
            paths.append(path)
            if request.data:
                self.assertEqual(path, "/github-webhook")
                response = self.client.post(path, headers=dict(request.header_items()), data=request.data)
                self.assertEqual(response.status_code, 200)
            else:
                if paths.count("/health") == 2 and path == "/health":
                    self.client = self.worker()
                response = self.client.get(path)
            with response:
                self.assertEqual(response.status_code, 200)
                return response.data

        with patch.dict(os.environ, WEBHOOK_SECRET=KEY.decode(), GITHUB_SHA=self.target,
                        GITHUB_REPOSITORY=REPO, GITHUB_REF="refs/heads/master"), patch("time.sleep"):
            CLIENT["main"](send)
        self.assertEqual(paths, ["/github-webhook", "/health", "/health", "/",
                                 "/static/styles.css?v=" + self.target[:12],
                                 "/static/app.js?v=" + self.target[:12]])


class VerificationTests(unittest.TestCase):
    def test_reject_bad_live_results(self):
        target = "a" * 40
        good = json.dumps(dict(status="ok", revision=target)).encode()
        page = b'<h1>WeatherPro "/static/styles.css?v=aaaaaaaaaaaa"'
        for values, stage in [([b"{}"], "health"), ([good, b"<main>"], "homepage"),
                              ([good, page, b"old css"], "styles.css")]:
            with self.subTest(stage=stage), patch("time.monotonic", side_effect=[0] * (len(values)+3) + [5]), patch("time.sleep"):
                replies = iter(values)
                with self.assertRaisesRegex(SystemExit, stage):
                    CLIENT["verify"](target, lambda *_: next(replies), seconds=1)

    def test_webhook_rejected(self):
        def reject(*args):
            raise HTTPError("test", 409, "private details", {}, None)
        with patch.dict(os.environ, WEBHOOK_SECRET=KEY.decode(), GITHUB_SHA="a"*40,
                        GITHUB_REPOSITORY=REPO, GITHUB_REF="refs/heads/master"):
            with self.assertRaisesRegex(SystemExit, "HTTP 409"):
                CLIENT["main"](reject)
