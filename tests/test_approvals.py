import os, tempfile, unittest
from pathlib import Path
os.environ["ROHOST_HOME"] = tempfile.mkdtemp()
from rohost.mcp_server import call_tool
from rohost.store import Store
import json

class ApprovalTest(unittest.TestCase):
    def test_browser_act_without_confirm_creates_card(self):
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        out = json.loads(call_tool(store, "browser_act",
            {"url": "https://example.com", "action": "click",
             "selector": "#buy", "confirm": False}))
        self.assertIn("approval_pending", out)
        self.assertEqual(len(store.approval_list()), 1)
        decided = store.approval_decide(out["approval_pending"], False)
        self.assertEqual(decided["status"], "denied")
        self.assertEqual(store.approval_list(), [])

if __name__ == "__main__":
    unittest.main()
