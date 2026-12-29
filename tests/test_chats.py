import os
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import copilot, webui  # noqa: E402
from rohost.store import Store  # noqa: E402


def fake_copilot(directory: Path) -> Path:
    """A stand-in `copilot` binary streaming JSONL events like the
    real CLI with --output-format json: reasoning, a tool call and
    its result interleaved with answer deltas. Plain -s runs (no
    --output-format) print only the answer, like the real CLI."""
    script = directory / "copilot"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys, time\n"
        "if '--output-format' not in sys.argv:\n"
        "    print('Hello from Copilot'); raise SystemExit(0)\n"
        "def emit(kind, **data):\n"
        "    print(json.dumps({'type': kind, 'data': data}), flush=True)\n"
        "print('Reading files', file=sys.stderr, flush=True)\n"
        "emit('session.start', selectedModel='fake-1')\n"
        "emit('assistant.intent', intent='Say hello after checking')\n"
        "emit('assistant.reasoning_delta',\n"
        "     deltaContent='Checking the workspace first\\n')\n"
        "emit('tool.execution_start', toolCallId='t1', toolName='view',\n"
        "     arguments={'path': 'README.md'})\n"
        "time.sleep(0.4)\n"
        "emit('tool.execution_complete', toolCallId='t1', success=True,\n"
        "     result={'content': 'README has 3 lines'})\n"
        "emit('assistant.message_delta', deltaContent='Hello ')\n"
        "time.sleep(0.2)\n"
        "emit('assistant.message_delta', deltaContent='from Copilot')\n"
        "emit('assistant.message', content='Hello from Copilot',\n"
        "     toolRequests=[])\n"
        "emit('result', exitCode=0)\n"
        "print('Done thinking', file=sys.stderr, flush=True)\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return directory


class ChatHistoryTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.db = self.base / "t.db"
        self.store = Store(self.db)

    def test_persistence_roundtrip_and_transcript(self):
        chat = self.store.conversation_create()
        self.store.conversation_add_message(
            chat["id"], "user", "Plan my release day")
        self.store.conversation_add_message(
            chat["id"], "assistant", "Here is the plan.")
        # title comes from the first user message
        listed = self.store.conversation_list()
        self.assertEqual(listed[0]["title"], "Plan my release day")
        self.assertEqual(listed[0]["message_count"], 2)
        # plain-file transcript under chats/<id>.md
        transcript = self.base / "chats" / f"{chat['id']}.md"
        self.assertTrue(transcript.exists())
        body = transcript.read_text()
        self.assertIn("Plan my release day", body)
        self.assertIn("Here is the plan.", body)
        # survives a restart: a fresh Store on the same db sees it all
        reopened = Store(self.db)
        loaded = reopened.conversation_get(chat["id"])
        self.assertEqual([m["role"] for m in loaded["messages"]],
                         ["user", "assistant"])
        self.assertEqual(loaded["messages"][1]["text"], "Here is the plan.")

    def test_list_order_load_and_delete(self):
        first = self.store.conversation_create()
        self.store.conversation_add_message(first["id"], "user", "first chat")
        second = self.store.conversation_create()
        self.store.conversation_add_message(second["id"], "user", "second")
        self.assertEqual([c["id"] for c in self.store.conversation_list()],
                         [second["id"], first["id"]])
        self.assertIsNone(self.store.conversation_get(9999))
        self.assertTrue(self.store.conversation_delete(first["id"]))
        self.assertFalse(self.store.conversation_delete(first["id"]))
        self.assertIsNone(self.store.conversation_get(first["id"]))
        self.assertFalse(
            (self.base / "chats" / f"{first['id']}.md").exists())
        self.assertEqual(len(self.store.conversation_list()), 1)

    def test_ask_saves_both_sides_fastpath(self):
        reply, cid = webui.chat_ask(self.store, "hello")
        self.assertIn("Rohost", reply)
        chat = self.store.conversation_get(cid)
        self.assertEqual([(m["role"], m["text"]) for m in chat["messages"]],
                         [("user", "hello"), ("assistant", reply)])
        # continuing the same conversation appends, not a new chat
        webui.chat_ask(self.store, "thanks", cid)
        self.assertEqual(len(self.store.conversation_list()), 1)
        self.assertEqual(
            len(self.store.conversation_get(cid)["messages"]), 4)
        # unknown id starts a fresh saved conversation instead of losing it
        _reply, new_id = webui.chat_ask(self.store, "hello", 424242)
        self.assertNotEqual(new_id, 424242)
        self.assertIsNotNone(self.store.conversation_get(new_id))

    def test_stream_failure_falls_back_to_non_stream_run(self):
        # e.g. the Windows pipe crash: streaming dies before any chunk,
        # so the plain run() answers instead of a raw error showing.
        def boom(*_args, **_kwargs):
            raise OSError(10038, "An operation was attempted on "
                                 "something that is not a socket")
            yield  # pragma: no cover - makes boom a generator
        with mock.patch.object(webui, "quick_reply", return_value=None), \
                mock.patch.object(webui.copilot, "copilot_available",
                                  return_value=True), \
                mock.patch.object(webui.copilot, "run_stream", boom), \
                mock.patch.object(webui.copilot, "run",
                                  return_value=(0, "Fallback reply")) as run:
            events = list(webui.chat_ask_stream(self.store, "do the thing"))
        run.assert_called_once()
        self.assertEqual(events[-1]["reply"], "Fallback reply")
        self.assertTrue(any(e["type"] == "activity" and
                            "retrying" in e["text"] for e in events))
        cid = events[-1]["conversation_id"]
        messages = self.store.conversation_get(cid)["messages"]
        self.assertEqual(messages[0]["text"], "do the thing")
        self.assertEqual(messages[1]["text"], "Fallback reply")

    def test_ask_error_is_clean_and_saved(self):
        def boom(*_args, **_kwargs):
            raise OSError(10038, "An operation was attempted on "
                                 "something that is not a socket")
            yield  # pragma: no cover - makes boom a generator
        with mock.patch.object(webui, "quick_reply", return_value=None), \
                mock.patch.object(webui.copilot, "copilot_available",
                                  return_value=True), \
                mock.patch.object(webui.copilot, "run_stream", boom), \
                mock.patch.object(webui.copilot, "run",
                                  side_effect=RuntimeError("brain exploded")):
            reply, cid = webui.chat_ask(self.store, "do the thing")
        # user sees a clean message, never the raw OS error
        self.assertIn("Something went wrong", reply)
        self.assertNotIn("10038", reply)
        self.assertNotIn("brain exploded", reply)
        messages = self.store.conversation_get(cid)["messages"]
        self.assertEqual(messages[0]["text"], "do the thing")
        self.assertEqual(messages[1]["text"], reply)


class StreamingTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.store = Store(self.base / "t.db")
        bindir = fake_copilot(Path(tempfile.mkdtemp()))
        self.env = mock.patch.dict(
            os.environ,
            {"PATH": str(bindir) + os.pathsep + os.environ["PATH"]})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_run_stream_chunks_activity_and_done(self):
        started = time.monotonic()
        first_chunk_at = first_activity_at = None
        events = []
        for event in copilot.run_stream("say hello", [], []):
            events.append(event)
            if event["type"] == "chunk" and first_chunk_at is None:
                first_chunk_at = time.monotonic() - started
            if event["type"] == "activity" and \
                    "view" in event["text"] and first_activity_at is None:
                first_activity_at = time.monotonic() - started
        total = time.monotonic() - started
        chunks = [e["text"] for e in events if e["type"] == "chunk"]
        activity = [e["text"] for e in events if e["type"] == "activity"]
        done = [e for e in events if e["type"] == "done"]
        self.assertEqual("".join(chunks).strip(), "Hello from Copilot")
        # EVERYTHING Copilot does is visible live in activity:
        # stderr, session, plan, reasoning, tool call + result.
        joined = "\n".join(activity)
        for marker in ("Reading files", "Starting Copilot…",
                       "Session started (fake-1)",
                       "Plan: Say hello after checking",
                       "Checking the workspace first",
                       "▶ view", "README.md", "✓ view done",
                       "README has 3 lines", "Done thinking"):
            self.assertIn(marker, joined)
        # no 5-second heartbeat spam
        self.assertFalse(any(a.startswith("Working…") for a in activity))
        # final answer is clean: no tool/activity markup in it
        self.assertEqual(done[0]["text"], "Hello from Copilot")
        self.assertEqual(done[0]["code"], 0)
        # activity and first chunk arrived while still working
        self.assertIsNotNone(first_activity_at)
        self.assertLess(first_activity_at, total - 0.4)
        self.assertIsNotNone(first_chunk_at)
        self.assertLess(first_chunk_at, total - 0.1)

    def test_chat_ask_stream_saves_final_full_reply(self):
        with mock.patch.object(webui, "quick_reply", return_value=None):
            events = list(webui.chat_ask_stream(
                self.store, "stream me an answer"))
        self.assertEqual(events[0]["type"], "start")
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(events[-1]["reply"], "Hello from Copilot")
        cid = events[-1]["conversation_id"]
        self.assertEqual(events[0]["conversation_id"], cid)
        self.assertTrue(any(e["type"] == "activity" for e in events))
        self.assertTrue(any(e["type"] == "chunk" for e in events))
        messages = self.store.conversation_get(cid)["messages"]
        self.assertEqual(messages[0]["text"], "stream me an answer")
        self.assertEqual(messages[1]["text"], "Hello from Copilot")

    def test_page_streams_with_thinking_area(self):
        for marker in ("/api/ask/stream", "addStreamingMsg",
                       "Thinking / activity", "thinking-lines",
                       "/api/chats", "loadChats(true)", "openChat",
                       "deleteChat", "newChat", "conversation_id"):
            self.assertIn(marker, webui.PAGE)
        self.assertNotIn("GitHub " + "Copilot", webui.PAGE)
        self.assertNotIn("M" + "use", webui.PAGE)


if __name__ == "__main__":
    unittest.main()
