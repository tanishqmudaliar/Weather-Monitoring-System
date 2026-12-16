"""Password-protected, read-only views of Weather's two private event logs."""
import hashlib
import json
import os
import re
import secrets
import tempfile
import time
from datetime import datetime, timedelta, timezone
from getpass import getpass
from pathlib import Path

from flask import Blueprint, abort, redirect, render_template, request
from werkzeug.security import check_password_hash, generate_password_hash

from deploy import Conflict, deployment_lock
from deploy_config import STATE

SITE = "https://tanishqmudaliar.pythonanywhere.com"
COOKIE = "__Host-weather-logs"
LIFETIME = 15 * 60
FILES = {"/deployment-log": "history.log", "/runtime-log": "runtime.log"}
IST = timezone(timedelta(hours=5, minutes=30))


# Never render arbitrary diagnostics, tracebacks, paths or commit messages.
LABELS = {
    "started": ("Started", "info"),
    "requesting reload": ("Requesting reload", "info"),
    "reload requested": ("Reload requested", "info"),
    "already running": ("Already running", "ok"),
    "worker started": ("Worker started", "ok"),
    "Server checkout has local changes": ("Local changes blocked deployment", "warn"),
    "Tested revision is no longer the tip of master": ("Superseded revision", "warn"),
    "Deployment in progress": ("Deployment in progress", "warn"),
}


def save(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        pending = Path(f.name)
        json.dump(data, f)
    try:
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def set_password(password, state=STATE):
    if not 16 <= len(password) <= 128:
        raise ValueError("Use 16 to 128 characters.")
    folder = state / "viewer"
    state.mkdir(mode=0o700, exist_ok=True)
    folder.mkdir(mode=0o700, exist_ok=True)
    if os.name == "posix" and (state.stat().st_mode | folder.stat().st_mode) & 0o077:
        raise PermissionError("Set both private directories to mode 700.")
    # The same atomic replace revokes every prior browser session on rotation.
    with deployment_lock(folder):
        save(folder / "access.json", {
            "password_hash": generate_password_hash(password, method="scrypt"),
            "sessions": {}, "failures": [],
        })


def events(path):
    # Bound disk reads even if history has grown for years. Ignore partial lines.
    try:
        with path.open("rb") as log:
            start = max(0, log.seek(0, os.SEEK_END) - 65536)
            log.seek(start)
            lines = log.read(65536).split(b"\n")[int(start > 0):-1]
    except FileNotFoundError:
        return []
    rows = []
    for line in reversed(lines[-100:]):
        try:
            stamp, revision, event = line.decode().rstrip("\r").split(" ", 2)
            when = datetime.fromisoformat(stamp).astimezone(IST)
        except (ValueError, OverflowError):
            continue
        if not re.fullmatch(r"[a-f0-9]{40}|unknown", revision):
            continue
        label, tone = LABELS.get(event, ("Failed" if event.startswith("failed ") else "Blocked", "warn"))
        rows.append((when.strftime("%d %b %Y"), when.strftime("%H:%M:%S"), revision[:12], label, tone))
    return rows


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def register_logs(app, state=STATE, site=SITE):
    logs = Blueprint("logs", __name__)
    access = state / "viewer" / "access.json"

    @logs.after_request
    def protect(response):
        response.headers.update({
            "Cache-Control": "private, no-store",
            # Keep Origin on same-site form posts so the browser can pass the CSRF check.
            "Referrer-Policy": "same-origin",
            "X-Robots-Tag": "noindex, nofollow",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src 'self'; "
                                       "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        })
        return response

    def signin(message=None, status=200):
        return render_template("logs.html", message=message, rows=None), status

    def submit(data, session_id, now):
        destination = "/runtime-log" if request.path == "/runtime-log" else "/deployment-log"
        if request.form.get("action") == "logout":
            data["sessions"].pop(session_id, None)
            save(access, data)
            response = redirect(destination, 303)
            response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="Strict")
            return response

        # One admin account. Share the attempt limit across workers and IPs.
        data["failures"] = [t for t in data["failures"] if t > now - 60]
        if len(data["failures"]) >= 5:
            return signin("Too many attempts. Try again in a minute.", 429)
        password = request.form.get("password", "")
        if not 16 <= len(password) <= 128 or not check_password_hash(data["password_hash"], password):
            data["failures"].append(now)
            save(access, data)
            return signin("Incorrect password.", 401)
        token = secrets.token_urlsafe(32)
        data["failures"] = []
        data["sessions"] = {k: v for k, v in data["sessions"].items() if v > now}
        data["sessions"][digest(token)] = now + LIFETIME
        save(access, data)
        response = redirect(destination, 303)
        response.set_cookie(COOKIE, token, max_age=LIFETIME, secure=True, httponly=True, samesite="Strict")
        return response

    @logs.route("/deployment-log", methods=["GET", "POST"])
    @logs.route("/runtime-log", methods=["GET", "POST"])
    def view():
        if not access.is_file():
            abort(404)
        if not request.is_secure or request.host_url.rstrip("/") != site:
            abort(403)
        session_id = digest(request.cookies.get(COOKIE, ""))
        now = time.time()
        try:
            if os.name == "posix" and any(p.stat().st_mode & 0o077 for p in (state, access.parent, access)):
                abort(503)
            if request.method == "POST":
                if request.headers.get("Origin") != site:
                    abort(403)
                if request.mimetype != "application/x-www-form-urlencoded":
                    abort(415)
                if not request.content_length or request.content_length > 2048:
                    abort(413)
                # Separate directory keeps login requests independent of the Git lock.
                with deployment_lock(access.parent):
                    return submit(json.loads(access.read_text()), session_id, now)
            data = json.loads(access.read_text())
            if data["sessions"].get(session_id, 0) <= now:
                return signin()
            path = state / FILES[request.path]
            if path.is_symlink():
                abort(503)
            return render_template("logs.html", rows=events(path))
        except (Conflict, OSError, ValueError, KeyError, TypeError):
            abort(503)

    app.register_blueprint(logs)


if __name__ == "__main__":
    first = getpass("New log viewer password (16-128 characters): ")
    if first != getpass("Confirm password: "):
        raise SystemExit("Passwords differ. Nothing changed.")
    set_password(first)
    print("Password saved. Previous log viewer sessions have expired.")
