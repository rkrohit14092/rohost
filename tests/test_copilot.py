import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import connectors, copilot  # noqa: E402

FLAG_ERROR = ("Invalid --allow-tool value. Error: Invalid rule "
              "format: Black Duck Security Scanner")


def flag_rejecting_copilot(directory: Path, reject: str,
                           stream: str = "stderr") -> Path:
    """Fake CLI that rejects launch flags like the real one did:
    `reject` is a substring of an argv entry that triggers the
    flag error (exit 2, on stderr or stdout); otherwise it answers."""
    script = directory / "copilot"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "open(os.path.join(os.path.dirname(__file__), 'argv.log'), 'a')"
        ".write(json.dumps(sys.argv) + '\\n')\n"
        f"reject = {reject!r}\n"
        "if any(reject in a for a in sys.argv):\n"
        f"    print({FLAG_ERROR!r}, file=sys.{stream}, flush=True)\n"
        "    raise SystemExit(2)\n"
        "if '--output-format' not in sys.argv:\n"
        "    print('plain answer'); raise SystemExit(0)\n"
        "def emit(kind, **data):\n"
        "    print(json.dumps({'type': kind, 'data': data}), flush=True)\n"
        "emit('assistant.message_delta', deltaContent='recovered answer')\n"
        "emit('assistant.message', content='recovered answer',"
        " toolRequests=[])\n"
        "emit('result', exitCode=0)\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return directory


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
        self.assertIn("say browser tools/approval are", prompt)
        self.assertIn("unavailable in this turn", prompt)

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
            [{"title": "Plan a trip", "detail": "book flights and hotels"}])
        self.assertIn("Lives in Springfield", prompt)
        self.assertIn("Plan a trip", prompt)
        self.assertIn("plan my day", prompt)
        self.assertIn("Ask before", prompt)

    def test_dry_run_needs_no_copilot(self):
        code, out = copilot.run("hi", [], [], dry_run=True)
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out)


class FlagRetryTest(unittest.TestCase):
    """Safety net: a launch-flag rejection retries with fewer flags
    (drop configured-MCP allows, then minimal) — the raw error is
    never the reply."""

    def _env(self, base):
        return mock.patch.dict(
            os.environ,
            {"PATH": str(base) + os.pathsep + os.environ["PATH"]})

    def _calls(self, base):
        return [json.loads(line) for line in
                (base / "argv.log").read_text().splitlines()]

    def test_stream_retries_dropping_mcp_allow(self):
        base = Path(tempfile.mkdtemp())
        flag_rejecting_copilot(base, "configured-mcp")
        cfg = base / "mcp-config.json"
        cfg.write_text(json.dumps({"mcpServers": {
            "configured-mcp": {},
            "Black Duck Security Scanner": {}}}))
        with self._env(base), \
                mock.patch.object(connectors, "CONFIG", cfg):
            events = list(copilot.run_stream(
                "research gradle latest version", [], []))
        done = events[-1]
        self.assertEqual(done["text"], "recovered answer")
        chunks = "".join(e["text"] for e in events
                         if e["type"] == "chunk")
        self.assertNotIn("Invalid --allow-tool", chunks)
        calls = self._calls(base)
        self.assertEqual(len(calls), 2)
        # stage 0 carried the configured server (spaced name already
        # sanitized out); stage 1 drops it, keeps Rohost's tools
        self.assertIn("configured-mcp", " ".join(calls[0]))
        self.assertNotIn("Black Duck", " ".join(calls[0]))
        self.assertNotIn("configured-mcp", " ".join(calls[1]))
        self.assertIn("rohost(browser_open)", " ".join(calls[1]))

    def test_stream_flag_error_on_stdout_never_types(self):
        base = Path(tempfile.mkdtemp())
        flag_rejecting_copilot(base, "--allow-tool", stream="stdout")
        with self._env(base):
            events = list(copilot.run_stream(
                "research gradle latest version", [], []))
        self.assertEqual(events[-1]["text"], "recovered answer")
        chunks = "".join(e["text"] for e in events
                         if e["type"] == "chunk")
        self.assertNotIn("Invalid", chunks)
        # stage 1 still has --allow-tool, so minimal stage 2 answered
        calls = self._calls(base)
        self.assertEqual(len(calls), 3)
        self.assertFalse(any(a.startswith("--allow-tool")
                             for a in calls[2]))

    def test_run_retries_to_minimal_flags(self):
        base = Path(tempfile.mkdtemp())
        flag_rejecting_copilot(base, "--allow-tool")
        with self._env(base):
            code, out = copilot.run("research gradle latest", [], [])
        self.assertEqual((code, out), (0, "plain answer"))
        calls = self._calls(base)
        self.assertEqual(len(calls), 3)
        last = calls[2]
        for flag in ("--allow-tool", "--deny-tool", "--agent",
                     "--session-id", "--model", "--effort",
                     "--additional-mcp-config"):
            self.assertFalse(any(a.startswith(flag) for a in last),
                             flag)

    def test_run_flag_error_never_returned_raw(self):
        base = Path(tempfile.mkdtemp())
        flag_rejecting_copilot(base, "copilot")  # rejects everything
        with self._env(base):
            code, out = copilot.run("research gradle latest", [], [])
        self.assertNotEqual(code, 0)
        self.assertNotIn("Invalid --allow-tool", out)
        self.assertIn("launch options", out)


if __name__ == "__main__":
    unittest.main()
