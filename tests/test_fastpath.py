import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import copilot, webui  # noqa: E402
from rohost.fastpath import quick_reply  # noqa: E402
from rohost.store import Store  # noqa: E402


class FastPathTest(unittest.TestCase):
    def test_greetings_thanks_bye_are_instant(self):
        for text in ("hello", "Hi!", "hey rohost", "good morning",
                     "how are you?", "thanks", "thank you so much",
                     "bye", "good night", "ok"):
            self.assertIsNotNone(quick_reply(text), text)

    def test_real_requests_go_to_copilot(self):
        for text in ("hello, plan my day", "fix the login bug",
                     "what are my goals?", "thanks, now send the email",
                     "", "hello " + "x" * 60):
            self.assertIsNone(quick_reply(text), text)

    def test_ask_hello_needs_no_copilot_and_is_fast(self):
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        started = time.monotonic()
        reply = webui.ask(store, "hello")
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertIn("Rohost", reply)
        self.assertNotIn("isn't linked", reply)

    def test_typing_indicator_shows_elapsed(self):
        self.assertIn("Thinking… ", webui.PAGE)
        self.assertIn("stopTyping", webui.PAGE)


class PromptCapTest(unittest.TestCase):
    def test_prompt_caps_memories_and_goals(self):
        memories = [{"text": "fact " + "x" * 500} for _ in range(50)]
        goals = [{"title": "Goal " + "y" * 200, "detail": "d" * 500}
                 for _ in range(20)]
        # isolate from persona files other tests may have seeded into
        # the shared home; persona size is capped/tested separately
        from unittest import mock
        with mock.patch.dict(os.environ,
                             {"ROHOST_HOME": tempfile.mkdtemp()}):
            prompt = copilot.build_prompt("plan my project in detail",
                                          memories, goals)
        self.assertLess(len(prompt), 6000)
        self.assertLessEqual(prompt.count("- fact"), copilot.MAX_MEMORIES)

    def test_simple_chat_gets_leaner_prompt(self):
        memories = [{"text": "fact " + "x" * 500} for _ in range(50)]
        goals = [{"title": "Goal", "detail": "detail " * 50}
                 for _ in range(20)]
        simple = copilot.build_prompt("what do you think?", memories, goals)
        work = copilot.build_prompt("plan and build the thing",
                                    memories, goals)
        self.assertLess(len(simple), len(work))
        self.assertLessEqual(simple.count("- fact"), 5)


if __name__ == "__main__":
    unittest.main()
