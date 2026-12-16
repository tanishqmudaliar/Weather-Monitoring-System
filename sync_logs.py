"""Scheduled private snapshots. No Git operations or network access."""
import os
import shutil
import tempfile
from pathlib import Path

from deploy_config import STATE


def snapshot(state=STATE):
    for name in ("history.log", "runtime.log"):
        source = state / name
        if not source.is_file():
            continue
        archive = state / "archive"
        archive.mkdir(mode=0o700, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=archive, delete=False) as out:
            pending = Path(out.name)
        try:
            shutil.copyfile(source, pending)
            os.replace(pending, archive / name)
        finally:
            pending.unlink(missing_ok=True)


if __name__ == "__main__":
    snapshot()
