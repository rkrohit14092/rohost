import os
import tempfile
import unittest

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost.browser import browse, profile_dir  # noqa: E402


class BrowserTest(unittest.TestCase):
    def test_action_without_confirm_is_refused(self):
        out = browse("https://example.com", action="click",
                     selector="#buy", confirm=False)
        self.assertIn("approval required", out["error"])

    def test_profile_lives_in_son_home(self):
        self.assertIn("browser-profile", str(profile_dir()))


if __name__ == "__main__":
    unittest.main()
