"""User settings — ~/.config/rohost/config.toml

Example:
    home = "D:/rohost-data"        # where memory/files/workspace live
    daily_run_cap = 50
    quiet_hours = "22-7"
    notify_webhook = "https://..."
    role = "developer"

`rohost config` shows current settings; `rohost config home <path>` sets.
Environment variables (ROHOST_HOME etc.) override the file.
"""
from __future__ import annotations

import os
from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "rohost" / "config.toml"


def load() -> dict:
    settings = {}
    if CONFIG_PATH.exists():
        for line in CONFIG_PATH.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            v = value.strip()
            if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
                v = v[1:-1].replace('\\"', '"').replace("\\\\", "\\")
            else:
                v = v.strip("'")
            settings[key.strip()] = v
    return settings


def get(key: str, default: str = "") -> str:
    env = os.environ.get("ROHOST_" + key.upper())
    return env if env is not None else load().get(key, default)


KNOWN_KEYS = {"home", "daily_run_cap", "quiet_hours", "notify_webhook",
              "role", "model", "effort"}


def _escape(value: str) -> str:
    return (str(value).replace("\\", "\\\\").replace('"', '\\"')
            .replace("\n", " ").replace("\r", " "))


def set_value(key: str, value: str) -> None:
    if key not in KNOWN_KEYS:
        raise ValueError(
            f"Unknown setting {key!r}. Known: {', '.join(sorted(KNOWN_KEYS))}")
    settings = load()
    settings[key] = str(value)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text("\n".join(
        f'{k} = "{_escape(v)}"' for k, v in sorted(settings.items())
        if k in KNOWN_KEYS) + "\n", encoding="utf-8")
