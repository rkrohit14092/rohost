"""File-based home layout: files are the source of truth.

Rohost keeps a home directory the user can read, edit, back up,
and move between machines:

    ~/.rohost/
      IDENTITY.md  USER.md  SOUL.md  AGENTS.md   who the agent/user are
      MEMORY.md                                  curated long-term memory
      memory/YYYY-MM-DD.md                       daily notes
      memory/people/INDEX.md + <person>.md       relationships
      memory/groups/INDEX.md + <group>.md
      workspace/goals/<slug>/GOAL.md             one workspace per goal
      workspace/user/                            files the user hands over
      chats/<id>.md                              chat transcripts
      rohost.db                                     SQLite index/cache (rebuildable)

On a VM, mount a persistent volume at ~/.rohost (see docker-compose.yml)
and the agent survives restarts/replacement. `rohost backup` git-commits the
home so memory history is versioned like code.
"""
from __future__ import annotations

import re
import subprocess
from datetime import date
from pathlib import Path

from .store import home

TEMPLATES = {
    "IDENTITY.md": "# IDENTITY.md\n\n- **Name:** Rohost\n- **Vibe:** warm, direct, resourceful\n",
    "USER.md": "# USER.md\n\n- **Name:**\n- **What to call them:**\n- **Timezone:**\n\n## Context\n",
    "SOUL.md": "# SOUL.md\n\nBe genuinely helpful, not performatively helpful. "
               "Have opinions. Be resourceful before asking. You are a guest "
               "in someone's life — treat that access with care.\n",
    "AGENTS.md": "# AGENTS.md\n\nOperating conventions and lessons learned "
                 "while working for the user.\n",
    "MEMORY.md": "# MEMORY.md\n\n<!-- Curated long-term memory. "
                 "Daily detail lives in memory/YYYY-MM-DD.md -->\n\n## Facts\n\n"
                 "## Preferences\n\n## Commitments\n",
    "memory/people/INDEX.md": "# People Index\n",
    "memory/groups/INDEX.md": "# Groups Index\n",
    ".gitignore": "rohost.db\n*.db-journal\n",
}

DIRS = ["memory/people", "memory/groups", "workspace/goals",
        "workspace/user", "workspace/your_files", "chats"]


def init_layout(base: Path | None = None) -> Path:
    base = base or home()
    for d in DIRS:
        (base / d).mkdir(parents=True, exist_ok=True)
    for rel, content in TEMPLATES.items():
        p = base / rel
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
    return base


def daily_note(text: str, base: Path | None = None) -> Path:
    base = init_layout(base)
    p = base / "memory" / f"{date.today().isoformat()}.md"
    if not p.exists():
        p.write_text(f"# {date.today().isoformat()}\n\n", encoding="utf-8")
    with p.open("a", encoding="utf-8") as f:
        f.write(f"- {text}\n")
    return p


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "goal"


def goal_workspace(title: str, detail: str = "",
                   base: Path | None = None) -> Path:
    base = init_layout(base)
    slug = slugify(title)
    gdir = base / "workspace" / "goals" / slug
    (gdir / "files").mkdir(parents=True, exist_ok=True)
    (gdir / "hidden_files").mkdir(parents=True, exist_ok=True)
    goal_md = gdir / "GOAL.md"
    if not goal_md.exists():
        goal_md.write_text(f"# {title}\n\n{detail}\n\n## Progress\n", encoding="utf-8")
    return gdir


def person_add(name: str, note: str = "", base: Path | None = None) -> Path:
    base = init_layout(base)
    slug = slugify(name)
    p = base / "memory" / "people" / f"{slug}.md"
    if not p.exists():
        p.write_text(f"# {name}\n\n{note}\n", encoding="utf-8")
        index = base / "memory" / "people" / "INDEX.md"
        with index.open("a", encoding="utf-8") as f:
            f.write(f"- **{name}** — `memory/people/{slug}.md` — {note}\n")
    return p


def backup(message: str = "rohost backup", base: Path | None = None) -> str:
    """Git-commit the home directory. First call inits the repo."""
    base = init_layout(base)
    def git(*args):
        return subprocess.run(["git", "-C", str(base), *args],
                              capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
    if not (base / ".git").exists():
        git("init", "-q", "-b", "main")
    git("add", "-A")
    proc = git("-c", "user.name=Rohost",
               "-c", "user.email=rohost@localhost",
               "commit", "-qm", message)
    if proc.returncode != 0 and "nothing to commit" in (
            proc.stdout + proc.stderr):
        return "nothing new to back up"
    head = git("log", "--oneline", "-1").stdout.strip()
    return f"backed up: {head}"
