"""Weather deployment boundary. Never mutate a checkout on worker startup."""
import hmac
import os
import re
import subprocess
import time
from contextlib import contextmanager
from datetime import datetime, timezone

from flask import jsonify, request

from deploy_config import BRANCH, REPOSITORY, ROOT, STATE, WSGI


class Conflict(Exception):
    """Deployment refusal with a diagnostic for the private history."""


def git(root, *args):
    return subprocess.run(
        ["git", *args], cwd=root, check=True, timeout=30,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    ).stdout.strip()


@contextmanager
def deployment_lock(state):
    # Both APIs release the lock if the process dies, including during reload.
    with (state / "deploy.lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except PermissionError:
                raise Conflict("Deployment in progress") from None
        else:
            import fcntl
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Conflict("Deployment in progress") from None
        yield


def record(path, revision, event):
    line = f"{datetime.now(timezone.utc).isoformat()} {revision or 'unknown'} {event}\n"
    with open(path, "a", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as log:
        log.write(line)
        log.flush()
        os.fsync(log.fileno())


def update(root, wsgi, state, target, running):
    if not wsgi.is_file() or not os.access(wsgi, os.W_OK):
        raise Conflict("Check WSGI configuration")
    if git(root, "rev-parse", "--abbrev-ref", "HEAD") != BRANCH:
        raise Conflict("Checkout must be on master")
    if git(root, "status", "--porcelain", "--untracked-files=normal"):
        raise Conflict("Server checkout has local changes")
    git(root, "fetch", "--no-tags", "origin", f"refs/heads/{BRANCH}")
    if git(root, "rev-parse", "FETCH_HEAD") != target:
        raise Conflict("Tested revision is no longer the tip of master")
    if git(root, "rev-parse", "HEAD") != target:
        try:
            git(root, "merge-base", "--is-ancestor", "HEAD", target)
        except subprocess.CalledProcessError as exc:
            if exc.returncode == 1:
                raise Conflict("Checkout cannot fast-forward") from None
            raise
        if git(root, "diff", "--name-only", "HEAD", target, "--", "requirements.txt"):
            # The operator creates this receipt after installing and checking the exact file.
            receipt = state / "requirements.blob"
            expected = git(root, "rev-parse", f"{target}:requirements.txt")
            if not receipt.is_file() or receipt.read_text().strip() != expected:
                raise Conflict("Prepare the updated requirements before deployment")
        git(root, "merge", "--ff-only", "--no-overwrite-ignore", target)
        if git(root, "rev-parse", "HEAD") != target:
            raise Conflict("Unexpected checkout revision")
    elif running == target:
        return "already running"
    record(state / "history.log", target, "requesting reload")
    os.utime(wsgi, None)
    return "reload requested"


def register_deployment(app, root=ROOT, wsgi=WSGI, state=STATE):
    running = None
    if (root / ".git").exists():
        try:
            running = git(root, "rev-parse", "HEAD")
        except (OSError, subprocess.SubprocessError):
            app.logger.error("Cannot read worker revision")
    if state.is_dir():
        try:
            record(state / "runtime.log", running, "worker started")
        except OSError:
            app.logger.error("Cannot record worker startup")
    app.config["ASSET_VERSION"] = running[:12] if running else "dev"

    @app.get("/health")
    def health():
        return jsonify(status="ok", revision=running), 200, {"Cache-Control": "no-store"}

    @app.post("/github-webhook")
    def webhook():
        try:
            secret_path = state / "secret"
            if os.name == "posix" and (state.stat().st_mode | secret_path.stat().st_mode) & 0o077:
                return jsonify(error="Check private deployment permissions"), 503
            secret = secret_path.read_bytes().strip()
        except OSError:
            return jsonify(error="Deployment unavailable"), 503
        if not running or len(secret) < 32:
            return jsonify(error="Deployment unavailable"), 503
        if not request.is_json or not request.content_length:
            return jsonify(error="Expected JSON body"), 400
        if request.content_length > 2048:
            return jsonify(error="Payload too large"), 413
        body = request.stream.read(2049)
        if len(body) > 2048:
            return jsonify(error="Payload too large"), 413
        expected = "sha256=" + hmac.digest(secret, body, "sha256").hex()
        supplied = request.headers.get("X-Hub-Signature-256", "")
        if not hmac.compare_digest(expected.encode(), supplied.encode()):
            return jsonify(error="Invalid signature"), 403
        try:
            data = app.json.loads(body)
        except ValueError:
            return jsonify(error="Invalid JSON"), 400
        if not isinstance(data, dict) or set(data) != {"repository", "ref", "sha", "timestamp"}:
            return jsonify(error="Invalid payload fields"), 400
        target, stamp = data["sha"], data["timestamp"]
        if data["repository"] != REPOSITORY or data["ref"] != f"refs/heads/{BRANCH}":
            return jsonify(error="Unauthorized repository or branch"), 403
        if type(stamp) is not int or abs(int(time.time()) - stamp) > 300:
            return jsonify(error="Invalid deployment timestamp"), 403
        if not isinstance(target, str) or not re.fullmatch("[0-9a-f]{40}", target):
            return jsonify(error="Invalid revision"), 403

        history = state / "history.log"
        try:
            try:
                with deployment_lock(state):
                    record(history, target, "started")
                    result = update(root, wsgi, state, target, running)
                    record(history, target, result)
            except Conflict as exc:
                record(history, target, str(exc))
                return jsonify(error="Deployment conflict. Check private history"), 409
        except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
            try:
                record(history, target, f"failed {type(exc).__name__}")
            except OSError:
                app.logger.error("Cannot write deployment history")
            return jsonify(error="Deployment failed. Check private logs"), 500
        return jsonify(status="ok", revision=target, result=result)
