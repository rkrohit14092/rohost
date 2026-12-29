import json, os, tempfile, unittest
from pathlib import Path
from unittest import mock
os.environ["ROHOST_HOME"] = tempfile.mkdtemp()
import rohost.connectors as c
from rohost import copilot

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

    def test_server_name_with_spaces_skipped(self):
        # Regression: a corporate MCP entry named e.g. "Black Duck
        # Security Scanner" was passed bare in --allow-tool and
        # Copilot exited with "Invalid --allow-tool value. Error:
        # Invalid rule format: ..." instead of answering.
        cfg = Path(tempfile.mkdtemp()) / "mcp-config.json"
        cfg.write_text(json.dumps({"mcpServers": {
            "github": {}, "ok.server-1_x": {},
            "Black Duck Security Scanner": {}, "weird,name": {}}}))
        c.CONFIG = cfg
        c._warned_names.clear()
        with mock.patch.object(c, "log") as log:
            allow = c.mcp_allow_tools()
        self.assertIn("github", allow)
        self.assertIn("ok.server-1_x", allow)
        self.assertIn("rohost(browser_open)", allow)
        self.assertFalse(any("Black Duck" in a or "," in a
                             for a in allow))
        self.assertTrue(any("Black Duck Security Scanner" in str(call)
                            for call in log.call_args_list))
        # simple-chat --disable-mcp-server list is sanitized too
        cmd = copilot.build_command("hi", simple=True)
        self.assertIn("--disable-mcp-server=github", cmd)
        self.assertFalse(any("Black Duck" in a or "weird" in a
                             for a in cmd))
        # work command carries no invalid rule either
        joined = " ".join(copilot.build_command("research gradle"))
        self.assertNotIn("Black Duck", joined)

if __name__ == "__main__":
    unittest.main()
