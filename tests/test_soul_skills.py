import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["ROHOST_HOME"] = tempfile.mkdtemp()

from rohost import cli, copilot  # noqa: E402
from rohost.layout import LEGACY_TEMPLATES, TEMPLATES, init_layout  # noqa: E402
from rohost.skills import builtin_skills, persona_files  # noqa: E402
from rohost.webui import PAGE, settings_payload  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


class SoulSkillsTest(unittest.TestCase):
    def test_rich_persona_defaults_seeded(self):
        base = Path(tempfile.mkdtemp())
        init_layout(base)
        soul = (base / "SOUL.md").read_text()
        for marker in ("genuinely helpful", "Have opinions",
                       "resourceful before asking", "Lead with the result",
                       "Act, don't just advise", "guest in someone's life"):
            self.assertIn(marker, soul)
        identity = (base / "IDENTITY.md").read_text()
        self.assertIn("Rohost", identity)
        self.assertIn("mascot", identity)
        self.assertIn("Vibe", identity)
        agents = (base / "AGENTS.md").read_text()
        self.assertIn("Verify before claiming", agents)
        self.assertIn("never", agents.lower())

    def test_user_edits_never_overwritten_legacy_upgraded(self):
        base = Path(tempfile.mkdtemp())
        (base / "SOUL.md").write_text("# My soul\nBe terse.\n")
        (base / "IDENTITY.md").write_text(LEGACY_TEMPLATES["IDENTITY.md"])
        init_layout(base)
        # user edit untouched; untouched legacy default upgraded
        self.assertEqual((base / "SOUL.md").read_text(),
                         "# My soul\nBe terse.\n")
        self.assertEqual((base / "IDENTITY.md").read_text(),
                         TEMPLATES["IDENTITY.md"])
        init_layout(base)  # idempotent
        self.assertEqual((base / "SOUL.md").read_text(),
                         "# My soul\nBe terse.\n")

    def test_persona_injected_into_work_prompt_capped(self):
        base = Path(tempfile.mkdtemp())
        init_layout(base)
        (base / "SOUL.md").write_text("# SOUL.md\nAlways answer in "
                                      "haiku. " + "x" * 9000)
        with mock.patch.dict(os.environ, {"ROHOST_HOME": str(base)}):
            prompt = copilot.build_prompt("plan my project in detail",
                                          [], [])
            simple = copilot.build_prompt("what do you think?", [], [])
        self.assertIn("Always answer in haiku", prompt)
        self.assertIn("mascot", prompt)          # IDENTITY.md injected
        self.assertIn("Verify before claiming", prompt)  # AGENTS.md
        self.assertLess(len(prompt), 9000)       # caps hold
        self.assertNotIn("haiku", simple)        # simple chat stays lean
        self.assertIn("[[options:", prompt)      # choice convention

    def test_skills_registry_matches_repo_playbooks(self):
        skills = builtin_skills()
        self.assertEqual(len(skills), 8)
        on_disk = sorted(p.parent.name for p in
                         (REPO / ".github/skills").glob("*/SKILL.md"))
        self.assertEqual(sorted(s["name"] for s in skills), on_disk)
        for s in skills:
            self.assertTrue(s["description"])
            front = (REPO / ".github/skills" / s["name"] /
                     "SKILL.md").read_text()
            self.assertIn(f"name: {s['name']}", front)

    def test_cli_skills_and_settings_payload(self):
        base = Path(tempfile.mkdtemp())
        with mock.patch.dict(os.environ, {"ROHOST_HOME": str(base)}):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli.main(["skills"]), 0)
            text = out.getvalue()
            payload = settings_payload()
        for name in ("memory", "browser", "email-management",
                     "research"):
            self.assertIn(name, text)
        self.assertIn("SOUL.md", text)
        self.assertEqual(len(payload["skills"]), 8)
        files = {p["file"] for p in payload["persona"]}
        self.assertTrue({"SOUL.md", "IDENTITY.md", "AGENTS.md"} <= files)
        for p in payload["persona"]:
            self.assertTrue(Path(p["path"]).exists(), p["path"])

    def test_settings_soul_skills_card(self):
        for marker in ("Soul &amp; skills", 'id="persona-list"',
                       'id="skills-list"', "rohost skills",
                       "skill-row", "s.persona", "s.skills"):
            self.assertIn(marker, PAGE)

    def test_option_chips_and_polish(self):
        for marker in ("parseOptions", "appendOptions", "option-btn",
                       "option-row", "[[options:", "border:1.5px dotted",
                       "chosen", "submitting",
                       # polish: selects, tooltips, focus, scrollbars
                       ".field select", "appearance:none", "data-tip",
                       "[data-tip]::after", "focus-visible",
                       "::-webkit-scrollbar-thumb:hover",
                       "border-bottom-right-radius:10px",
                       "border-radius:34px"):
            self.assertIn(marker, PAGE)
        # options wired into plain/restored and streamed replies
        self.assertIn("appendOptions(row.querySelector('.msg-col')", PAGE)
        self.assertIn("appendOptions(row.querySelector('.stream-wrap')",
                      PAGE)
        self.assertNotIn("GitHub " + "Copilot", PAGE)
        self.assertNotIn("M" + "use", PAGE)


if __name__ == "__main__":
    unittest.main()
