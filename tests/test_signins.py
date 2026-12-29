import io
import json
import os
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import signins, vault  # noqa: E402
from rohost.log import set_stream  # noqa: E402
from rohost.mcp_server import call_tool  # noqa: E402
from rohost.store import Store  # noqa: E402
from rohost.webui import settings_payload, state_payload  # noqa: E402

PASSWORD = "s3cret-P@ssw0rd!"
SIGNIN_RESULT = {
    "url": "https://bitbucket.org/account/signin/",
    "title": "Log in to Bitbucket",
    "text": "Log in", "links": [],
    "signin": {"site": "bitbucket.org",
               "url": "https://bitbucket.org/account/signin/",
               "title": "Log in to Bitbucket",
               "status": "sign-in-required"},
}
SIGNED_IN = {"url": "https://bitbucket.org/dashboard/",
             "title": "Dashboard", "text": "Pull requests", "links": []}


class FakeVault:
    """In-memory stand-in for the OS keychain."""

    def __init__(self, available=True):
        self.data = {}
        self.available = available

    def patch(self):
        return mock.patch.multiple(
            vault,
            vault_available=lambda: self.available,
            vault_set=self._set, vault_get=self._get,
            vault_delete=self._delete,
            store_name=lambda: "Windows Credential Manager")

    def _set(self, name, secret):
        if not self.available:
            return False
        self.data[name] = secret
        return True

    def _get(self, name):
        return self.data.get(name)

    def _delete(self, name):
        return self.data.pop(name, None) is not None


class DetectionTest(unittest.TestCase):
    def test_site_key(self):
        self.assertEqual(signins.site_key(
            "https://www.Bitbucket.org/account/signin/"), "bitbucket.org")
        self.assertEqual(signins.site_key("not a url"), "")

    def test_detect_signin(self):
        self.assertTrue(signins.detect_signin(
            "https://bitbucket.org/account/signin/", "Log in"))
        self.assertTrue(signins.detect_signin(
            "https://example.com/", "Welcome", has_password=True))
        self.assertTrue(signins.detect_signin(
            "https://id.atlassian.com/login", ""))
        self.assertFalse(signins.detect_signin(
            "https://bitbucket.org/dashboard/", "Dashboard"))
        self.assertFalse(signins.detect_signin(
            "https://example.com/blog/signing-bonus", "News"))


class SigninFlowTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(Path(tempfile.mkdtemp()) / "t.db")
        self.fake = FakeVault()
        self.fills = []

    def fill(self, url, username, password):
        self.fills.append((url, username, password))
        return dict(SIGNED_IN)

    def test_card_save_and_fill_continues_same_run(self):
        def submit_when_pending():
            for _ in range(100):
                pending = self.store.signin_request_list()
                if pending:
                    out = signins.submit_signin(
                        self.store, pending[0]["id"], "rohit", PASSWORD)
                    assert out["ok"], out
                    return
                time.sleep(0.05)
            raise AssertionError("card never appeared")

        t = threading.Thread(target=submit_when_pending)
        t.start()
        with self.fake.patch():
            out = signins.handle_signin(
                self.store, dict(SIGNIN_RESULT), fill_fn=self.fill,
                timeout=10)
        t.join()
        self.assertEqual(out["url"], SIGNED_IN["url"])
        self.assertEqual(out["signin"]["status"], "signed-in")
        self.assertEqual(self.fills[0][1:], ("rohit", PASSWORD))
        # saved in keychain + index (site/username only)
        with self.fake.patch():
            self.assertEqual(
                signins.get_credential("bitbucket.org",
                                       base=self.store.base),
                ("rohit", PASSWORD))
            self.assertEqual(
                signins.saved_signins(base=self.store.base),
                [{"site": "bitbucket.org", "username": "rohit"}])
        index = (self.store.base / "signins.json").read_text()
        self.assertNotIn(PASSWORD, index)
        self.assertEqual(self.store.signin_request_list(), [])

    def test_saved_credential_approval_card_then_fill(self):
        with self.fake.patch():
            signins.save_credential("bitbucket.org", "rohit", PASSWORD,
                                    base=self.store.base)

            def approve_when_pending():
                for _ in range(100):
                    pending = self.store.approval_list()
                    if pending:
                        payload = pending[0]["payload"]
                        assert payload["site"] == "bitbucket.org"
                        assert payload["username"] == "rohit"
                        assert PASSWORD not in json.dumps(payload)
                        self.store.approval_decide(pending[0]["id"], True)
                        return
                    time.sleep(0.05)
                raise AssertionError("approval never appeared")

            t = threading.Thread(target=approve_when_pending)
            t.start()
            out = signins.handle_signin(
                self.store, dict(SIGNIN_RESULT), fill_fn=self.fill,
                timeout=10)
            t.join()
        self.assertEqual(out["signin"]["status"], "signed-in")
        self.assertEqual(self.fills[0][1:], ("rohit", PASSWORD))
        # no credential card needed this time
        self.assertEqual(self.store.signin_request_list(), [])

    def test_saved_credential_denied_does_not_fill(self):
        with self.fake.patch():
            signins.save_credential("bitbucket.org", "rohit", PASSWORD,
                                    base=self.store.base)
            t = threading.Thread(target=lambda: [
                self.store.approval_decide(p[0]["id"], False)
                for p in [self._wait_approval()]])
            t.start()
            out = signins.handle_signin(
                self.store, dict(SIGNIN_RESULT), fill_fn=self.fill,
                timeout=10)
            t.join()
        self.assertIn("denied", out["error"])
        self.assertEqual(self.fills, [])

    def _wait_approval(self):
        for _ in range(100):
            pending = self.store.approval_list()
            if pending:
                return pending
            time.sleep(0.05)
        raise AssertionError("approval never appeared")

    def test_no_keychain_refuses_plaintext(self):
        fake = FakeVault(available=False)

        def submit_when_pending():
            for _ in range(100):
                pending = self.store.signin_request_list()
                if pending:
                    out = signins.submit_signin(
                        self.store, pending[0]["id"], "rohit", PASSWORD)
                    assert "error" in out and "plain text" in out["error"]
                    return
                time.sleep(0.05)

        t = threading.Thread(target=submit_when_pending)
        t.start()
        with fake.patch():
            out = signins.handle_signin(
                self.store, dict(SIGNIN_RESULT), fill_fn=self.fill,
                timeout=10)
        t.join()
        self.assertIn("plain text", out["error"])
        self.assertEqual(self.fills, [])
        self.assertEqual(fake.data, {})
        self.assertFalse((self.store.base / "signins.json").exists())

    def test_cancel_and_timeout(self):
        with self.fake.patch():
            out = signins.handle_signin(
                self.store, dict(SIGNIN_RESULT), fill_fn=self.fill,
                timeout=0.6)
        self.assertIn("timed out", out["error"])
        self.assertEqual(self.store.signin_request_list(), [])

    def test_non_signin_passes_through(self):
        out = signins.handle_signin(self.store, dict(SIGNED_IN),
                                    fill_fn=self.fill)
        self.assertEqual(out, SIGNED_IN)
        self.assertEqual(self.fills, [])

    def test_delete_signin(self):
        with self.fake.patch():
            signins.save_credential("bitbucket.org", "rohit", PASSWORD,
                                    base=self.store.base)
            self.assertTrue(signins.delete_signin(
                "bitbucket.org", base=self.store.base))
            self.assertIsNone(signins.get_credential(
                "bitbucket.org", base=self.store.base))
            self.assertEqual(signins.saved_signins(base=self.store.base),
                             [])


