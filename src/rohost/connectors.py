"""Connectors = MCP servers Copilot already knows how to use.

Copilot CLI loads MCP servers from ~/.copilot/mcp-config.json. Rohost
runs Copilot headless, so every server configured there (GitHub's own,
Microsoft's, Atlassian's, your company's internal ones) is automatically
available to Rohost — we only need to allow-list their tools, which
`mcp_allow_tools()` does. `rohost connect <preset>` adds common servers.
"""
from __future__ import annotations

import json
from pathlib import Path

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
            return json.loads(CONFIG.read_text(encoding="utf-8", errors="replace"))
        except json.JSONDecodeError:
            return {}
    return {}


def servers() -> dict:
    return load_config().get("mcpServers", {})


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


def mcp_allow_tools() -> list[str]:
    """Allow entries for Rohost's tools + configured MCP servers.

    Configured servers are allowed by bare server name (all their
    tools), as before; Rohost itself is always included by exact
    tool name even if it is not in the user's mcp-config.json,
    because build_command registers it per-session.
    """
    allow = rohost_allow_tools()
    allow += [name for name in servers() if name != "rohost"]
    return allow


def connect(preset: str) -> bool:
    if preset not in PRESETS:
        return False
    config = load_config()
    config.setdefault("mcpServers", {})[preset] = PRESETS[preset]
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return True
