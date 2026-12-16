"""Translate private deployment and startup records into a shared timeline."""
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re

IST = timezone(timedelta(hours=5, minutes=30))
MATCH_WINDOW = timedelta(minutes=5)

# Only known text is rendered in the dashboard. The signed-in owner can download
# the originals if a message needs further investigation.
MESSAGES = {
    "started": "The server received a deployment request and began checking the code.",
    "requesting reload": "The requested code was on disk. The server prepared to restart the app.",
    "reload requested": "The server asked PythonAnywhere to reload the app.",
    "already running": "The app was already using this version. No restart was needed.",
    "worker started": "A Python process loaded this version of the weather app.",
    "Check WSGI configuration": "The server could not access the file that triggers a reload.",
    "Checkout must be on master": "The server was on a different Git branch. It must be on master.",
    "Server checkout has local changes": "Local changes on the server were protected. Review them before retrying.",
    "Tested revision is no longer the tip of master": "A newer change reached master. Check the newer deployment.",
    "Checkout cannot fast-forward": "Server and GitHub history differ. Review both before retrying.",
    "Prepare the updated requirements before deployment": "Install and verify the updated Python packages first.",
    "Unexpected checkout revision": "The code on disk did not match the tested version. Check the server checkout.",
    "Deployment in progress": "Another deployment was in progress. This request was skipped.",
    "failed TimeoutExpired": "A server command timed out. Check the checkout before retrying.",
    "failed CalledProcessError": "A Git command failed. Check the server checkout and its access to GitHub.",
    "failed OSError": "The server could not complete a file or system operation. Check permissions and disk space.",
}


@dataclass(frozen=True)
class Event:
    when: datetime
    revision: str
    kind: str

    @property
    def message(self):
        return MESSAGES.get(self.kind, "See the original log for the full diagnostic.")


@dataclass
class Entry:
    steps: list[Event]
    title: str
    explanation: str
    tone: str
    anchor: str
    related: str = ""


def read_events(stream):
    events = []
    skipped = 0
    for raw in stream:
        try:
            stamp, revision, kind = raw.decode().rstrip("\r\n").split(" ", 2)
            when = datetime.fromisoformat(stamp)
            if (not raw.endswith(b"\n") or not kind or when.tzinfo is None
                    or not re.fullmatch(r"[a-f0-9]{40}|unknown", revision)):
                skipped += 1
                continue
            events.append(Event(when.astimezone(IST), revision, kind))
        except (ValueError, OverflowError):
            skipped += 1
    return events, skipped


def group_requests(events):
    groups = []
    pending = None
    for event in events:
        # Lock conflicts can be logged without a start line, even mid-request.
        if event.kind == "Deployment in progress":
            groups.append([event])
            continue
        if event.kind == "started" or not pending or pending[-1].revision != event.revision:
            pending = []
            groups.append(pending)
        pending.append(event)
        if event.kind not in ("started", "requesting reload"):
            pending = None
    return groups


def describe(steps, number):
    last = steps[-1]
    if last.kind == "already running":
        title, text, tone = "Already running", last.message, "neutral"
    elif last.kind in ("started", "requesting reload", "reload requested"):
        title, tone = "Start unconfirmed", "warn"
        text = ("A reload was requested, but no matching start was recorded within five minutes."
                if last.kind == "reload requested" else "The log ends before this request has a recorded outcome.")
    elif last.kind.startswith("failed "):
        title, text, tone = "Failed", last.message, "warn"
    elif last.kind in MESSAGES:
        title, text, tone = "Blocked", last.message, "warn"
    else:
        title, text, tone = "Unrecognized event", last.message, "warn"
    return Entry(steps, title, text, tone, f"request-{number}")


def timeline(deployments, runtime):
    requests = [describe(group, i) for i, group in enumerate(group_requests(deployments), 1)]
    starts = []
    by_revision = defaultdict(list)
    for i, event in enumerate(runtime, 1):
        if event.kind == "worker started":
            title = "App started · cause unknown"
            text = ("The app loaded this version. No matching reload was logged. "
                    "An idle wake-up, a manual restart or a test can also cause this.")
            if event.revision != "unknown":
                by_revision[event.revision].append((event.when, i - 1))
        else:
            title, text = "Unrecognized event", event.message
        starts.append(Entry([event], title, text, "neutral", f"start-{i}"))

    for candidates in by_revision.values():
        candidates.sort()
    # Match the nearest preceding reload first. One start cannot confirm two requests.
    for entry in reversed(requests):
        last = entry.steps[-1]
        if last.kind not in ("requesting reload", "reload requested"):
            continue
        candidates = by_revision[last.revision]
        pos = bisect_left(candidates, (last.when,))
        if pos == len(candidates):
            continue
        when, index = candidates[pos]
        if when - last.when > MATCH_WINDOW or starts[index].related:
            continue
        start = starts[index]
        seconds = (when - entry.steps[0].when).total_seconds()
        entry.title = "App started"
        entry.explanation = f"The app started on this version {seconds:.2f} seconds after the request began."
        entry.steps.append(start.steps[0])
        entry.tone = start.tone = "ok"
        start.title = "Started after a deployment"
        start.explanation = f"This version started {(when - last.when).total_seconds():.2f} seconds after the reload request."
        entry.related, start.related = start.anchor, entry.anchor
    return requests[::-1], starts[::-1]
