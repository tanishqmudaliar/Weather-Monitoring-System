"""Password-protected, read-only views of Weather's two private event logs."""
import hashlib
import json
import os
import stat
import secrets
import tempfile
import time
from getpass import getpass
from pathlib import Path

from flask import Blueprint, abort, redirect, render_template, request, send_file
from werkzeug.security import check_password_hash, generate_password_hash

from deploy import Conflict, deployment_lock
from deploy_config import STATE
from log_history import read_events, timeline

SITE = "https://tanishqmudaliar.pythonanywhere.com"
COOKIE = "__Host-weather-logs"
LIFETIME = 15 * 60
FILES = {"/deployment-log": "history.log", "/runtime-log": "runtime.log"}
PAGE_SIZE = 25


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


def open_log(state, name):
    # File names only come from FILES. Never accept paths from query parameters.
    path = state / name
    if path.is_symlink():
        abort(503)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    stream = os.fdopen(os.open(path, flags | getattr(os, "O_BINARY", 0)), "rb")
    if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
        stream.close()
        abort(503)
    return stream


def dashboard(state):
    logs = []
    skipped = 0
    for name in ("history.log", "runtime.log"):
        try:
            with open_log(state, name) as stream:
                entries, invalid = read_events(stream)
        except FileNotFoundError:
            entries, invalid = [], 0
        logs.append(entries)
        skipped += invalid
    deployments, starts = timeline(*logs)
    runtime = request.path == "/runtime-log"
    items, other = (starts, deployments) if runtime else (deployments, starts)
    linked_pages = {entry.anchor: index // PAGE_SIZE + 1 for index, entry in enumerate(other)}
    pages = max(1, (len(items) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(pages, max(1, request.args.get("page", 1, type=int)))
    offset = (page - 1) * PAGE_SIZE
    matched = sum(bool(item.related) for item in items)
    unchanged = sum(item.title == "Already running" for item in deployments)
    return render_template(
        "logs.html", rows=items[offset:offset + PAGE_SIZE], total=len(items),
        matched=matched, unchanged=unchanged, skipped=skipped, page=page, pages=pages,
        linked_pages=linked_pages, filename=FILES[request.path], runtime=runtime,
    )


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
            if request.args.get("download") == "1":
                name = FILES[request.path]
                try:
                    stream = open_log(state, name)
                except FileNotFoundError:
                    abort(404)
                return send_file(stream, mimetype="text/plain", as_attachment=True,
                                 download_name=name, conditional=False, etag=False)
            return dashboard(state)
        except (Conflict, OSError, ValueError, KeyError, TypeError):
            abort(503)

    app.register_blueprint(logs)


if __name__ == "__main__":
    first = getpass("New log viewer password (16-128 characters): ")
    if first != getpass("Confirm password: "):
        raise SystemExit("Passwords differ. Nothing changed.")
    set_password(first)
    print("Password saved. Previous log viewer sessions have expired.")
