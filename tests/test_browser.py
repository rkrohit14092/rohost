import os
import tempfile
import unittest
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import browser  # noqa: E402
from rohost.browser import browse, profile_dir  # noqa: E402


class BrowserTest(unittest.TestCase):
    def test_action_without_confirm_is_refused(self):
        out = browse("https://example.com", action="click",
                     selector="#buy", confirm=False)
        self.assertIn("approval required", out["error"])

    def test_profile_lives_in_son_home(self):
        self.assertIn("browser-profile", str(profile_dir()))

    def test_state_shape_without_browser(self):
        not_ready = {"playwright": False, "chromium": False,
                     "ready": False, "detail": "missing",
                     "fix": [], "hint": browser.INSTALL_HINT}
        with mock.patch.object(browser, "available", return_value=False), \
                mock.patch.object(browser, "readiness",
                                  return_value=not_ready):
            s = browser.state()
        self.assertFalse(s["installed"])
        self.assertFalse(s["active"])
        self.assertFalse(s["takeover"])
        self.assertIn("Playwright", s["install_hint"])
        self.assertIsInstance(s["actions"], list)

    def test_takeover_without_playwright_is_clear_not_crash(self):
        with mock.patch.object(browser, "available", return_value=False):
            s = browser.set_takeover(True)
        self.assertFalse(s["takeover"])
        self.assertIn("Playwright", s["error"])

    def test_agent_paused_during_takeover(self):
        browser._set(takeover=True)
        try:
            out = browse("https://example.com")
            self.assertIn("paused", out["error"])
            self.assertEqual(browser.state()["actions"][-1]["action"],
                             "paused")
        finally:
            browser._set(takeover=False)


if __name__ == "__main__":
    unittest.main()


class _FakePage:
    def __init__(self, fail_gotos=0):
        self.url = "about:blank"
        self.gotos = []
        self.fail_gotos = fail_gotos

    def goto(self, url, wait_until=None, timeout=None):
        self.gotos.append(url)
        if self.fail_gotos:
            self.fail_gotos -= 1
            raise RuntimeError("net::ERR_ABORTED")
        self.url = url

    def title(self):
        return "Sign in"


class _FakeCtx:
    def __init__(self, page):
        self.pages = [page]
        self.closed = False

    def new_page(self):
        return self.pages[0]

    def close(self):
        self.closed = True


