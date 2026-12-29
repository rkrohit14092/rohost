import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()
os.environ["ROHOST_APPROVAL_TIMEOUT"] = "10"

from rohost import browser as browser_mod  # noqa: E402
from rohost.mcp_server import call_tool  # noqa: E402
from rohost.store import Store  # noqa: E402


def decide_when_pending(store, approve):
    for _ in range(100):
        pending = store.approval_list()
        if pending:
            store.approval_decide(pending[0]["id"], approve)
            return
        time.sleep(0.05)


class ApprovalTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(Path(tempfile.mkdtemp()) / "t.db")

    def test_browser_open_needs_no_approval(self):
        with mock.patch.object(browser_mod, "available",
                               return_value=False):
            out = json.loads(call_tool(
                self.store, "browser_open",
                {"url": "https://bitbucket.org"}))
        self.assertEqual(self.store.approval_list(), [])
        # Playwright missing: exact install commands in a code block
        self.assertIn("```", out["error"])
        self.assertIn('pip install "rohost[browser]"', out["error"])
        self.assertIn("playwright install chromium", out["error"])

    def test_browser_act_waits_and_executes_on_approve(self):
        fake = {"url": "https://example.com", "title": "Example",
                "text": "done", "links": []}
        t = threading.Thread(target=decide_when_pending,
                             args=(self.store, True))
        t.start()
        with mock.patch.object(browser_mod, "browse",
                               return_value=dict(fake)) as browse:
            out = json.loads(call_tool(self.store, "browser_act", {
                "url": "https://example.com", "action": "click",
                "selector": "#buy", "confirm": False}))
        t.join()
        browse.assert_called_once()
        self.assertEqual(out["text"], "done")
        self.assertEqual(self.store.approval_list(), [])
        self.assertEqual(
            self.store.approval_status(out["approval_id"]), "done")
        # notification reached the user
        titles = [n["title"] for n in self.store.notification_list()]
        self.assertIn("Rohost needs your permission", titles)

    def test_browser_act_denied_does_not_execute(self):
        t = threading.Thread(target=decide_when_pending,
                             args=(self.store, False))
        t.start()
        with mock.patch.object(browser_mod, "browse") as browse:
            out = json.loads(call_tool(self.store, "browser_act", {
                "url": "https://example.com", "action": "click",
                "selector": "#buy", "confirm": True}))
        t.join()
        browse.assert_not_called()
        self.assertIn("denied", out["error"])

    def test_browser_act_times_out_and_expires(self):
        with mock.patch.dict(os.environ,
                             {"ROHOST_APPROVAL_TIMEOUT": "1"}):
            out = json.loads(call_tool(self.store, "browser_act", {
                "url": "https://example.com", "action": "click",
                "selector": "#buy", "confirm": False}))
        self.assertIn("timed out", out["error"])
        self.assertEqual(
            self.store.approval_status(out["approval_id"]), "expired")
        self.assertEqual(self.store.approval_list(), [])


if __name__ == "__main__":
    unittest.main()
