import json, os, re, shutil, socket, subprocess, tempfile, threading
import time, unittest, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
os.environ["ROHOST_HOME"] = tempfile.mkdtemp()
from rohost import nodeui, webui
from rohost.buildinfo import build_info, version_stamp

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def get(url, data=None, timeout=5):
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        headers = {k.title(): v for k, v in r.headers.items()}
        return r.status, headers, r.read().decode("utf-8", "replace")


class VersionStampTest(unittest.TestCase):
    def test_build_info_shape(self):
        info = build_info()
        self.assertEqual(info["app"], "rohost")
        self.assertRegex(info["stamp"],
                         r"^v\d+\.\d+\.\d+( · [0-9a-f]{7,40})? · "
                         r"\d{4}-\d{2}-\d{2}$")
        if info["commit"]:
            self.assertIn(info["commit"], info["stamp"])

    def test_page_shows_stamp_footer_and_about(self):
        page = webui.render_page()
        self.assertNotIn("__ROHOST_BUILD__", page)
        self.assertGreaterEqual(page.count(version_stamp()), 3)
        for marker in ('id="build-stamp"', 'id="about-version"',
                       'id="side-version"'):
            self.assertIn(marker, page)

    def test_settings_payload_has_version(self):
        payload = webui.settings_payload()
        self.assertEqual(payload["version"]["stamp"], version_stamp())


