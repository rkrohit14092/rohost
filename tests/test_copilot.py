import json
import os
import tempfile
import unittest

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import copilot  # noqa: E402


class CopilotTest(unittest.TestCase):
    def test_command_is_narrow_and_denies_dangerous(self):
        cmd = copilot.build_command("hello")
        joined = " ".join(cmd)
        self.assertIn("--agent=rohost", joined)
        self.assertIn("--allow-tool=", joined)
        self.assertIn("shell(rm)", joined)
        self.assertIn("shell(git push)", joined)
        self.assertNotIn("--allow-all", joined)
        self.assertNotIn("--yolo", joined)

    def test_browser_tools_preapproved_and_mcp_registered(self):
        # Regression: "open Bitbucket" was denied in headless mode
        # because the allow-list used a non-existent mcp(...) syntax
        # and Rohost's MCP server was never registered per-session.
        cmd = copilot.build_command("open bitbucket, check my PRs",
                                    stream=True)
        joined = " ".join(cmd)
        self.assertIn("rohost(browser_open)", joined)
        self.assertIn("rohost(browser_act)", joined)
        self.assertNotIn("mcp(", joined)
        self.assertIn("--additional-mcp-config", cmd)
        config = json.loads(cmd[cmd.index("--additional-mcp-config") + 1])
        server = config["mcpServers"]["rohost"]
        self.assertEqual(server["args"], ["-m", "rohost", "mcp"])
        prompt = copilot.build_prompt("open bitbucket", [], [])
        self.assertIn("browser_open", prompt)
        self.assertIn("never say this session cannot receive", prompt)

    def test_streaming_command_shows_all_activity(self):
        # -s (silent) suppresses tool/activity output: streaming runs
        # must not use it, and must ask for the JSONL event stream.
        cmd = copilot.build_command("hello", stream=True)
        self.assertNotIn("-s", cmd)
        self.assertIn("--output-format", cmd)
        self.assertIn("json", cmd)
        self.assertIn("--stream", cmd)
        self.assertIn("on", cmd)
        # plain capture runs stay silent/clean
        self.assertIn("-s", copilot.build_command("hello"))

    def test_prompt_injects_memory_and_goals(self):
        prompt = copilot.build_prompt(
            "plan my day",
            [{"text": "Lives in Springfield"}],
            [{"title": "Switch jobs", "detail": "above 25 LPA"}])
        self.assertIn("Lives in Springfield", prompt)
        self.assertIn("Switch jobs", prompt)
        self.assertIn("plan my day", prompt)
        self.assertIn("Ask before", prompt)

    def test_dry_run_needs_no_copilot(self):
        code, out = copilot.run("hi", [], [], dry_run=True)
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out)


if __name__ == "__main__":
    unittest.main()
