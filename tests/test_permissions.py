import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import approvals, copilot, folders, webui  # noqa: E402
from rohost.store import Store  # noqa: E402

DENIED = ("Permission denied and could not request permission "
          "from user. Run in interactive mode to approve.")


class AllowListTest(unittest.TestCase):
    def test_file_tool_variants_preapproved(self):
        for tool in ("read", "write", "edit", "create", "view",
                     "grep", "glob"):
            self.assertIn(tool, copilot.DEFAULT_ALLOW)

    def test_safe_shell_set_preapproved(self):
        for cmd in ("git", "ls", "cat", "mkdir", "cp", "mv",
                    "gradle", "./gradlew", "mvn", "npm", "node",
                    "python", "python3", "pytest", "dotnet",
                    "Get-ChildItem", "Get-Content"):
            self.assertIn(f"shell({cmd}:*)", copilot.DEFAULT_ALLOW)

    def test_deny_list_covers_args(self):
        for rule in ("shell(rm)", "shell(rm:*)", "shell(git push)",
                     "shell(git push:*)", "shell(sudo)",
                     "shell(sudo:*)"):
            self.assertIn(rule, copilot.DEFAULT_DENY)
        # no blanket shell / allow-all sneaks in
        self.assertNotIn("shell", copilot.DEFAULT_ALLOW)
        joined = " ".join(copilot.build_command("upgrade gradle"))
        self.assertNotIn("--allow-all", joined)
        self.assertIn("shell(gradle:*)", joined)
        self.assertIn("shell(rm:*)", joined)

    def test_prompt_says_preapproved_proceed(self):
        prompt = copilot.build_prompt("upgrade gradle in D:\\test",
                                      [], [])
        self.assertIn("pre-approved: proceed", prompt)
        self.assertIn("never ask to rerun interactively", prompt)
        self.assertIn("Name exactly what ONCE", prompt)

    def test_approved_tool_rule_remembered_and_used(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.dict(os.environ, {"ROHOST_HOME": td}):
            copilot.remember_tool_rule("shell(docker:*)")
            copilot.remember_tool_rule("shell(rm:*)")  # refused
            self.assertEqual(copilot.approved_tool_rules(),
                             ["shell(docker:*)"])
            joined = " ".join(copilot.build_command("check docker"))
            self.assertIn("shell(docker:*)", joined)


class PermissionCollapseTest(unittest.TestCase):
    def _feed(self, parser, kind, **data):
        return parser.json_line(json.dumps(
            {"type": kind, "data": data})) or []

    def test_repeats_collapse_to_one_clean_line(self):
        parser = copilot._EventParser()
        events = []
        for _ in range(3):
            events += self._feed(
                parser, "permission.requested", message=DENIED,
                path=r"D:\test")
        for _ in range(2):
            events += self._feed(
                parser, "tool.execution_complete", toolName="edit",
                success=False,
                error={"message": DENIED + r" (D:\test)"})
        events += self._feed(parser, "session.warning",
                             message=DENIED)
        events += self._feed(parser, "some.unknown",
                             message=DENIED, path=r"D:\test")
        activity = [e["text"] for e in events
                    if e["type"] == "activity"]
        self.assertEqual(
            activity, [r"Waiting for permission: access to D:\test"])
        perms = [e for e in events if e["type"] == "permission"]
        self.assertEqual(len(perms), 1)
        self.assertEqual(perms[0]["path"], r"D:\test")
        joined = "\n".join(activity)
        self.assertNotIn("interactive", joined)
        self.assertNotIn("{", joined)

    def test_shell_denial_names_command_and_rule(self):
        parser = copilot._EventParser()
        events = self._feed(
            parser, "tool.execution_complete", toolName="bash",
            success=False,
            error={"message": DENIED,
                   })
        # tool name only -> one line, rule is the tool
        self.assertEqual(
            [e["text"] for e in events if e["type"] == "activity"],
            ["Waiting for permission: using the bash tool"])
        parser2 = copilot._EventParser()
        events = self._feed(
            parser2, "permission.requested", message=DENIED,
            command="docker ps -a")
        perms = [e for e in events if e["type"] == "permission"]
        self.assertEqual(perms[0]["rule"], "shell(docker:*)")
        self.assertIn("docker ps", perms[0]["what"])

    def test_plain_permission_lines_never_type_as_answer(self):
        parser = copilot._EventParser()
        events = parser.plain(DENIED + "\n" + DENIED + "\nreal\n")
        events += parser.flush_plain()
        chunks = "".join(e["text"] for e in events
                         if e["type"] == "chunk")
        self.assertNotIn("Permission denied", chunks)
        self.assertIn("real", chunks)
        activity = [e["text"] for e in events
                    if e["type"] == "activity"]
        self.assertEqual(
            len([a for a in activity
                 if a.startswith("Waiting for permission:")]), 1)


class PermissionCardTest(unittest.TestCase):
    def test_mid_run_denial_creates_card_once_and_approve_works(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.dict(os.environ, {"ROHOST_HOME": td}):
            store = Store(Path(td) / "t.db")

            def fake_stream(*a, **kw):
                yield {"type": "activity",
                       "text": r"Waiting for permission: access "
                               r"to D:\secret"}
                yield {"type": "permission",
                       "what": r"access to D:\secret",
                       "path": r"D:\secret", "rule": ""}
                yield {"type": "permission",
                       "what": r"access to D:\secret",
                       "path": r"D:\secret", "rule": ""}
                yield {"type": "done", "code": 0, "text": "done",
                       "session_id": ""}

            with mock.patch.object(copilot, "copilot_available",
                                   return_value=True), \
                    mock.patch.object(copilot, "run_stream",
                                      fake_stream):
                events = list(webui._reply_events(
                    store, "upgrade gradle please"))
            activity = [e["text"] for e in events
                        if e["type"] == "activity"]
            self.assertIn(r"Approval card shown for: D:\secret",
                          activity)
            pending = store.approval_list()
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["payload"]["kind"],
                             "folder_access")
            decided = store.approval_decide(pending[0]["id"], True)
            reply = approvals.execute_approved(store, decided)
            self.assertIn("Folder approved", reply)
            self.assertIn(r"D:\secret", folders.approved_folders())

    def test_tool_card_approve_remembers_rule(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.dict(os.environ, {"ROHOST_HOME": td}):
            store = Store(Path(td) / "t.db")
            line = webui._permission_card(store, {
                "what": "running `docker ps`", "path": "",
                "rule": "shell(docker:*)"})
            self.assertIn("Approval card shown", line)
            # second time: already pending, no duplicate card
            self.assertIsNone(webui._permission_card(store, {
                "what": "running `docker ps`", "path": "",
                "rule": "shell(docker:*)"}))
            pending = store.approval_list()
            self.assertEqual(len(pending), 1)
            decided = store.approval_decide(pending[0]["id"], True)
            reply = approvals.execute_approved(store, decided)
            self.assertIn("future runs", reply)
            self.assertIn("shell(docker:*)",
                          copilot.approved_tool_rules())


if __name__ == "__main__":
    unittest.main()
