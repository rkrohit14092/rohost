import os
import tempfile
import unittest
from pathlib import Path

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost.layout import (backup, goal_workspace, init_layout,  # noqa: E402
                              person_add)
from rohost.store import Store  # noqa: E402


class LayoutTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())

    def test_file_layout(self):
        init_layout(self.base)
        for rel in ["IDENTITY.md", "USER.md", "SOUL.md", "AGENTS.md",
                    "MEMORY.md", "memory/people/INDEX.md",
                    "memory/groups/INDEX.md", "workspace/goals"]:
            self.assertTrue((self.base / rel).exists(), rel)

    def test_remember_writes_files(self):
        os.environ["ROHOST_HOME"] = str(self.base)
        store = Store(self.base / "rohost.db")
        store.remember("Alex lives in Springfield")
        self.assertIn("Springfield", (self.base / "MEMORY.md").read_text())
        daily = list((self.base / "memory").glob("*.md"))
        self.assertTrue(any("Springfield" in p.read_text() for p in daily))

    def test_goal_workspace_and_people(self):
        ws = goal_workspace("Plan a Trip!", "book flights and hotels", self.base)
        self.assertTrue((ws / "GOAL.md").exists())
        self.assertTrue((ws / "files").is_dir())
        p = person_add("Sam Example", "travel manager", self.base)
        self.assertTrue(p.exists())
        self.assertIn("Sam", (self.base / "memory/people/INDEX.md").read_text())

    def test_backup_git_commits_home(self):
        init_layout(self.base)
        out = backup(base=self.base)
        self.assertIn("backed up", out)
        self.assertIn("nothing", backup(base=self.base))


if __name__ == "__main__":
    unittest.main()
