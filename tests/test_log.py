import io
import os
import re
import unittest
from contextlib import redirect_stdout
from unittest import mock

from rohost.log import log, snippet


class TestLog(unittest.TestCase):
    def test_timestamped_line_to_stdout(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            log("http", "GET / -> 200")
        self.assertRegex(buf.getvalue(),
                         r"^\[\d{2}:\d{2}:\d{2}\] http\s+GET / -> 200\n$")

    def test_off_switch(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"ROHOST_LOG": "off"}):
            with redirect_stdout(buf):
                log("chat", "ask received")
        self.assertEqual(buf.getvalue(), "")

    def test_snippet_truncates_and_flattens(self):
        self.assertEqual(snippet("a\n b\tc"), "a b c")
        out = snippet("x" * 200)
        self.assertEqual(len(out), 80)
        self.assertTrue(out.endswith("…"))


if __name__ == "__main__":
    unittest.main()
