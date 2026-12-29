import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import browser, copilot, webui  # noqa: E402
from rohost.store import Store  # noqa: E402

BITBUCKET_CONTEXT = [
    {"role": "user",
     "text": "open Bitbucket and check if any PR is waiting on me"},
    {"role": "assistant",
     "text": "No PRs are waiting for your review. The dashboard "
             "shows one PR created by you, with 2 comments."},
]
PR_URL = "https://bitbucket.example.com/projects/X/repos/Y/pull-requests/7"


class FollowupClassifierTest(unittest.TestCase):
    def test_comment_followup_after_browser_turn_is_work(self):
        # Regression: this was simple chat (no agent/MCP), so Rohost
        # claimed browser tools weren't available in that turn.
        self.assertFalse(copilot.is_simple_chat(
            "any comment on that?", BITBUCKET_CONTEXT))
        self.assertTrue(copilot._needs_browser(
            "any comment on that?", BITBUCKET_CONTEXT))

    def test_short_questions_after_work_turn_keep_tools(self):
        for text in ("who wrote it?", "is it unread?", "show me",
                     "what about the other one?", "and the link?"):
            self.assertFalse(
                copilot.is_simple_chat(text, BITBUCKET_CONTEXT), text)

    def test_unrelated_short_question_keeps_tools_not_browser(self):
        text = "what is the capital of France?"
        self.assertFalse(copilot.is_simple_chat(text, BITBUCKET_CONTEXT))
        self.assertFalse(copilot._needs_browser(text, BITBUCKET_CONTEXT))

    def test_smalltalk_after_work_stays_simple(self):
        for text in ("thanks", "how are you", "ok"):
            self.assertTrue(
                copilot.is_simple_chat(text, BITBUCKET_CONTEXT), text)

    def test_no_context_smalltalk_stays_simple(self):
        self.assertTrue(copilot.is_simple_chat("what do you think?"))
        self.assertTrue(copilot.is_simple_chat(
            "what do you think?",
            [{"role": "assistant", "text": "Hello! How can I help?"}]))

    def test_followup_prompt_reopens_last_page_and_reads_comments(self):
        with mock.patch.object(browser, "last_url",
                               return_value=PR_URL):
            prompt = copilot.build_prompt(
                "any comment on that?", [], [],
                context=BITBUCKET_CONTEXT)
        self.assertIn("Browser follow-up required", prompt)
        self.assertIn(PR_URL, prompt)
        self.assertIn("browser_open", prompt)
        self.assertIn("who wrote what", prompt)
        self.assertIn("never claim otherwise", prompt)
        self.assertIn("2 comments", prompt)  # recent context carried

    def test_followup_run_keeps_browser_tools(self):
        with mock.patch.object(browser, "last_url",
                               return_value=PR_URL):
            code, out = copilot.run(
                "any comment on that?", [], [], dry_run=True,
                context=BITBUCKET_CONTEXT)
        self.assertEqual(code, 0)
        self.assertIn("rohost(browser_open)", out)
        self.assertIn("--additional-mcp-config", out)
        self.assertNotIn("--disable-builtin-mcps", out)


class FollowupWebuiTest(unittest.TestCase):
    def test_chat_passes_recent_context_to_copilot(self):
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        chat = store.conversation_create()
        for message in BITBUCKET_CONTEXT:
            store.conversation_add_message(
                chat["id"], message["role"], message["text"])
        seen = {}

        def fake_stream(text, memories, goals, **kwargs):
            seen["text"] = text
            seen.update(kwargs)
            yield {"type": "chunk", "text": "Checking the PR…"}
            yield {"type": "done", "code": 0,
                   "text": "Checking the PR…"}

        with mock.patch.object(webui, "quick_reply",
                               return_value=None), \
                mock.patch.object(webui.copilot, "copilot_available",
                                  return_value=True), \
                mock.patch.object(webui.copilot, "run_stream",
                                  fake_stream):
            events = list(webui.chat_ask_stream(
                store, "any comment on that?", chat["id"]))
        self.assertEqual(events[-1]["reply"], "Checking the PR…")
        context = seen["context"]
        # prior turns only — not the just-saved current message
        self.assertEqual([m["text"] for m in context],
                         [m["text"] for m in BITBUCKET_CONTEXT])
        self.assertFalse(copilot.is_simple_chat(
            "any comment on that?", context))


class _CommentPage:
    url = PR_URL

    def title(self):
        return "Pull request #7"

    def inner_text(self, _selector):
        return "Dashboard\n1 pull request\n2 comments"

    def eval_on_selector_all(self, selector, _script):
        if selector.startswith("a["):
            return [{"text": "PR #7", "href": PR_URL}]
        return ["Fix the flaky test", "Activity"]

    def evaluate(self, _script, arg=None):
        if arg is None:  # password-field probe
            return False
        return ["Alice: Please rename this helper.",
                "Bob: Done — pushed a fix."]


class BrowserSnapshotTest(unittest.TestCase):
    def test_snapshot_returns_comment_content(self):
        snap = browser._snapshot(_CommentPage())
        self.assertEqual(snap["comments"], [
            "Alice: Please rename this helper.",
            "Bob: Done — pushed a fix."])
        self.assertIn("Fix the flaky test", snap["headings"])
        self.assertEqual(snap["links"][0]["href"], PR_URL)
        self.assertNotIn("signin", snap)

    def test_last_url_reads_disk_mirror(self):
        browser._page = None
        browser._set(url="", title="", actions=[])
        browser._state_file().write_text(json.dumps({
            "url": PR_URL, "title": "PR", "actions": [],
            "pid": 999999}), encoding="utf-8")
        try:
            self.assertEqual(browser.last_url(), PR_URL)
        finally:
            browser._set(url="", title="", actions=[])


if __name__ == "__main__":
    unittest.main()
