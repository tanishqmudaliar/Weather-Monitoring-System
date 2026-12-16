"""Standard-library Actions client. Never print response bodies or credentials."""
import hmac
import json
import os
import signal
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

SITE = "https://tanishqmudaliar.pythonanywhere.com"
ROOT = Path(__file__).resolve().parents[1]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(request, timeout):
    with build_opener(NoRedirect).open(request, timeout=timeout) as response:
        if response.status != 200:
            raise ValueError("Unexpected status")
        return response.read(2_000_000)


def verify(target, send, seconds=150):
    deadline = time.monotonic() + seconds
    version = target[:12]
    assets = {name: (ROOT / "static" / name).read_bytes() for name in ("styles.css", "app.js")}

    def get(path):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        return send(Request(SITE + path, headers={"Cache-Control": "no-cache"}), min(8, remaining))

    stage = "health"
    while time.monotonic() < deadline:
        try:
            stage = "health"
            health = json.loads(get("/health"))
            if not isinstance(health, dict) or health.get("status") != "ok" or health.get("revision") != target:
                raise ValueError
            stage = "homepage"
            page = get("/").decode()
            if "<h1>WeatherPro" not in page:
                raise ValueError
            for name, content in assets.items():
                stage = name
                path = f"/static/{name}?v={version}"
                if f'"{path}"' not in page or get(path) != content:
                    raise ValueError
            return
        except HTTPError as exc:
            exc.close()
        except (OSError, HTTPException, ValueError):
            pass
        time.sleep(max(0, min(5, deadline - time.monotonic())))
    raise SystemExit(f"Could not verify {stage} for {target}")


def main(send=fetch):
    secret = os.environ.get("WEBHOOK_SECRET", "").strip().encode()
    if len(secret) < 32:
        raise SystemExit("Configure WEBHOOK_SECRET in Production")
    target = os.environ["GITHUB_SHA"]
    body = json.dumps({
        "repository": os.environ["GITHUB_REPOSITORY"],
        "ref": os.environ["GITHUB_REF"],
        "sha": target,
        "timestamp": int(time.time()),
    }, separators=(",", ":")).encode()
    request = Request(SITE + "/github-webhook", data=body, headers={
        "Content-Type": "application/json",
        "X-Hub-Signature-256": "sha256=" + hmac.digest(secret, body, "sha256").hex(),
    })
    try:
        result = json.loads(send(request, 90))
        if not isinstance(result, dict) or result.get("status") != "ok" or result.get("revision") != target:
            raise SystemExit("Unexpected deployment response")
    except HTTPError as exc:
        exc.close()
        raise SystemExit(f"Webhook HTTP {exc.code}. Check private history and README.") from None
    except ValueError:
        raise SystemExit("Malformed webhook response") from None
    except (OSError, HTTPException):
        print("Webhook connection interrupted. Checking the running revision.")
    verify(target, send)
    print("Verified Weather worker, homepage and assets at", target)


def expired(*_):
    raise SystemExit("Deployment deadline exceeded")


if __name__ == "__main__":
    # Ubuntu Actions runner. Bound slow reads and DNS as well as individual requests.
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(250)
    main()
