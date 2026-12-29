import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import copilot, folders, webui  # noqa: E402
from rohost.store import Store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class DetectPathsTest(unittest.TestCase):
    def test_windows_folder_and_file(self):
        self.assertEqual(
            folders.detect_paths(r"do gradle upgrade in D:\test"),
            [r"D:\test"])
        self.assertEqual(
            folders.detect_paths(r"check D:\test\build.gradle please"),
            [r"D:\test"])
        self.assertEqual(folders.detect_paths("in D:/test run tests"),
                         ["D:/test"])

    def test_url_is_not_a_path(self):
        self.assertEqual(folders.detect_paths(
            "research https://docs.gradle.org/9.9.4/x.html"), [])

    def test_posix_and_unc(self):
        self.assertEqual(
            folders.detect_paths("fix /home/rohit/proj/app.py"),
            ["/home/rohit/proj"])
        self.assertEqual(
            folders.detect_paths(r"see \\server\share\dir"),
            [r"\\server\share\dir"])


class AddDirTest(unittest.TestCase):
    def test_work_command_adds_home_and_approved(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {"ROHOST_HOME": td}):
                folders.approve_folder(r"D:\test")
                cmd = copilot.build_command("upgrade gradle", stream=True)
                self.assertIn(f"--add-dir={td}", cmd)
                self.assertIn(r"--add-dir=D:\test", cmd)
                # write tool stays pre-approved for those folders
                self.assertTrue(any(
                    a.startswith("--allow-tool=") and "write" in a
                    for a in cmd))
                folders.revoke_folder(r"D:\test")
                self.assertEqual(folders.approved_folders(), [])

    def test_simple_and_minimal_skip_add_dir(self):
        for kwargs in ({"simple": True}, {"minimal": True}):
            cmd = copilot.build_command("hi", stream=True, **kwargs)
            self.assertFalse(any(a.startswith("--add-dir") for a in cmd))

    def test_explicit_add_dirs(self):
        cmd = copilot.build_command("work", add_dirs=[r"D:\test"])
        self.assertIn(r"--add-dir=D:\test", cmd)

    def test_prompt_lists_approved_folders(self):
        prompt = copilot.build_prompt(r"upgrade gradle in D:\test", [], [])
        self.assertIn("Folders you may access", prompt)
        self.assertIn("never ask to rerun interactively", prompt)


class FolderApprovalTest(unittest.TestCase):
    def _run_flow(self, approve: bool):
        td = tempfile.mkdtemp()
        store = Store(Path(td) / "rohost.db")
        with mock.patch.dict(os.environ, {"ROHOST_HOME": td}):
            def decide():
                for _ in range(100):
                    pending = store.approval_list()
                    if pending:
                        store.approval_decide(pending[0]["id"], approve)
                        return
                    time.sleep(0.05)
            thread = threading.Thread(target=decide)
            thread.start()
            events = []
            gen = webui._folder_approval_events(
                store, r"do gradle upgrade in D:\test")
            try:
                while True:
                    events.append(next(gen))
            except StopIteration as stop:
                add_dirs, denied = stop.value
            thread.join(timeout=5)
            return events, add_dirs, denied, folders.approved_folders()

    def test_approved_path_remembered_and_added(self):
        events, add_dirs, denied, approved = self._run_flow(True)
        self.assertIn(r"D:\test", add_dirs)
        self.assertEqual(denied, [])
        self.assertEqual(approved, [r"D:\test"])
        self.assertTrue(any("Waiting for your approval" in e["text"]
                            for e in events))

    def test_denied_path_not_added(self):
        _events, add_dirs, denied, approved = self._run_flow(False)
        self.assertNotIn(r"D:\test", add_dirs)
        self.assertEqual(denied, [r"D:\test"])
        self.assertEqual(approved, [])

    def test_settings_payload_lists_folders(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {"ROHOST_HOME": td}):
                folders.approve_folder(r"D:\test")
                payload = webui.settings_payload()
                self.assertEqual(payload["approved_folders"], [r"D:\test"])


class ChipLabelTest(unittest.TestCase):
    CASES = {
        'model.call_start: {"data": {"turnId": "5"}}': None,
        'model.call_final_result: {"data": {"model": "x"}}': None,
        "assistant.idle: {}": None,
        "Done (exit 0)": None,
        "Finished": None,
        "Session started (fake-1)": None,
        "✓ view done": None,
        "  some tool output line": None,
        "Thinking…": "Thinking",
        "Starting Copilot…": "Thinking",
        "▶ browser_open {\"url\": \"https://example.com\"}":
            "Opening browser",
        "▶ view {\"path\": \"README.md\"}": "Reading files",
        "▶ edit {\"path\": \"app.py\"}": "Working on files",
        "Running tests": "Running tests",
        "Waiting for your approval to access D:\\test":
            "Waiting for your approval",
    }

    def test_node_ui_chip_labels_hide_raw_events(self):
        app = (ROOT / "ui" / "public" / "app.js").read_text(
            encoding="utf-8")
        snippet = app[app.index("const CHIP_RULES"):
                      app.index("let sending = false;")]
        script = snippet + (
            "\nconst cases = " + json.dumps(list(self.CASES)) + ";\n"
            "console.log(JSON.stringify(cases.map(chipLabel)));\n")
        out = subprocess.run(["node", "-e", script], capture_output=True,
                             text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout),
                         list(self.CASES.values()))

    def test_fallback_ui_chip_labels_hide_raw_events(self):
        page = webui.render_page()
        snippet = page[page.index("function chipFor(text){"):
                       page.index("function makeChip(icon,label,done){")]
        script = snippet + (
            "\nconst cases = " + json.dumps(list(self.CASES)) + ";\n"
            "console.log(JSON.stringify(cases.map((c) => {\n"
            "  const r = chipFor(c); return r ? r.label : null; })));\n")
        out = subprocess.run(["node", "-e", script], capture_output=True,
                             text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout),
                         list(self.CASES.values()))

    def test_parser_humanises_internal_events(self):
        parser = copilot._EventParser()
        for kind in ("model.call_start", "model.call_final_result",
                     "assistant.idle"):
            events = parser.json_line(json.dumps(
                {"type": kind, "data": {"turnId": "5"}}))
            for event in events:
                self.assertNotIn("{", event["text"])
                self.assertNotIn(kind, event["text"])
        events = parser.json_line(json.dumps(
            {"type": "result", "data": {"exitCode": 0}}))
        self.assertEqual([e["text"] for e in events], ["Finished"])


if __name__ == "__main__":
    unittest.main()
