import tempfile
import unittest
from pathlib import Path

from sync_logs import snapshot


class ArchiveTests(unittest.TestCase):
    def test_snapshots_only_logs(self):
        with tempfile.TemporaryDirectory() as temp:
            state = Path(temp)
            snapshot(state)
            self.assertFalse((state / "archive").exists())
            (state / "secret").write_text("test")
            for value in ("first", "second"):
                for name in ("history.log", "runtime.log"):
                    (state / name).write_text(value)
                snapshot(state)
                saved = {p.name: p.read_text() for p in (state / "archive").iterdir()}
                self.assertEqual(saved, {"history.log": value, "runtime.log": value})
