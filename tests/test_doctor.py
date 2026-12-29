import os
import tempfile
import unittest
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import browser, copilot, doctor  # noqa: E402
from rohost.browser import browse  # noqa: E402


class FakeChromium:
    def __init__(self, exe):
        self.executable_path = exe


class FakePW:
    def __init__(self, exe):
        self.chromium = FakeChromium(exe)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class ReadinessTest(unittest.TestCase):
    def setUp(self):
        browser._readiness_cache = None
        self.addCleanup(setattr, browser, "_readiness_cache", None)

    def test_playwright_missing(self):
        with mock.patch.object(browser, "_playwright", return_value=None):
            r = browser.readiness(force=True)
        self.assertFalse(r["ready"])
        self.assertIn('pip install "rohost[browser]"', r["fix"])
        self.assertIn("playwright install chromium", r["hint"])

    def test_chromium_missing(self):
        fake = lambda: FakePW("/nope/chromium")  # noqa: E731
        with mock.patch.object(browser, "_playwright", return_value=fake):
            r = browser.readiness(force=True)
        self.assertTrue(r["playwright"])
        self.assertFalse(r["chromium"])
        self.assertEqual(r["fix"], ["playwright install chromium"])

    def test_ready(self):
        fake = lambda: FakePW(__file__)  # noqa: E731 — existing path
        with mock.patch.object(browser, "_playwright", return_value=fake):
            r = browser.readiness(force=True)
        self.assertTrue(r["ready"])
        self.assertIsNone(r["hint"])

    def test_browse_failure_is_loud_and_recorded(self):
        not_ready = {"playwright": False, "chromium": False,
                     "ready": False, "detail": "no playwright",
                     "fix": ["playwright install chromium"],
                     "hint": browser.INSTALL_HINT}
        with mock.patch.object(browser, "readiness",
                               return_value=not_ready):
            out = browse("https://www.google.com/search?q=gradle")
        self.assertIn("playwright install chromium", out["error"])
        actions = [a["action"] for a in browser.state()["actions"]]
        # start + error recorded -> panel auto-opens, never silent
        self.assertIn("opening", actions)
        self.assertIn("error", actions)

    def test_screenshot_file_served_without_playwright(self):
        png = b"\x89PNG\r\n\x1a\nfake"
        browser._shot_file().write_bytes(png)
        with mock.patch.object(browser, "available", return_value=False):
            self.assertEqual(browser.screenshot_png(), png)
        self.assertIsNotNone(browser.state()["screenshot_mtime"])


class DoctorTest(unittest.TestCase):
    def test_checks_cover_everything_with_fixes(self):
        rows = doctor.checks()
        names = [r["name"] for r in rows]
        for expected in ("Copilot CLI", "Copilot link", "Node.js (UI)",
                         "Playwright", "Chromium (browser)",
                         "MCP config", "Port 8765 (UI)"):
            self.assertIn(expected, names)
        for row in rows:
            if not row["ok"]:
                self.assertTrue(row["fix"], row["name"])


class BrowserDirectiveTest(unittest.TestCase):
    def test_research_prompt_requires_browser_open(self):
        prompt = copilot.build_prompt(
            "research on gradle latest version, do google search",
            [], [])
        self.assertIn("Browser required", prompt)
        self.assertIn("browser_open", prompt)
        self.assertIn("google.com/search", prompt)

    def test_preamble_must_call_browser(self):
        self.assertIn("FIRST action MUST", copilot.PREAMBLE)


if __name__ == "__main__":
    unittest.main()
