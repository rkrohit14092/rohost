import os, tempfile, unittest
os.environ["ROHOST_HOME"] = tempfile.mkdtemp()
from rohost.local_brain import build_payload, parse_response, run_local

class LocalBrainTest(unittest.TestCase):
    def test_ollama_payload(self):
        url, payload = build_payload("hi", "llama3.1", "http://localhost:11434")
        self.assertTrue(url.endswith("/api/chat"))
        self.assertEqual(payload["model"], "llama3.1")
    def test_openai_compat_payload(self):
        url, _ = build_payload("hi", "m", "http://localhost:1234/v1")
        self.assertTrue(url.endswith("/v1/chat/completions"))
    def test_parse_both(self):
        self.assertEqual(parse_response({"message": {"content": "a"}}), "a")
        self.assertEqual(parse_response(
            {"choices": [{"message": {"content": "b"}}]}), "b")
    def test_dry_run_is_local(self):
        code, out = run_local("hi", [], [], dry_run=True)
        self.assertEqual(code, 0)
        self.assertIn("nothing leaves", out)

if __name__ == "__main__":
    unittest.main()
