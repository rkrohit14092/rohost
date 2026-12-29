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
