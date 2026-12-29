"""Build/version stamp — so a stale UI is easy to spot.

The stamp is ``v<version> · <git short hash> · <date>`` when Rohost is
running from a git checkout (the usual editable install), and
``v<version> · <date>`` otherwise. It is shown in the UI footer,
Settings → About, ``GET /api/version`` and the ``rohost ui`` startup
log, so "did my update actually load?" always has a visible answer.
"""
from __future__ import annotations

import re
import subprocess
from datetime import date
from functools import lru_cache
from pathlib import Path

from . import __version__

_LOG_RE = re.compile(r"^([0-9a-f]{7,40}) (\d{4}-\d{2}-\d{2})$")


def _repo_root() -> Path | None:
    for parent in Path(__file__).resolve().parents:
        if (parent / ".git").exists():
            return parent
    return None


def _git_log(root: Path) -> tuple[str | None, str | None]:
    """(short hash, commit date) of HEAD, or (None, None)."""
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "log", "-1", "--format=%h %cs"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return None, None
    if out.returncode != 0:
        return None, None
    match = _LOG_RE.match(out.stdout.strip())
    if not match:
        return None, None
    return match.group(1), match.group(2)


@lru_cache(maxsize=1)
def build_info() -> dict:
    commit = build_date = None
    root = _repo_root()
    if root is not None:
        commit, build_date = _git_log(root)
    if build_date is None:
        # Installed package (no checkout): the package file's mtime is
        # the closest thing to a build/install date available.
        try:
            build_date = date.fromtimestamp(
                Path(__file__).stat().st_mtime).isoformat()
        except OSError:
            build_date = date.today().isoformat()
    stamp = f"v{__version__}"
    if commit:
        stamp += f" · {commit}"
    stamp += f" · {build_date}"
    return {"app": "rohost", "name": "Rohost", "version": __version__,
            "commit": commit, "date": build_date, "stamp": stamp}


def version_stamp() -> str:
    return build_info()["stamp"]
