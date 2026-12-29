"""One Copilot session per Rohost chat, on every message/run shape."""
import json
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


def fake_copilot(directory: Path, reject: str = "") -> Path:
    """Fake CLI recording argv. Echoes the --session-id it was given
    back as sessionId (a resumed session), or invents one when none
    was passed. reject='allow'|'session' fails the first matching
    run once, like a flag rejection would."""
    script = directory / "copilot"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys, uuid\n"
        "open(os.path.join(os.path.dirname(__file__), 'argv.log'), 'a')"
        ".write(json.dumps(sys.argv) + '\\n')\n"
        f"reject = {reject!r}\n"
        "marker = os.path.join(os.path.dirname(__file__), 'rejected')\n"
        "bad = (reject == 'allow' and any(a.startswith('--allow-tool')"
        " for a in sys.argv)) or (reject == 'session' and any("
        "a.startswith('--session-id') for a in sys.argv))\n"
        "if bad and not os.path.exists(marker):\n"
        "    open(marker, 'w').write('1')\n"
        "    print('error: invalid --allow-tool value' if reject == 'allow'"
        " else 'error: unknown option --session-id', file=sys.stderr)\n"
        "    raise SystemExit(2)\n"
        "if '--output-format' not in sys.argv:\n"
        "    print('plain answer'); raise SystemExit(0)\n"
        "sid = next((a.split('=', 1)[1] for a in sys.argv"
        " if a.startswith('--session-id=')), str(uuid.uuid4()))\n"
        "def emit(kind, **data):\n"
        "    print(json.dumps({'type': kind, 'data': data}), flush=True)\n"
        "emit('session.start', selectedModel='fake-1', sessionId=sid)\n"
        "emit('assistant.message', content='answer', toolRequests=[])\n"
        "emit('result', exitCode=0)\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return directory


def calls(base: Path):
    return [json.loads(line) for line in
            (base / "argv.log").read_text().splitlines()]


def session_args(argv):
    return [a for a in argv if a.startswith("--session-id=")]


class SessionPinningTest(unittest.TestCase):
    def test_new_chat_own_session_reopen_resumes(self):
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        a = store.conversation_create()
        b = store.conversation_create()
        sa, sb = (store.conversation_session(a["id"]),
                  store.conversation_session(b["id"]))
        self.assertTrue(sa and sb)
        self.assertNotEqual(sa, sb)  # new chat = new session
        # pinned at creation, stable across reopening
        self.assertEqual(store.conversation_session(a["id"]), sa)
        store2 = Store(store.path) if hasattr(store, "path") else store
        self.assertEqual(store2.conversation_session(a["id"]), sa)

    def test_same_session_simple_work_and_reopen(self):
        base = Path(tempfile.mkdtemp())
        fake_copilot(base)
        store = Store(base / "t.db")
        env = {"PATH": f"{base}:{os.environ['PATH']}"}
        with mock.patch.dict(os.environ, env):
            _, cid = webui.chat_ask(store, "what is 2+2?")       # simple
            pinned = store.conversation_session(cid)
            webui.chat_ask(store, "research the latest news and "
                                  "summarise it", cid)           # work
            webui.chat_ask(store, "and 3+3?", cid)               # simple
            other = store.conversation_create()
            webui.chat_ask(store, "what is 4+4?", other["id"])  # new chat
            webui.chat_ask(store, "back again, 5+5?", cid)      # reopen
        argv = calls(base)
        self.assertEqual(len(argv), 5)
        for run in argv[:3] + argv[4:]:
            self.assertEqual(session_args(run),
                             [f"--session-id={pinned}"])
        self.assertNotEqual(session_args(argv[3]),
                            [f"--session-id={pinned}"])
        self.assertEqual(store.conversation_session(cid), pinned)

    def test_fastpath_first_message_still_pins_session(self):
        base = Path(tempfile.mkdtemp())
        fake_copilot(base)
        store = Store(base / "t.db")
        env = {"PATH": f"{base}:{os.environ['PATH']}"}
        with mock.patch.dict(os.environ, env):
            _, cid = webui.chat_ask(store, "hello")  # fast-path, no run
            pinned = store.conversation_session(cid)
            self.assertTrue(pinned)
            webui.chat_ask(store, "what is 2+2?", cid)
        argv = calls(base)
        self.assertEqual(len(argv), 1)
        self.assertEqual(session_args(argv[0]),
                         [f"--session-id={pinned}"])

    def test_unrelated_flag_retry_keeps_session_stream_and_plain(self):
        for plain in (False, True):
            base = Path(tempfile.mkdtemp())
            fake_copilot(base, reject="allow")
            env = {"PATH": f"{base}:{os.environ['PATH']}"}
            with mock.patch.dict(os.environ, env):
                if plain:
                    code, out = copilot.run(
                        "research the latest news", [], [],
                        session_id=SID)
                    self.assertEqual((code, out), (0, "plain answer"))
                else:
                    events = list(copilot.run_stream(
                        "research the latest news", [], [],
                        session_id=SID))
                    self.assertEqual(events[-1]["text"], "answer")
                    self.assertEqual(events[-1]["session_id"], SID)
            argv = calls(base)
            self.assertEqual(len(argv), 2)  # rejected + retry
            for run in argv:  # session never dropped for a tool rule
                self.assertEqual(session_args(run),
                                 [f"--session-id={SID}"])

    def test_session_rejection_retries_fresh_and_repins(self):
        base = Path(tempfile.mkdtemp())
        fake_copilot(base, reject="session")
        store = Store(base / "t.db")
        env = {"PATH": f"{base}:{os.environ['PATH']}"}
        with mock.patch.dict(os.environ, env):
            _, cid = webui.chat_ask(store, "what is 2+2?")
            repinned = store.conversation_session(cid)
            webui.chat_ask(store, "and 3+3?", cid)
        argv = calls(base)
        self.assertEqual(len(argv), 3)
        self.assertEqual(len(session_args(argv[0])), 1)   # pinned try
        self.assertEqual(session_args(argv[1]), [])        # fresh retry
        # Copilot's new session id was stored and resumed next message
        self.assertEqual(session_args(argv[2]),
                         [f"--session-id={repinned}"])

    def test_minimal_and_simple_commands_keep_session(self):
        for kwargs in ({"minimal": True}, {"simple": True},
                       {"simple": True, "stream": True}, {}):
            cmd = copilot.build_command("hi", session_id=SID, **kwargs)
            self.assertIn(f"--session-id={SID}", cmd, kwargs)
        # separate runs (scheduled/project/CLI) pass no session at all
        cmd = copilot.build_command("hi")
        self.assertFalse(session_args(cmd))

    def test_stage_kwargs_only_drop_rejected_session(self):
        keep = copilot._stage_kwargs(1, SID, "invalid --allow-tool")
        self.assertEqual(keep["session_id"], SID)
        keep2 = copilot._stage_kwargs(2, SID, "unknown option --model")
        self.assertEqual(keep2["session_id"], SID)
        drop = copilot._stage_kwargs(1, SID, "unknown option --session-id")
        self.assertIsNone(drop["session_id"])


if __name__ == "__main__":
    unittest.main()
