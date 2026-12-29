"""Built-in skills + persona files, made visible.

The skill playbooks live in ``.github/skills/<name>/SKILL.md`` in the
repo, where Copilot loads them on demand. This registry mirrors their
front-matter so the CLI and the Settings page can list them even when
Rohost is installed as a package (no repo checkout beside it). Keep the
one-line descriptions in sync with the SKILL.md front-matter.
"""
from __future__ import annotations

from pathlib import Path

BUILTIN_SKILLS = [
    {"name": "memory",
     "description": "Remember and recall durable facts about the user "
                    "across sessions."},
    {"name": "scheduling",
     "description": "Schedule recurring or one-time agent work that "
                    "runs while the user is away."},
    {"name": "browser",
     "description": "Use the user's real browser (persistent logins) "
                    "to read sites and, with approval, act on them."},
    {"name": "email-management",
     "description": "Triage, draft and send email via the user's "
                    "connected mailbox."},
    {"name": "meeting-follow-up",
     "description": "Turn meeting notes into decisions, owned action "
                    "items and a recap."},
    {"name": "documents",
     "description": "Create and revise documents, reports, decks and "
                    "spreadsheets tied to sources."},
    {"name": "calendar",
     "description": "Find times across people/timezones, book "
                    "meetings, send invites."},
    {"name": "research",
     "description": "Investigate a topic with sources, compare "
                    "options, report with evidence."},
]

# Persona files seeded in the Rohost home (see layout.TEMPLATES).
PERSONA_FILES = [
    {"file": "SOUL.md",
     "description": "Personality: how Rohost talks and works."},
    {"file": "IDENTITY.md",
     "description": "Name, character and vibe of this agent."},
    {"file": "AGENTS.md",
     "description": "Operating conventions and lessons learned."},
    {"file": "USER.md",
     "description": "Who the user is and what they care about."},
    {"file": "MEMORY.md",
     "description": "Curated long-term memory (daily notes live in "
                    "memory/)."},
]


def builtin_skills() -> list[dict]:
    return [dict(s) for s in BUILTIN_SKILLS]


def persona_files(base: Path | None = None) -> list[dict]:
    from .store import home
    root = base or home()
    return [{**p, "path": str(root / p["file"])} for p in PERSONA_FILES]
