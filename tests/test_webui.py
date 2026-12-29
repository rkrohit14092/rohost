import os, tempfile, unittest
from pathlib import Path
os.environ["ROHOST_HOME"] = tempfile.mkdtemp()
from rohost.store import Store
from rohost.webui import PAGE, state_payload

class WebUiTest(unittest.TestCase):
    def test_page_and_state(self):
        self.assertIn("Rohost", PAGE)
        # nav must work even if later script init fails
        self.assertIn("window.showView", PAGE)
        self.assertIn('onclick="showView(', PAGE)
        # a literal newline inside a JS string kills the whole script
        self.assertNotIn("join('" + chr(10) + "')", PAGE)
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        store.goal_add("Switch jobs")
        payload = state_payload(store)
        self.assertEqual(payload["goals"][0]["title"], "Switch jobs")

if __name__ == "__main__":
    unittest.main()