class TakeoverUrlTest(unittest.TestCase):
    """Takeover must land on the page the panel shows, even though
    browsing ran in another process (disk mirror holds the URL)."""

    SIGNIN = "https://bitbucket.example.com/login?next=/pull-requests"

    def setUp(self):
        self.pages = []
        self.launches = []
        outer = self

        class FakeChromium:
            def launch_persistent_context(self, profile, headless=True):
                outer.launches.append(headless)
                page = _FakePage(fail_gotos=getattr(outer, "fail_gotos", 0))
                outer.pages.append(page)
                return _FakeCtx(page)

        class FakePW:
            chromium = FakeChromium()

            def start(self):
                return self

            def stop(self):
                pass

        self._patchers = [
            mock.patch.object(browser, "_playwright",
                              return_value=lambda: FakePW()),
            mock.patch.object(browser, "available", return_value=True),
        ]
        for p in self._patchers:
            p.start()
        browser._pw = browser._ctx = browser._page = None
        browser._set(url="", title="", active=False, headed=False,
                     takeover=False, error="", actions=[])

    def tearDown(self):
        for p in self._patchers:
            p.stop()
        browser._pw = browser._ctx = browser._page = None
        browser._set(url="", title="", active=False, headed=False,
                     takeover=False, error="", actions=[])

    def _write_disk(self, **kw):
        import json
        disk = {"active": True, "headed": False, "takeover": False,
                "url": "", "title": "", "error": "", "actions": [],
                "pid": 999999}  # dead pid: previous process gone
        disk.update(kw)
        browser._state_file().write_text(json.dumps(disk),
                                         encoding="utf-8")

    def test_takeover_opens_disk_url_not_blank(self):
        self._write_disk(url=self.SIGNIN, title="Sign in")
        s = browser.set_takeover(True)
        self.assertEqual(self.launches, [False])  # headed
        self.assertEqual(self.pages[0].gotos, [self.SIGNIN])
        self.assertEqual(self.pages[0].url, self.SIGNIN)
        self.assertTrue(s["takeover"])
        self.assertEqual(s["url"], self.SIGNIN)

    def test_takeover_falls_back_to_last_action_url(self):
        self._write_disk(url="", actions=[
            {"time": "13:00:00", "action": "opening",
             "detail": f"open {self.SIGNIN}"},
            {"time": "13:00:05", "action": "open",
             "detail": self.SIGNIN}])
        browser.set_takeover(True)
        self.assertEqual(self.pages[0].url, self.SIGNIN)

    def test_takeover_retries_failed_goto(self):
        self.fail_gotos = 1
        self._write_disk(url=self.SIGNIN)
        browser.set_takeover(True)
        self.assertEqual(self.pages[0].gotos,
                         [self.SIGNIN, self.SIGNIN])
        self.assertEqual(self.pages[0].url, self.SIGNIN)

    def test_hand_back_keeps_current_page(self):
        self._write_disk(url=self.SIGNIN)
        browser.set_takeover(True)
        # user signed in and landed on the PR list
        self.pages[0].url = "https://bitbucket.example.com/pull-requests"
        s = browser.set_takeover(False)
        self.assertEqual(self.launches, [False, True])  # headed, headless
        self.assertEqual(self.pages[1].url,
                         "https://bitbucket.example.com/pull-requests")
        self.assertFalse(s["takeover"])

    def test_release_request_written_for_live_owner(self):
        import json
        import subprocess
        import sys
        proc = subprocess.Popen([sys.executable, "-c",
                                 "import time; time.sleep(30)"])
        try:
            self._write_disk(url=self.SIGNIN, pid=proc.pid)
            self.assertFalse(browser._request_release(timeout=0.3))
            disk = json.loads(browser._state_file().read_text(
                encoding="utf-8"))
            self.assertEqual(disk["release_request"]["by"], os.getpid())
        finally:
            proc.terminate()
            proc.wait()

    def test_owner_closes_on_release_request(self):
        import json
        import time as _time
        page = _FakePage()
        page.url = self.SIGNIN
        ctx = _FakeCtx(page)
        browser._ctx, browser._page = ctx, page
        browser._set(url=self.SIGNIN, active=True, headed=False)
        disk = json.loads(browser._state_file().read_text(
            encoding="utf-8"))
        disk["release_request"] = {"by": 424242, "ts": _time.time()}
        browser._state_file().write_text(json.dumps(disk),
                                         encoding="utf-8")
        self.assertTrue(browser._check_release_request())
        self.assertTrue(ctx.closed)
        self.assertIsNone(browser._ctx)


class CloseBrowserTest(unittest.TestCase):
    """Task done -> browser tab closes, panel state cleared,
    profile/session + last_url kept for follow-ups."""

    URL = "https://bitbucket.example.com/pull-requests"

    def setUp(self):
        browser._pw = browser._ctx = browser._page = None
        browser._set(url="", title="", active=False, headed=False,
                     takeover=False, error="", actions=[],
                     last_url="")

    def tearDown(self):
        browser._pw = browser._ctx = browser._page = None
        browser._set(url="", title="", active=False, headed=False,
                     takeover=False, error="", actions=[],
                     last_url="")

    def test_close_own_context_clears_state_keeps_last_url(self):
        page = _FakePage()
        page.url = self.URL
        ctx = _FakeCtx(page)
        browser._ctx, browser._page = ctx, page
        browser._shot_file().write_bytes(b"png")
        browser._set(url=self.URL, title="PRs", active=True,
                     headed=False)
        s = browser.close_browser()
        self.assertTrue(ctx.closed)
        self.assertFalse(s["active"])
        self.assertEqual(s["url"], "")
        self.assertEqual(s["title"], "")
        self.assertFalse(browser._shot_file().exists())
        # follow-ups can still reopen the page
        self.assertEqual(browser.last_url(), self.URL)

    def test_close_never_yanks_takeover(self):
        page = _FakePage()
        page.url = self.URL
        ctx = _FakeCtx(page)
        browser._ctx, browser._page = ctx, page
        browser._set(url=self.URL, active=True, headed=True,
                     takeover=True)
        s = browser.close_browser()
        self.assertFalse(ctx.closed)
        self.assertTrue(s["takeover"])


class DefaultDepsTest(unittest.TestCase):
    def test_browser_and_vault_are_default_dependencies(self):
        from pathlib import Path
        text = (Path(__file__).parent.parent
                / "pyproject.toml").read_text(encoding="utf-8")
        deps = [line for line in text.splitlines()
                if line.startswith("dependencies =")][0]
        self.assertIn("playwright", deps)
        self.assertIn("keyring", deps)
        # extras stay as harmless aliases
        self.assertIn('browser = ["playwright>=1.40"]', text)
        self.assertIn('vault = ["keyring>=24"]', text)