class NoLeakageTest(unittest.TestCase):
    def test_password_never_in_logs_state_or_settings(self):
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        fake = FakeVault()
        buf = io.StringIO()
        set_stream(buf)
        try:
            with fake.patch():
                rid = store.signin_request_add(
                    "bitbucket.org", SIGNIN_RESULT["url"], "Log in")
                # card is visible in state poll, without secrets
                state = state_payload(store)
                self.assertEqual(len(state["signin_requests"]), 1)
                self.assertNotIn(PASSWORD, json.dumps(state))
                out = signins.submit_signin(store, rid, "rohit", PASSWORD)
                self.assertTrue(out["ok"])
                self.assertNotIn(PASSWORD, json.dumps(out))
                self.assertNotIn(PASSWORD,
                                 json.dumps(state_payload(store)))
                # settings list: site + username only
                with mock.patch("rohost.signins.saved_signins",
                                return_value=[{"site": "bitbucket.org",
                                               "username": "rohit"}]):
                    payload = settings_payload()
                self.assertNotIn(PASSWORD, json.dumps(payload))
                self.assertEqual(payload["signins"][0]["username"],
                                 "rohit")
        finally:
            set_stream(None)
        self.assertNotIn(PASSWORD, buf.getvalue())
        # nothing secret in SQLite either
        rows = store.conn.execute(
            "SELECT * FROM signin_requests").fetchall()
        self.assertNotIn(PASSWORD, json.dumps([dict(r) for r in rows]))


class McpSigninTest(unittest.TestCase):
    def test_browser_open_signin_flow_via_mcp(self):
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        fake = FakeVault()

        def submit_when_pending():
            for _ in range(100):
                pending = store.signin_request_list()
                if pending:
                    signins.submit_signin(store, pending[0]["id"],
                                          "rohit", PASSWORD)
                    return
                time.sleep(0.05)

        t = threading.Thread(target=submit_when_pending)
        t.start()
        with fake.patch(), \
                mock.patch("rohost.browser.browse",
                           return_value=dict(SIGNIN_RESULT)), \
                mock.patch("rohost.browser.fill_signin",
                           return_value=dict(SIGNED_IN)) as fill:
            out = json.loads(call_tool(
                store, "browser_open",
                {"url": "https://bitbucket.org/dashboard/"}))
        t.join()
        fill.assert_called_once()
        self.assertEqual(fill.call_args[0][1:], ("rohit", PASSWORD))
        self.assertEqual(out["signin"]["status"], "signed-in")
        self.assertNotIn(PASSWORD, json.dumps(out))


class UiMarkersTest(unittest.TestCase):
    def test_node_ui_has_credential_card_and_settings(self):
        root = Path(__file__).resolve().parent.parent
        html = (root / "ui/public/index.html").read_text(encoding="utf-8")
        js = (root / "ui/public/app.js").read_text(encoding="utf-8")
        self.assertIn('id="signin-overlay"', html)
        self.assertIn('type="password"', html)
        self.assertIn("Saved sign-ins", html)
        self.assertIn("renderSigninCard", js)
        self.assertIn("/api/signin", js)
        self.assertIn("data-signin-del", js)
        # password field cleared on submit/cancel
        self.assertIn("passwordEl.value = ''", js)

    def test_fallback_ui_has_credential_card(self):
        from rohost.webui import render_page
        page = render_page()
        self.assertIn('id="signin-overlay"', page)
        self.assertIn('type="password"', page)
        self.assertIn("Saved sign-ins", page)
        self.assertIn("renderSigninCard", page)


if __name__ == "__main__":
    unittest.main()
