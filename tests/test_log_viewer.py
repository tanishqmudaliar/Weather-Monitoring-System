import os
import secrets
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from deploy import record
from deploy_config import ROOT
from log_viewer import LIFETIME, SITE, register_logs, set_password


class LogViewerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name)
        self.password = secrets.token_urlsafe(24)
        self.app = Flask(__name__, template_folder=str(ROOT / "templates"))
        self.app.testing = True
        self.app.config["ASSET_VERSION"] = "a" * 12
        register_logs(self.app, self.state)
        self.client = self.app.test_client()
        self.deploy = SITE + "/deployment-log"
        self.runtime = SITE + "/runtime-log"

    def login(self, **fields):
        return self.client.post(self.deploy, headers={"Origin": SITE},
                                data=fields or {"password": self.password})

    def test_disabled_and_https(self):
        self.assertEqual(self.client.get(self.runtime).status_code, 404)
        set_password(self.password, self.state)
        self.assertEqual(self.client.get(self.deploy.replace("https:", "http:")).status_code, 403)
        self.assertEqual(self.client.post(self.runtime, headers={"Origin": "https://other.invalid"},
                                          data={"password": self.password}).status_code, 403)
        self.assertEqual(self.login(password="x" * 3000).status_code, 413)
        if os.name == "posix":
            (self.state / "viewer/access.json").chmod(0o644)
            self.assertEqual(self.client.get(self.runtime).status_code, 503)

    def test_private_views_and_logout(self):
        set_password(self.password, self.state)
        record(self.state / "history.log", "b" * 40, "already running")
        record(self.state / "history.log", "b" * 40, "failed <script>private data</script>")
        record(self.state / "runtime.log", "c" * 40, "worker started")
        for url in [self.deploy, self.runtime]:
            response = self.client.get(url)
            self.assertIn('type="password"', response.text)
            self.assertNotIn("Download history.log", response.text)
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertEqual(response.headers["Referrer-Policy"], "same-origin")
        self.assertEqual(self.login(password="wrong").status_code, 401)
        response = self.login()
        self.assertEqual(response.status_code, 303)
        for flag in ("HttpOnly", "Secure", "SameSite=Strict", "Path=/"):
            self.assertIn(flag, response.headers["Set-Cookie"])
        page = self.client.get(self.deploy)
        self.assertIn("Already running", page.text)
        self.assertIn("Failed", page.text)
        self.assertNotIn("private data", page.text)
        self.assertNotIn("cause unknown", page.text)
        self.assertIn("cause unknown", self.client.get(self.runtime).text)
        self.assertNotIn(self.password, (self.state / "viewer/access.json").read_text())
        token = response.headers["Set-Cookie"].split(";", 1)[0]
        self.assertEqual(self.login(action="logout").status_code, 303)
        replay = self.app.test_client(use_cookies=False)
        self.assertIn("Sign in", replay.get(self.runtime, headers={"Cookie": token}).text)

    def test_redirects_stay_on_the_selected_log(self):
        set_password(self.password, self.state)
        for path in ("/deployment-log", "/runtime-log"):
            for fields in ({"password": self.password}, {"action": "logout"}):
                response = self.client.post(SITE + path + "?next=https://other.invalid",
                                            headers={"Origin": SITE}, data=fields)
                self.assertEqual(response.status_code, 303)
                self.assertEqual(response.location, path)

    def test_expiry_rotation_and_paginated_history(self):
        set_password(self.password, self.state)
        self.login()
        self.assertIn("No events", self.client.get(self.runtime).text)
        with (self.state / "runtime.log").open("w") as out:
            for n in range(101):
                out.write(f"2026-01-01T00:00:00+00:00 {n:012x}{'a'*28} worker started\n")
        page = self.client.get(self.runtime).text
        self.assertEqual(page.count("cause unknown"), 25)
        self.assertIn("Page 1 of 5", page)
        self.assertIn("05:30:00", page)
        self.assertNotIn("000000000000", page)
        self.assertIn("000000000000", self.client.get(self.runtime + "?page=5").text)
        with patch("log_viewer.time.time", return_value=time.time() + LIFETIME + 1):
            self.assertIn("Sign in", self.client.get(self.runtime).text)
            self.assertNotIn("Content-Disposition", self.client.get(self.runtime + "?download=1").headers)
        set_password(secrets.token_urlsafe(24), self.state)
        self.assertIn("Sign in", self.client.get(self.runtime).text)
        self.assertEqual(self.login().status_code, 401)

    def test_download_requires_session_and_uses_fixed_filename(self):
        set_password(self.password, self.state)
        for url in (self.deploy, self.runtime):
            response = self.client.get(url + "?download=1")
            self.assertNotIn("Content-Disposition", response.headers)
            self.assertIn("Sign in", response.text)
        self.login()
        self.assertEqual(self.client.get(self.deploy + "?download=1").status_code, 404)
        for url, name in ((self.deploy, "history.log"), (self.runtime, "runtime.log")):
            contents = (name.encode() + b"\r\n") * 7500 + b"partial"
            (self.state / name).write_bytes(contents)
            with self.client.get(url + "?download=1&file=secret&page=2") as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, contents)
                self.assertEqual(response.headers["Content-Disposition"], "attachment; filename=" + name)
                self.assertIn("no-store", response.headers["Cache-Control"])
                self.assertEqual(response.mimetype, "text/plain")
        self.login(action="logout")
        self.assertNotIn("Content-Disposition", self.client.get(self.runtime + "?download=1").headers)

    def test_grouped_requests_and_linked_starts(self):
        set_password(self.password, self.state)
        self.login()
        rev = "a" * 40
        (self.state / "history.log").write_text(
            f"2026-01-01T10:00:00+00:00 {rev} started\n"
            f"2026-01-01T10:00:01+00:00 {rev} requesting reload\n"
            f"2026-01-01T10:00:02+00:00 {rev} reload requested\n"
            f"2026-01-01T11:00:00+00:00 {rev} started\n"
            f"2026-01-01T11:00:01+00:00 {rev} already running\n")
        (self.state / "runtime.log").write_text(
            f"2026-01-01T10:00:03+00:00 {'b'*40} worker started\n"
            f"2026-01-01T10:00:04+00:00 {rev} worker started\n"
            f"2026-01-01T11:00:08+00:00 {rev} worker started\n")
        deploy = self.client.get(self.deploy).text
        self.assertEqual(deploy.count("<article "), 2)
        self.assertIn("4.00 seconds", deploy)
        self.assertIn("/runtime-log?page=1#start-2", deploy)
        self.assertIn("Already running", deploy)
        runtime = self.client.get(self.runtime).text
        self.assertEqual(runtime.count("No matching reload was logged"), 2)
        self.assertIn("/deployment-log?page=1#request-1", runtime)
        self.assertIn("2.00 seconds", runtime)

    def test_late_worker_and_unknown_text(self):
        set_password(self.password, self.state)
        self.login()
        rev = "c" * 40
        (self.state / "history.log").write_text(
            f"2026-01-01T00:00:00+00:00 {rev} reload requested\ninvalid\n")
        (self.state / "runtime.log").write_text(
            f"2026-01-01T00:06:00+00:00 {rev} worker started\n")
        page = self.client.get(self.deploy).text
        self.assertIn("Start unconfirmed", page)
        self.assertIn("1 incomplete", page)

    def test_attempt_limit_shared_across_clients(self):
        set_password(self.password, self.state)
        for _ in range(5):
            self.assertEqual(self.login(password="wrong").status_code, 401)
        self.client = self.app.test_client()
        self.assertEqual(self.login().status_code, 429)
