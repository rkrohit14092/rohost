import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import copilot, webui  # noqa: E402
from rohost.store import Store  # noqa: E402
from rohost.textfix import repair_mojibake  # noqa: E402

CLEAN = "I couldn’t access your “goal store” — café, हिन्दी 😀"


def fake_copilot(directory: Path, payload: str) -> Path:
    """Stand-in copilot emitting payload as UTF-8, a few bytes at a time
    so multibyte characters split across stream chunks."""
    script = directory / "copilot"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import sys, time\n"
        f"data = {payload!r}.encode('utf-8')\n"
        "for i in range(0, len(data), 3):\n"
        "    sys.stdout.buffer.write(data[i:i+3])\n"
        "    sys.stdout.buffer.flush()\n"
        "    time.sleep(0.01)\n",
        encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return directory


class RepairTest(unittest.TestCase):
    def test_known_mojibake_repaired(self):
        self.assertEqual(
            repair_mojibake("I couldnâ€™t access your Rohost goal store"),
            "I couldn’t access your Rohost goal store")
        self.assertEqual(repair_mojibake("â€œhiâ€� â€” cafÃ©"),
                         "“hi” — café")

    def test_clean_text_unchanged(self):
        self.assertEqual(repair_mojibake(CLEAN), CLEAN)
        self.assertEqual(repair_mojibake("plain ascii"), "plain ascii")
        self.assertEqual(repair_mojibake(""), "")


class Utf8CopilotTest(unittest.TestCase):
    def run_with(self, payload):
        bindir = fake_copilot(Path(tempfile.mkdtemp()), payload)
        env = mock.patch.dict(
            os.environ,
            {"PATH": str(bindir) + os.pathsep + os.environ["PATH"]})
        env.start()
        self.addCleanup(env.stop)

    def test_run_and_stream_clean_utf8(self):
        self.run_with(CLEAN + "\n")
        code, out = copilot.run("check my goals", [], [])
        self.assertEqual((code, out), (0, CLEAN))
        events = list(copilot.run_stream("check my goals", [], []))
        chunks = "".join(e["text"] for e in events if e["type"] == "chunk")
        done = [e for e in events if e["type"] == "done"][0]
        self.assertEqual(chunks.strip(), CLEAN)
        self.assertEqual(done["text"], CLEAN)
        self.assertNotIn("â€", chunks + done["text"])

    def test_already_mojibake_output_repaired_and_saved(self):
        # screenshot case: smart quotes/dash/accent garbled by cp1252
        expected = "I couldn’t access your “goal store” — café"
        garbled = expected.encode("utf-8").decode("cp1252", "replace")
        self.assertIn("â€™", garbled)  # the screenshot's garbling
        self.run_with(garbled + "\n")
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        with mock.patch.object(webui, "quick_reply", return_value=None):
            reply, cid = webui.chat_ask(store, "check my goals please")
        self.assertEqual(reply, expected)
        saved = store.conversation_get(cid)["messages"][1]["text"]
        self.assertEqual(saved, expected)
        transcript = (Path(store.db_path).parent / "chats"
                      / f"{cid}.md").read_text(encoding="utf-8")
        self.assertIn(expected, transcript)
        self.assertNotIn("â€™", transcript)


if __name__ == "__main__":
    unittest.main()
