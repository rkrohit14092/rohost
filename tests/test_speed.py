import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import copilot, webui  # noqa: E402
from rohost.store import Store  # noqa: E402

SID = "12345678-1234-4234-8234-123456789abc"


def fake_copilot(directory: Path, reject_session=False) -> Path:
    """Fake CLI recording argv; optionally rejects --session-id once
    (marker file) like an older CLI / stale session would."""
    script = directory / "copilot"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "open(os.path.join(os.path.dirname(__file__), 'argv.log'), 'a')"
        ".write(json.dumps(sys.argv) + '\\n')\n"
        f"reject = {reject_session!r}\n"
        "marker = os.path.join(os.path.dirname(__file__), 'rejected')\n"
        "if reject and any(a.startswith('--session-id') for a in sys.argv)"
        " and not os.path.exists(marker):\n"
        "    open(marker, 'w').write('1')\n"
        "    print('error: unknown option --session-id', file=sys.stderr)\n"
        "    raise SystemExit(2)\n"
        "if '--output-format' not in sys.argv:\n"
        "    print('plain answer'); raise SystemExit(0)\n"
        "def emit(kind, **data):\n"
        "    print(json.dumps({'type': kind, 'data': data}), flush=True)\n"
        "emit('session.start', selectedModel='fake-1', sessionId='"
        + SID + "')\n"
        "emit('assistant.message_delta', deltaContent='fast answer')\n"
        "emit('assistant.message', content='fast answer', toolRequests=[])\n"
        "emit('result', exitCode=0)\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return directory


class SpeedTest(unittest.TestCase):
    def test_simple_prompt_is_minimal(self):
        memories = [{"text": "fact " + "x" * 500} for _ in range(50)]
        goals = [{"title": "Goal", "detail": "d" * 500} for _ in range(20)]
        prompt = copilot.build_prompt("what do you think?", memories, goals)
        self.assertLess(len(prompt), 250)
        self.assertNotIn("fact", prompt)
        self.assertNotIn("Goal", prompt)
        self.assertIn("what do you think?", prompt)

    def test_simple_command_skips_agent_and_mcp(self):
        cmd = copilot.build_command("hi", simple=True, stream=True,
                                    session_id=SID)
        joined = " ".join(cmd)
        self.assertNotIn("--agent", joined)
        self.assertNotIn("--allow-tool", joined)
        self.assertIn("--disable-builtin-mcps", cmd)
        self.assertIn("--no-custom-instructions", cmd)
        self.assertIn(f"--session-id={SID}", cmd)
        # fast defaults
        self.assertIn("--model=auto", cmd)
        self.assertIn("--effort=low", cmd)

    def test_work_command_keeps_agent_tools_and_settings(self):
        cmd = copilot.build_command("plan it", session_id=SID,
                                    model="claude-haiku-4.5",
                                    effort="high")
        joined = " ".join(cmd)
        self.assertIn("--agent=rohost", joined)
        self.assertIn("--allow-tool=", joined)
        self.assertIn("shell(rm)", joined)
        self.assertIn("--model=claude-haiku-4.5", cmd)
        self.assertIn("--effort=high", cmd)
        self.assertIn(f"--session-id={SID}", cmd)
        # default = omit the flags entirely
        cmd = copilot.build_command("plan it", model="default",
                                    effort="default")
        self.assertFalse(any(a.startswith("--model") for a in cmd))
        self.assertFalse(any(a.startswith("--effort") for a in cmd))

    def test_session_pinned_per_conversation_and_reused(self):
        base = Path(tempfile.mkdtemp())
        fake_copilot(base)
        store = Store(base / "t.db")
        env = {"PATH": f"{base}:{os.environ['PATH']}"}
        with mock.patch.dict(os.environ, env):
            reply, cid = webui.chat_ask(store, "what is 2+2?")
            self.assertEqual(reply, "fast answer")
            first = store.conversation_session(cid)
            webui.chat_ask(store, "and 3+3?", cid)
            self.assertEqual(store.conversation_session(cid), first)
        calls = [__import__("json").loads(line) for line in
                 (base / "argv.log").read_text().splitlines()]
        self.assertEqual(len(calls), 2)
        # first run pins a generated UUID; the session id Copilot
        # reports back is stored and resumed on the next message
        self.assertTrue(any(a.startswith("--session-id=")
                            for a in calls[0]))
        self.assertIn(f"--session-id={SID}", calls[1])
        self.assertEqual(first, SID)
        for argv in calls:  # fast lane flags on both
            self.assertIn("--disable-builtin-mcps", argv)
            self.assertIn("--model=auto", argv)
            prompt = argv[argv.index("-p") + 1]
            self.assertLess(len(prompt), 250)
        # session id never leaks into UI payloads
        self.assertNotIn("copilot_session", store.conversation_list()[0])
        self.assertNotIn("copilot_session", store.conversation_get(cid))

    def test_rejected_session_retries_fresh(self):
        base = Path(tempfile.mkdtemp())
        fake_copilot(base, reject_session=True)
        env = {"PATH": f"{base}:{os.environ['PATH']}"}
        with mock.patch.dict(os.environ, env):
            events = list(copilot.run_stream("what is 2+2?", [], [],
                                             session_id=SID))
        done = events[-1]
        self.assertEqual(done["type"], "done")
        self.assertEqual(done["text"], "fast answer")
        self.assertIsNotNone(done["first_token_s"])
        calls = (base / "argv.log").read_text().splitlines()
        self.assertEqual(len(calls), 2)  # pinned attempt + fresh retry
        self.assertNotIn("--session-id", calls[1])

    def test_model_settings_persist(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "config.toml"
            with mock.patch("rohost.config.CONFIG_PATH", cfg):
                out = webui.set_model_settings("claude-haiku-4.5", "medium")
                self.assertEqual(out, {"model": "claude-haiku-4.5",
                                       "effort": "medium"})
                self.assertEqual(copilot.model_setting(),
                                 "claude-haiku-4.5")
                self.assertIn("--effort=medium",
                              copilot.build_command("hi", simple=True))
                self.assertIn("error",
                              webui.set_model_settings("auto", "turbo"))
        self.assertIn("model-select", webui.PAGE)
        self.assertIn("effort-select", webui.PAGE)


if __name__ == "__main__":
    unittest.main()
