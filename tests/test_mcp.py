import io
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost.mcp_server import handle, serve  # noqa: E402
from rohost.store import Store  # noqa: E402


class McpTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(Path(tempfile.mkdtemp()) / "t.db")

    def test_initialize_and_tools_list(self):
        resp = handle(self.store, {"jsonrpc": "2.0", "id": 1,
                                   "method": "initialize", "params": {}})
        self.assertEqual(resp["result"]["serverInfo"]["name"], "rohost")
        resp = handle(self.store, {"jsonrpc": "2.0", "id": 2,
                                   "method": "tools/list"})
        names = [t["name"] for t in resp["result"]["tools"]]
        self.assertIn("memory_remember", names)
        self.assertIn("schedule_add", names)

    def test_tool_call_roundtrip(self):
        handle(self.store, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                            "params": {"name": "memory_remember",
                                       "arguments": {"text": "likes chai"}}})
        resp = handle(self.store, {"jsonrpc": "2.0", "id": 2,
                                   "method": "tools/call",
                                   "params": {"name": "memory_search",
                                              "arguments": {"query": "chai"}}})
        self.assertIn("likes chai", resp["result"]["content"][0]["text"])

    def test_stdio_serve(self):
        inp = io.StringIO(json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n")
        out = io.StringIO()
        serve(self.store, stdin=inp, stdout=out)
        self.assertEqual(json.loads(out.getvalue())["id"], 1)


if __name__ == "__main__":
    unittest.main()
