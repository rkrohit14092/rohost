import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost.store import Store, next_run  # noqa: E402


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(Path(tempfile.mkdtemp()) / "t.db")

    def test_memory_roundtrip_and_search(self):
        self.store.remember("Alex lives in Springfield", tags="home")
        self.store.remember("Ship the release first")
        self.assertEqual(len(self.store.recall("Springfield")), 1)
        self.assertEqual(len(self.store.recall()), 2)

    def test_goals(self):
        gid = self.store.goal_add("Plan a trip", "book flights and hotels")
        self.assertEqual(self.store.goal_list()[0]["title"], "Plan a trip")
        self.assertTrue(self.store.goal_done(gid))
        self.assertEqual(self.store.goal_list(), [])

    def test_schedule_due_and_advance(self):
        self.store.schedule_add("check", "do it", "every 30m")
        self.assertEqual(self.store.due_schedules(), [])
        future = datetime.now().astimezone() + timedelta(hours=1)
        due = self.store.due_schedules(at=future)
        self.assertEqual(len(due), 1)
        self.store.schedule_advance(due[0]["id"], due[0]["schedule"])
        self.assertEqual(self.store.due_schedules(), [])

    def test_next_run_formats(self):
        base = datetime(2026, 12, 29, 10, 0).astimezone()
        self.assertEqual(next_run("daily 09:00", base).day, 30)
        self.assertEqual(next_run("daily 11:00", base).day, 29)
        self.assertEqual(next_run("every 2h", base).hour, 12)
        with self.assertRaises(ValueError):
            next_run("whenever", base)


if __name__ == "__main__":
    unittest.main()
