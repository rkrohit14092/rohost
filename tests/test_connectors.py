import json, os, tempfile, unittest
from pathlib import Path
os.environ["ROHOST_HOME"] = tempfile.mkdtemp()
import rohost.connectors as c

class ConnectorTest(unittest.TestCase):
    def test_connect_and_allow(self):
        c.CONFIG = Path(tempfile.mkdtemp()) / "mcp-config.json"
        self.assertTrue(c.connect("github"))
        self.assertFalse(c.connect("nope"))
        self.assertIn("mcp(github)", c.mcp_allow_tools())

if __name__ == "__main__":
    unittest.main()
