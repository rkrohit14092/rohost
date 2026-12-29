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
            settings[key.strip()] = value.strip().strip('"').strip("'")
    return settings


def get(key: str, default: str = "") -> str:
    env = os.environ.get("ROHOST_" + key.upper())
    return env if env is not None else load().get(key, default)


def set_value(key: str, value: str) -> None:
    settings = load()
    settings[key] = value
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text("\n".join(
        f'{k} = "{v}"' for k, v in sorted(settings.items())) + "\n", encoding="utf-8")
