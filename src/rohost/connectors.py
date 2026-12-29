"""Connectors = MCP servers Copilot already knows how to use.

Copilot CLI loads MCP servers from ~/.copilot/mcp-config.json. Rohost
runs Copilot headless, so every server configured there (GitHub's own,
Microsoft's, Atlassian's, your company's internal ones) is automatically
available to Rohost — we only need to allow-list their tools, which
`mcp_allow_tools()` does. `rohost connect <preset>` adds common servers.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .log import log

CONFIG = Path.home() / ".copilot" / "mcp-config.json"

PRESETS = {
    "github": {"type": "http", "url": "https://api.githubcopilot.com/mcp/"},
    "filesystem": {"command": "npx", "args": ["-y",
                   "@modelcontextprotocol/server-filesystem", str(Path.home())]},
    "fetch": {"command": "uvx", "args": ["mcp-server-fetch"]},
    "memory": {"command": "npx", "args": ["-y",
               "@modelcontextprotocol/server-memory"]},
}


def load_config() -> dict:
    if CONFIG.exists():
        try:
            data = json.loads(CONFIG.read_text(encoding="utf-8", errors="replace"))
        except json.JSONDecodeError:
            return {}
        return data if isinstance(data, dict) else {}
    return {}


def servers() -> dict:
    found = load_config().get("mcpServers", {})
    return found if isinstance(found, dict) else {}


# Rohost's own MCP tools, pre-approved by exact name. Copilot's
# --allow-tool syntax for MCP is `server(tool)` (or bare `server` for
# all of a server's tools) — there is no `mcp(...)` kind, and an
# unlisted tool in headless mode is denied because there is no
# interactive prompt to approve it. That denial is what made Rohost
# claim it "can't receive browser approval" for a plain page open.
# browser_open is read-only and must never need approval.
# browser_act is allowed at this layer only so the call reaches
# Rohost, where it always raises an approval card and waits for the
# user's decision before clicking/typing anything.
ROHOST_TOOLS = ("memory_remember", "memory_search", "goal_add",
                "goal_list", "schedule_add", "schedule_list",
                "browser_open", "browser_act")


def rohost_allow_tools() -> list[str]:
    """Exact pre-approvals for Rohost's own MCP tools."""
    return [f"rohost({tool})" for tool in ROHOST_TOOLS]


# Copilot's --allow-tool rule format only accepts bare server names
# made of word characters, dots and dashes. A configured server whose
# name contains spaces or other punctuation (e.g. a corporate
# "Black Duck Security Scanner" entry in mcp-config.json) makes the
# whole flag invalid — Copilot exits with "Invalid --allow-tool
# value. Error: Invalid rule format: ..." before answering anything.
# Such servers are skipped in the allow/disable lists (their tools
# just won't be pre-approved) instead of breaking every reply.
_VALID_SERVER_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$")
_warned_names: set[str] = set()


def valid_server_name(name) -> bool:
    return isinstance(name, str) and bool(_VALID_SERVER_NAME.match(name))


def _warn_skipped(name: str) -> None:
    if name in _warned_names:
        return
    _warned_names.add(name)
    log("copilot", f'warning: MCP server "{name}" skipped in Copilot '
                   "tool flags — its name is not a valid rule name "
                   "(spaces/special characters). Rename it in "
                   "~/.copilot/mcp-config.json to pre-approve its tools.")


def valid_server_names() -> list[str]:
    """Configured MCP server names safe to pass in Copilot flags."""
    names = []
    for name in servers():
        if valid_server_name(name):
            names.append(name)
        else:
            _warn_skipped(str(name))
    return names


def mcp_allow_tools() -> list[str]:
    """Allow entries for Rohost's tools + configured MCP servers.

    Configured servers are allowed by bare server name (all their
    tools), as before; Rohost itself is always included by exact
    tool name even if it is not in the user's mcp-config.json,
    because build_command registers it per-session. Servers whose
    names Copilot's rule format rejects are skipped with a warning.
    """
    allow = rohost_allow_tools()
    allow += [name for name in valid_server_names() if name != "rohost"]
    return allow


def connect(preset: str) -> bool:
    if preset not in PRESETS:
        return False
    if CONFIG.exists():
        # Never wipe a config we cannot parse (comments etc. are
        # legal in Copilot's file): refuse instead of overwriting.
        try:
            existing = json.loads(
                CONFIG.read_text(encoding="utf-8", errors="replace"))
            if not isinstance(existing, dict):
                raise ValueError("not an object")
        except Exception:
            log("connectors", "mcp-config.json exists but could not be "
                              "parsed — not overwriting it. Add the "
                              f'"{preset}" server manually.')
            return False
    config = load_config()
    if not isinstance(config.get("mcpServers"), dict):
        config["mcpServers"] = {}
    config.setdefault("mcpServers", {})[preset] = PRESETS[preset]
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return True