class ProbeTest(unittest.TestCase):
    def _fake(self, handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def test_probe_free_port(self):
        self.assertIsNone(
            webui.probe_existing_server("127.0.0.1", free_port()))

    def test_probe_current_rohost(self):
        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                body = json.dumps(build_info()).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers(); self.wfile.write(body)
            def log_message(self, *a): pass
        found = webui.probe_existing_server("127.0.0.1", self._fake(H))
        self.assertEqual(found["app"], "rohost")
        self.assertFalse(found["legacy"])
        self.assertEqual(found["stamp"], version_stamp())

    def test_probe_legacy_rohost_and_other(self):
        class Legacy(BaseHTTPRequestHandler):
            def do_GET(self):
                body = b"<html><head><title>Rohost \xe2\x80\x94 x</title>"
                self.send_response(200); self.end_headers()
                self.wfile.write(body)
            def log_message(self, *a): pass
        found = webui.probe_existing_server("127.0.0.1", self._fake(Legacy))
        self.assertEqual((found["app"], found["legacy"]), ("rohost", True))

        class Other(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200); self.end_headers()
                self.wfile.write(b"some other app")
            def log_message(self, *a): pass
        found = webui.probe_existing_server("127.0.0.1", self._fake(Other))
        self.assertEqual(found["app"], "other")

    def test_serve_ui_warns_instead_of_double_start(self):
        logs = []
        with mock.patch.object(webui, "probe_existing_server",
                               return_value={"app": "rohost", "legacy": True,
                                             "stamp": "older build"}), \
                mock.patch.object(webui, "log",
                                  lambda tag, msg: logs.append(msg)):
            self.assertEqual(webui.serve_ui(port=free_port()), 0)
        joined = " ".join(logs)
        self.assertIn("already running", joined)
        self.assertIn("Ctrl-C", joined)
        self.assertIn(version_stamp(), joined)

    def test_run_ui_falls_back_without_node(self):
        with mock.patch.object(webui, "probe_existing_server",
                               return_value=None), \
                mock.patch.object(nodeui.shutil, "which",
                                  return_value=None), \
                mock.patch.object(webui, "serve_ui",
                                  return_value=7) as fallback:
            self.assertEqual(nodeui.run_ui(port=free_port()), 7)
            fallback.assert_called_once()


class NodeUiFilesTest(unittest.TestCase):
    def test_ui_files_and_markers(self):
        ui = ROOT / "ui"
        for rel in ("package.json", "server.mjs", "public/index.html",
                    "public/styles.css", "public/app.js"):
            self.assertTrue((ui / rel).is_file(), rel)
        pkg = json.loads((ui / "package.json").read_text())
        self.assertEqual(pkg["scripts"]["start"], "node server.mjs")
        self.assertNotIn("dependencies", pkg)  # zero npm deps
        html = (ui / "public/index.html").read_text()
        js = (ui / "public/app.js").read_text()
        css = (ui / "public/styles.css").read_text()
        for marker in ('id="build-stamp"', 'id="about-version"',
                       'placeholder="Message"', 'id="browser-panel"',
                       'id="chat-list"', "Soul &amp; skills"):
            self.assertIn(marker, html)
        for marker in ("/api/ask/stream", "activity-chip", "option-btn",
                       "makeCopyBtn", "Copy code", "mascot", "m-bob",
                       '/logo.png',
                       "/api/copilot", "/api/settings/model",
                       "/api/browser/takeover", "/api/approve",
                       "/api/version", "loadChats",
                       # inline markdown: links/bold/code in bubbles
                       "appendInline", "md-link", "inline-code",
                       "noopener noreferrer"):
            self.assertIn(marker, js)
        self.assertIn(".bubble .md-link", css)
        for marker in ("mascot-float", "mascot-working", "mascot-wiggle",
                       "body.working .mascot", "border-radius:50%",
                       "object-fit:cover"):
            self.assertIn(marker, css)
        self.assertIn('rel="icon" type="image/png" href="/favicon.png"',
                      html)
        for name in ("thinking", "browsing", "coding", "success"):
            self.assertIn(f"/mascot/{name}.png", js)
            data = (ui / f"public/mascot/{name}.png").read_bytes()
            self.assertTrue(data.startswith(b"\x89PNG"), name)
        for marker in ("MASCOT_STATES", "paintMascot", "mascotForActivity",
                       "setApprovalWaiting", "successUntil"):
            self.assertIn(marker, js)
        for marker in ("mascot-layer", "mascot-badge",
                       "transition:opacity .35s"):
            self.assertIn(marker, css)
        self.assertIn('id="mascot-badge"', html)
        for rel in ("public/logo.png", "public/favicon.png"):
            data = (ui / rel).read_bytes()
            self.assertTrue(data.startswith(b"\x89PNG"), rel)
        # reference look: near-black canvas, taupe user bubble, pill composer
        for marker in ("--bg:#171717", "--me:#93876f", "--agent:#262626",
                       "border-radius:999px", "width:68px"):
            self.assertIn(marker, css)
        for text in (html, js, css):
            self.assertNotIn("GitHub " + "Copilot", text)
            self.assertNotIn("M" + "use", text)
        self.assertEqual(nodeui.find_ui_dir(), ui)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class LiveServersTest(unittest.TestCase):
    def test_backend_and_node_proxy_with_sse(self):
        backend_port, ui_port = free_port(), free_port()
        threading.Thread(target=webui.serve_ui,
                         kwargs={"port": backend_port},
                         daemon=True).start()
        for _ in range(50):
            if webui.probe_existing_server("127.0.0.1", backend_port):
                break
            time.sleep(0.1)
        # backend: no-cache + version + stamp in page
        status, headers, body = get(f"http://127.0.0.1:{backend_port}/")
        self.assertEqual(status, 200)
        self.assertIn("no-store", headers.get("Cache-Control", ""))
        self.assertIn(version_stamp(), body)
        status, headers, body = get(
            f"http://127.0.0.1:{backend_port}/api/version")
        self.assertEqual(json.loads(body)["stamp"], version_stamp())
        self.assertIn("no-store", headers.get("Cache-Control", ""))

        env = {**os.environ, "PORT": str(ui_port),
               "ROHOST_BACKEND": f"http://127.0.0.1:{backend_port}"}
        proc = subprocess.Popen(
            ["node", str(ROOT / "ui" / "server.mjs")],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True)
        self.addCleanup(proc.terminate)
        base = f"http://127.0.0.1:{ui_port}"
        for _ in range(50):
            try:
                status, headers, body = get(base + "/")
                break
            except OSError:
                time.sleep(0.1)
        self.assertEqual(status, 200)
        self.assertIn("no-store", headers.get("Cache-Control", ""))
        self.assertIn('placeholder="Message"', body)
        for path in ("/styles.css", "/app.js"):
            status, headers, _ = get(base + path)
            self.assertEqual(status, 200, path)
            self.assertIn("no-store", headers.get("Cache-Control", ""))
        # proxied API + version
        status, _, body = get(base + "/api/version")
        self.assertEqual(json.loads(body)["app"], "rohost")
        # SSE through the proxy: fast-path greeting streams back
        status, headers, body = get(
            base + "/api/ask/stream",
            data=json.dumps({"text": "hello"}).encode())
        self.assertEqual(status, 200)
        self.assertIn("text/event-stream",
                      headers.get("Content-Type", ""))
        self.assertIn('"type": "start"', body)
        self.assertIn('"type": "done"', body)
        # screenshot PNG intact through proxy, incl. ?t= cache-bust
        # (exact-path routing used to return the HTML page instead)
        from rohost import browser as browser_mod
        png = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4
        browser_mod._shot_file().write_bytes(png)
        for url in (f"http://127.0.0.1:{backend_port}"
                    "/api/browser/screenshot?t=123",
                    base + "/api/browser/screenshot?t=123"):
            with urllib.request.urlopen(url, timeout=5) as r:
                self.assertEqual(r.status, 200, url)
                self.assertIn("image/png",
                              r.headers.get("Content-Type", ""))
                self.assertEqual(r.read(), png, url)
        # second rohost ui on the same port is detected, not silent
        logs = []
        with mock.patch.object(nodeui, "log",
                               lambda tag, msg: logs.append(msg)):
            self.assertEqual(nodeui.run_ui(port=ui_port), 0)
        self.assertIn("already running", " ".join(logs))


if __name__ == "__main__":
    unittest.main()
