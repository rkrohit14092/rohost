import json, os, tempfile, unittest
from pathlib import Path
os.environ["ROHOST_HOME"] = tempfile.mkdtemp()
import rohost.connectors as c

class ConnectorTest(unittest.TestCase):
    def test_connect_and_allow(self):
        c.CONFIG = Path(tempfile.mkdtemp()) / "mcp-config.json"
        self.assertTrue(c.connect("github"))
        self.assertFalse(c.connect("nope"))
        allow = c.mcp_allow_tools()
        # Copilot syntax is server(tool) / bare server — no mcp(...) kind
        self.assertIn("github", allow)
        self.assertIn("rohost(browser_open)", allow)
        self.assertIn("rohost(browser_act)", allow)
        self.assertFalse(any(a.startswith("mcp(") for a in allow))

if __name__ == "__main__":
    unittest.main()
