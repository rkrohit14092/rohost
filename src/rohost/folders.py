"""Approved folders: where Copilot may read/write outside its cwd.

Copilot CLI denies filesystem access outside the working directory
unless the folder is passed with --add-dir, and headless runs cannot
answer its permission prompt — so Rohost passes --add-dir itself for
the Rohost home/working folder plus every folder the user approved
(approval card in the UI). Approved folders are remembered in
<home>/approved-folders.json and can be revoked in Settings.
"""
from __future__ import annotations

import json
import os
import re

from .log import log

# Windows drive paths (D:\test, D:/projects/app), UNC shares
# (\\server\share\dir), POSIX absolute paths and ~/... in requests.
_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:[A-Za-z]:(?:\\|/(?![/]))"
    r"|\\\\[^\s\\/]+[\\/][^\s\\/]+|~/"
    r"|/(?:home|Users|var|tmp|opt|mnt|media|srv|data|workspace)/)"
    r"[^\s\"'<>|]*")


def _index_path():
    from .store import home
    return home() / "approved-folders.json"


def approved_folders() -> list[str]:
    try:
        data = json.loads(_index_path().read_text(encoding="utf-8"))
        return [str(p) for p in data if isinstance(p, str) and p.strip()]
    except (OSError, ValueError):
        return []


def _save(folders: list[str]) -> None:
    path = _index_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(folders, indent=2) + "\n",
                    encoding="utf-8")


def _norm(path: str) -> str:
    raw = (path or "").strip().strip("\"'`")
    if raw.startswith("~/"):
        raw = os.path.expanduser(raw)
    if re.match(r"^[A-Za-z]:", raw) or raw.startswith("\\\\"):
        p = raw.replace("/", "\\")
        return p.rstrip("\\").lower() if len(p) > 3 else p.lower()
    return raw.rstrip("/") if raw != "/" else raw


def approve_folder(path: str) -> list[str]:
    folders = approved_folders()
    if _norm(path) not in {_norm(f) for f in folders}:
        folders.append(path)
        _save(folders)
        log("folders", f"approved folder remembered: {path}")
    return folders


def revoke_folder(path: str) -> list[str]:
    folders = [f for f in approved_folders()
               if _norm(f) != _norm(path)]
    _save(folders)
    log("folders", f"approved folder revoked: {path}")
    return folders


def _is_under(path: str, parent: str) -> bool:
    p, par = _norm(path), _norm(parent)
    return p == par or p.startswith(par + "\\") or p.startswith(par + "/")


def is_approved(path: str, folders: list[str] | None = None) -> bool:
    return any(_is_under(path, f)
               for f in (approved_folders() if folders is None
                         else folders))


def default_add_dirs() -> list[str]:
    """Folders every work run may access without asking: the Rohost
    home (the configured working folder), the folder Rohost was
    launched from, and every user-approved folder."""
    from .store import home
    dirs: list[str] = []
    for candidate in [str(home()), os.getcwd(), *approved_folders()]:
        if candidate and _norm(candidate) not in {_norm(d) for d in dirs}:
            dirs.append(candidate)
    return dirs


def detect_paths(text: str) -> list[str]:
    """Folder paths mentioned in a request, e.g. D:\\test.

    A trailing file name (build.gradle, app.py) is trimmed to its
    folder; sentence punctuation is stripped. Duplicates and paths
    already covered by a parent path collapse to one entry.
    """
    found: list[str] = []
    # Quoted paths may contain spaces: "D:\\My Projects\\app"
    for q in re.findall(r'["\']([A-Za-z]:\\[^"\']+|/[^"\']+)["\']',
                        text or ""):
        if q not in found:
            found.append(q.rstrip("\\/"))
    for match in _PATH_RE.finditer(text or ""):
        raw = match.group(0).rstrip(".,;:!?)]}\"'`")
        if not raw:
            continue
        sep = "\\" if "\\" in raw else "/"
        parts = raw.rstrip("\\/").split(sep)
        # Trim a trailing file name: last segment with an extension
        # and something before it (D:\test\file.txt -> D:\test).
        if len(parts) > 2 and "." in parts[-1] \
                and not parts[-1].startswith("."):
            parts = parts[:-1]
        folder = sep.join(parts) or raw
        if folder.endswith(":"):  # bare drive "D:" -> root
            folder += sep
        if not any(_is_under(folder, f) for f in found):
            found = [f for f in found if not _is_under(f, folder)]
            found.append(folder)
    return found


def unapproved_paths(text: str) -> list[str]:
    """Mentioned folders that still need an approval card."""
    covered = default_add_dirs()
    return [p for p in detect_paths(text)
            if not any(_is_under(p, d) for d in covered)]
