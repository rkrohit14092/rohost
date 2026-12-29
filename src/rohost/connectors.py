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


def mcp_allow_tools() -> list[str]:
    """Allow entries for every configured MCP server's tools."""
    return [f"mcp({name})" for name in servers()]


def connect(preset: str) -> bool:
    if preset not in PRESETS:
        return False
    config = load_config()
    config.setdefault("mcpServers", {})[preset] = PRESETS[preset]
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return True
