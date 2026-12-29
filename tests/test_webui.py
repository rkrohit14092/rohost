import json, os, tempfile, unittest
from pathlib import Path
from unittest import mock
os.environ["ROHOST_HOME"] = tempfile.mkdtemp()
from rohost.store import Store
from rohost import webui
from rohost.webui import PAGE, copilot_status, state_payload

class WebUiTest(unittest.TestCase):
    def test_page_and_state(self):
        self.assertIn("Rohost", PAGE)
        # nav must work even if later script init fails
        self.assertIn("window.showView", PAGE)
        self.assertIn('onclick="showView(', PAGE)
        # a literal newline inside a JS string kills the whole script
        self.assertNotIn("join('" + chr(10) + "')", PAGE)
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        store.goal_add("Switch jobs")
        payload = state_payload(store)
        self.assertEqual(payload["goals"][0]["title"], "Switch jobs")

    def test_copilot_link_pill(self):
        # always-visible pill in sidebar and header, polled every 15s
        for marker in ('id="copilot-pill"', 'id="copilot-pill-header"',
                       "Copilot linked", "Copilot not linked",
                       "Copilot not installed",
                       "setInterval(()=>{try{copilotStatus()}"):
            self.assertIn(marker, PAGE)
        self.assertNotIn("GitHub " + "Copilot", PAGE)
        self.assertNotIn("M" + "use", PAGE)

    def _status(self, which, env=None, config=None):
        home = Path(tempfile.mkdtemp())
        if config is not None:
            (home / "config.json").write_text(config)
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("COPILOT_GITHUB_TOKEN", "GH_TOKEN",
                              "GITHUB_TOKEN")}
        clean["COPILOT_HOME"] = str(home)
        clean.update(env or {})
        webui._last_copilot_state = None
        webui._gh_auth_cache = (0.0, False)
        with mock.patch.dict(os.environ, clean, clear=True), \
                mock.patch.object(webui.shutil, "which", which):
            return copilot_status()

    def test_copilot_status_states(self):
        only_copilot = lambda name: "/bin/copilot" if name == "copilot" else None
        s = self._status(lambda name: None)
        self.assertEqual((s["state"], s["linked"]), ("not_installed", False))
        s = self._status(only_copilot)
        self.assertEqual((s["state"], s["linked"]), ("not_linked", False))
        # completed `copilot login` recorded in JSONC config
        s = self._status(only_copilot, config=(
            '// Copilot config\n{"loggedInUsers": '
            '[{"host": "github.com", "login": "someone"}], '
            '"lastLoggedInUser": {"host": "github.com", '
            '"login": "someone"}}'))
        self.assertEqual((s["state"], s["account"]), ("linked", "someone"))
        # token environment variable counts as linked, value never exposed
        s = self._status(only_copilot, env={"COPILOT_GITHUB_TOKEN": "secret"})
        self.assertEqual(s["state"], "linked")
        self.assertNotIn("secret", json.dumps(s))

    def test_appearance_presets_and_browser_panel(self):
        for marker in ("Appearance", 'data-preset-option="auto"',
                       'data-preset-option="neutral-dark"',
                       'data-preset-option="midnight"',
                       'data-preset-option="warm-light"',
                       'data-preset-option="clean-light"',
                       "rohost-preset", "applyPreset",
                       'id="browser-panel"', 'id="browser-toggle"',
                       'id="browser-dot"', "Take over",
                       "Hand back to Rohost", "/api/browser/state",
                       "/api/browser/screenshot", "/api/browser/takeover",
                       "setBrowserPanel(true)", "browserClosedFor"):
            self.assertIn(marker, PAGE)
        self.assertNotIn("GitHub " + "Copilot", PAGE)
        self.assertNotIn("M" + "use", PAGE)

    def test_logo_mark_and_favicon(self):
        # mint coder-creature PNG logo in rail, welcome, thinking avatar
        self.assertEqual(PAGE.count('class="logo-mark mascot m-bob"'), 2)
        self.assertEqual(PAGE.count('src="/logo.png"'), 4)  # +2 crossfade layers
        self.assertIn('rel="icon" type="image/png" href="/favicon.png"',
                      PAGE)
        root = Path(__file__).resolve().parent.parent
        for rel, magic in (("assets/logo.png", b"\x89PNG"),
                           ("assets/favicon.png", b"\x89PNG"),
                           ("src/rohost/logo.png", b"\x89PNG"),
                           ("src/rohost/favicon.png", b"\x89PNG")):
            data = (root / rel).read_bytes()
            self.assertTrue(data.startswith(magic), rel)
            self.assertGreater(len(data), 1000, rel)
        # old house SVG kept as fallback file
        svg = (root / "assets" / "logo.svg").read_text()
        self.assertIn('viewBox="0 0 64 64"', svg)
        self.assertNotIn("gradient", svg)

    def test_sidebar_collapse(self):
        for marker in ('id="sidebar"', 'id="sidebar-toggle"',
                       'aria-controls="sidebar"', "toggleSidebar",
                       "rohost-sidebar", "data-sidebar=collapsed",
                       "dataset.sidebar", 'title="Settings"',
                       'title="New chat"'):
            self.assertIn(marker, PAGE)
        self.assertNotIn("GitHub " + "Copilot", PAGE)
        self.assertNotIn("M" + "use", PAGE)

    def test_sleek_dark_default(self):
        # sleek neutral dark + slim rail are the first-run defaults
        for marker in ("p||'neutral-dark'", "sb!=='expanded'",
                       'placeholder="Message Rohost"', "--col:760px",
                       "border-radius:32px","activity-chip",
                       "chipFor","Opening browser","Running tests"):
            self.assertIn(marker, PAGE)

    def test_copy_buttons_on_messages(self):
        for marker in ("makeCopyBtn", "copyText", "navigator.clipboard",
                       "execCommand('copy')", "'Copied'", "copy-btn",
                       "msg-actions", "renderRich", "code-copy",
                       "'Copy code'", "revealCopy",
                       "@media(hover:none){.copy-btn"):
            self.assertIn(marker, PAGE)
        # copy wired into plain messages and streamed finish
        self.assertIn("makeCopyBtn(()=>msg.dataset.copyText", PAGE)
        self.assertIn("makeCopyBtn(\n          ()=>body.dataset.copyText",
                      PAGE)
        # JS regex escapes must survive the Python page string intact
        self.assertIn(r"split(/```[^\n`]*\n?/)", PAGE)
        self.assertIn(r"part.replace(/\n$/,'')", PAGE)
        self.assertNotIn("GitHub " + "Copilot", PAGE)
        self.assertNotIn("M" + "use", PAGE)

    def test_animated_mascot_logo(self):
        self.assertEqual(PAGE.count('class="logo-mark mascot m-bob"'), 2)
        for marker in ("m-bob", "mascot-float", "mascot-working",
                       "mascot-wiggle", "body.working .mascot",
                       "border-radius:50%", "object-fit:cover",
                       "setWorking(true)", "setWorking(false)",
                       "prefers-reduced-motion"):
            self.assertIn(marker, PAGE)
        logo = Path(__file__).resolve().parent.parent / "assets" / "logo.svg"
        svg = logo.read_text()
        for marker in ("m-bob", "m-eye", "@keyframes blink",
                       "prefers-reduced-motion", "prefers-color-scheme: dark"):
            self.assertIn(marker, svg)
        self.assertNotIn("gradient", svg)

    def test_mascot_variants_per_task(self):
        root = Path(__file__).resolve().parent.parent
        for name in ("thinking", "browsing", "coding", "success"):
            for rel in (f"assets/mascot/{name}.png",
                        f"ui/public/mascot/{name}.png",
                        f"src/rohost/mascot/{name}.png"):
                data = (root / rel).read_bytes()
                self.assertTrue(data.startswith(b"\x89PNG"), rel)
            self.assertIn(f"/mascot/{name}.png", PAGE)
        for marker in ("MASCOT_STATES", "paintMascot", "refreshMascot",
                       "mascotForChip", "setApprovalWaiting",
                       "mascot-layer", "mascot-badge", "successUntil",
                       "Date.now()+3000"):
            self.assertIn(marker, PAGE)
        self.assertIn('"mascot/*.png"',
                      (root / "pyproject.toml").read_text())

if __name__ == "__main__":
    unittest.main()

