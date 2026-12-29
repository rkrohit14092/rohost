"""Regression tests from the proactive audit (2026-12-29)."""
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StoreAuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["ROHOST_HOME"] = self.tmp.name
        from rohost.store import Store
        self.store = Store(Path(self.tmp.name) / "rohost.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_concurrent_writes_not_lost(self):
        def work(n):
            for i in range(25):
                self.store.remember(f"fact {n}-{i}")
        threads = [threading.Thread(target=work, args=(n,))
                   for n in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(len(self.store.recall(limit=500)), 200)

    def test_approval_decide_atomic(self):
        aid = self.store.approval_add("browser_act", {"url": "https://x"})
        first = self.store.approval_decide(aid, True)
        second = self.store.approval_decide(aid, False)
        self.assertIsNotNone(first)
        self.assertIsNone(second)
        self.assertEqual(self.store.approval_status(aid), "approved")

    def test_schedule_validation(self):
        from rohost.store import next_run
        for bad in ("every 0m", "daily 25:99", "once 2020-01-01 09:00",
                    "bogus"):
            with self.assertRaises(ValueError):
                next_run(bad)

    def test_expire_stale_and_notifications_read(self):
        self.store.approval_add("x", {})
        self.store.notification_add("hi", "body")
        self.assertEqual(self.store.expire_stale(), 1)
        self.assertEqual(self.store.approval_list(), [])
        self.assertEqual(self.store.notifications_mark_read(), 1)

    def test_recall_wildcards_escaped(self):
        self.store.remember("100% sure")
        self.store.remember("other")
        self.assertEqual(len(self.store.recall("%")), 1)


class ClassifierTest(unittest.TestCase):
    def test_memory_and_research_are_work(self):
        from rohost.copilot import is_simple_chat
        for text in ("what is my name?", "weather in Delhi today",
                     "bitcoin price today?", "where do I live?"):
            self.assertFalse(is_simple_chat(text), text)
        self.assertTrue(is_simple_chat("brunch ideas?"))
        self.assertTrue(is_simple_chat("how are you"))


class ConfigTest(unittest.TestCase):
    def test_escape_and_unknown_key(self):
        from rohost import config
        with tempfile.TemporaryDirectory() as td:
            old = config.CONFIG_PATH
            config.CONFIG_PATH = Path(td) / "config.toml"
            try:
                config.set_value("model", 'x"\nhome = "/tmp/evil')
                loaded = config.load()
                self.assertNotIn("home", loaded)
                with self.assertRaises(ValueError):
                    config.set_value("bogus", "1")
            finally:
                config.CONFIG_PATH = old


class ConnectorsTest(unittest.TestCase):
    def test_unparseable_config_not_wiped(self):
        from rohost import connectors
        with tempfile.TemporaryDirectory() as td:
            old = connectors.CONFIG
            connectors.CONFIG = Path(td) / "mcp-config.json"
            connectors.CONFIG.write_text(
                '// comment\n{"mcpServers": {"corp": {}}}')
            try:
                self.assertFalse(connectors.connect("github"))
                self.assertIn("corp", connectors.CONFIG.read_text())
                connectors.CONFIG.write_text("[1,2]")
                self.assertEqual(connectors.servers(), {})
            finally:
                connectors.CONFIG = old


class BrowserValidationTest(unittest.TestCase):
    def test_scheme_and_action(self):
        from rohost.browser import browse
        self.assertIn("error", browse("file:///etc/passwd"))
        self.assertIn("error", browse("https://example.com",
                                      action="explode"))


class UiMarkersTest(unittest.TestCase):
    def test_top_center_thinking_avatar_and_inline_approvals(self):
        app = (ROOT / "ui/public/app.js").read_text()
        html = (ROOT / "ui/public/index.html").read_text()
        css = (ROOT / "ui/public/styles.css").read_text()
        fallback = (ROOT / "src/rohost/webui.py").read_text()
        for marker in ("thinking-avatar", "thinking-mascot",
                       "renderInlineApprovals", "notifyPermission",
                       "Rohost needs your permission", "titleFlash",
                       "Notification"):
            self.assertIn(marker, app + html + css)
        # round avatar floating top-center, ring pulse while
        # working — in both UIs. Idle 54px; while a command runs
        # it grows to exactly double (108px) with a live status
        # pill below it.
        for ui_css in (css, fallback):
            self.assertIn("#thinking-avatar{position:fixed;top:14px;"
                          "left:50%", ui_css)
            self.assertIn("border-radius:50%", ui_css)
            self.assertIn("width:54px", ui_css)  # idle size
            self.assertIn("width:108px;height:108px}", ui_css)
            self.assertIn("body.working #thinking-avatar", ui_css)
            self.assertIn(".mascot-status{", ui_css)
            self.assertIn("body.working .mascot-status", ui_css)
            self.assertIn("ring-pulse", ui_css)
            self.assertIn("#thinking-avatar:hover::after", ui_css)
        for ui_js in (app, fallback):
            self.assertIn('id="mascot-status"',
                          html if ui_js is app else fallback)
            self.assertIn("setStatus", ui_js)
            self.assertIn("Opening page…", ui_js)
            self.assertIn("Waiting for approval…", ui_js)
            self.assertIn("Done ✓", ui_js)
            # browser: 1s live refresh + auto-close after task
            self.assertIn("/api/browser/close", ui_js)
            self.assertIn("closeBrowserAfterTask", ui_js)
            self.assertIn("1000", ui_js)
        self.assertIn('id="thinking-avatar"', html)
        self.assertIn('id="thinking-avatar"', fallback)
        # the old center-screen working card is gone everywhere:
        # no overlay, no big mascot, no activity text in the middle
        for gone in ("working-overlay", "working-card", "working-label",
                     "working-elapsed", "working-mascot",
                     "setWorkingLabel", "center-screen"):
            self.assertNotIn(gone, app + html + css + fallback)
        # activity chips stay small in the chat stream
        self.assertIn("activity-chip", app + css)
        self.assertIn("activity-chip", fallback)

    def test_long_messages_wrap_never_off_screen(self):
        app = (ROOT / "ui/public/app.js").read_text()
        css = (ROOT / "ui/public/styles.css").read_text()
        fallback = (ROOT / "src/rohost/webui.py").read_text()
        # both UIs: page never scrolls sideways, bubbles break long
        # unbroken tokens, flex children can shrink, code wraps
        # inside the bubble, tables scroll in their own wrapper
        for ui_css in (css, fallback):
            self.assertIn("html,body{overflow-x:hidden", ui_css)
            self.assertIn("overflow-wrap:anywhere", ui_css)
            self.assertIn("min-width:0", ui_css)
            self.assertIn(".table-wrap{display:block;max-width:100%;"
                          "overflow-x:auto", ui_css)
            self.assertIn("white-space:pre-wrap;overflow-wrap:anywhere",
                          ui_css)
        self.assertIn(".msg-row{min-width:0;max-width:min(80%,100%)}",
                      css)
        self.assertIn(".bubble{max-width:100%;min-width:0;"
                      "overflow-wrap:anywhere", css)
        self.assertIn(".msg-col,.stream-wrap{min-width:0;"
                      "max-width:min(82%,100%)}", fallback)
        self.assertIn(".msg,.msg-body{max-width:100%;min-width:0;"
                      "overflow-wrap:anywhere", fallback)
        # markdown tables render into the wrapper in both UIs
        self.assertIn("table-wrap", app)
        self.assertIn("appendTextOrTables", fallback)


class CliTest(unittest.TestCase):
    def test_help_and_bad_inputs(self):
        from rohost.cli import _main_safe, main
        with tempfile.TemporaryDirectory() as td:
            os.environ["ROHOST_HOME"] = td
            self.assertEqual(_main_safe(["vault", "check"]), 2)
            self.assertEqual(_main_safe(["connectors", "bogus"]), 2)
            self.assertEqual(_main_safe(["approvals", "approve"]), 2)
            self.assertEqual(
                _main_safe(["schedule", "add", "x", "bogus", "hi"]), 2)
            self.assertEqual(_main_safe(["goal", "done", "999"]), 1)
            with self.assertRaises(SystemExit) as ctx:
                main(["--help"])
            self.assertEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
