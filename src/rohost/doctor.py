"""`rohost doctor`: one command that says what is broken and the fix.

Checks the pieces that fail silently on a fresh/corporate machine:
Copilot CLI + link, Node (UI), Playwright + Chromium (browser),
MCP config server names (invalid ones break --allow-tool), and the
UI/backend ports. Every failure prints its exact fix command.
"""
from __future__ import annotations

import shutil
import socket
import subprocess


def _version(cmd: str) -> str:
    try:
        out = subprocess.run([cmd, "--version"], capture_output=True,
                             text=True, timeout=5)
        return (out.stdout or out.stderr).strip().splitlines()[0]
    except Exception:  # noqa: BLE001
        return ""


def _port_free(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def checks() -> list[dict]:
    """[{name, ok, detail, fix}] — pure data, easy to test/render."""
    rows = []

    def add(name, ok, detail, fix=""):
        rows.append({"name": name, "ok": bool(ok),
                     "detail": detail, "fix": fix})

    # Copilot CLI + link
    from . import copilot
    from .webui import copilot_status
    if copilot.copilot_available():
        status = copilot_status()
        add("Copilot CLI", True, _version("copilot") or "found")
        add("Copilot link", status["linked"],
            status["hint"],
            "" if status["linked"] else "copilot login")
    else:
        add("Copilot CLI", False, "not found on PATH",
            "npm install -g @github/copilot")
        add("Copilot link", False, "cannot link without the CLI",
            "npm install -g @github/copilot && copilot login")

    # Node for the UI
    node = shutil.which("node")
    add("Node.js (UI)", bool(node),
        _version("node") if node else "not found — UI falls back to "
        "the built-in Python UI",
        "" if node else "Install Node 18+ from https://nodejs.org")

    # Browser readiness (package AND Chromium download)
    from .browser import readiness
    r = readiness()
    add("Playwright", r["playwright"],
        "installed" if r["playwright"] else "package not installed",
        "" if r["playwright"] else 'pip install -e .')
    add("Chromium (browser)", r["chromium"], r["detail"],
        "" if r["chromium"] else "playwright install chromium")

    # OS keychain for saved sign-ins (keyring is a default dependency)
    from .vault import store_name, vault_available
    keychain = vault_available()
    add(f"Keychain ({store_name()})", keychain,
        "available — saved sign-ins enabled" if keychain
        else "not available — saved sign-ins disabled",
        "" if keychain else "pip install -e .")

    # MCP config server names
    from .connectors import servers, valid_server_name
    names = list(servers())
    bad = [n for n in names if not valid_server_name(n)]
    add("MCP config", not bad,
        ("servers: " + ", ".join(names)) if names
        else "no servers in ~/.copilot/mcp-config.json (Rohost "
             "registers its own per session)",
        ("Rename in ~/.copilot/mcp-config.json (spaces break "
         "--allow-tool): " + ", ".join(repr(n) for n in bad))
        if bad else "")

    # Ports
    for port, what in ((8765, "UI"), (8766, "backend")):
        free = _port_free(port)
        add(f"Port {port} ({what})", True,
            "free" if free else "in use (Rohost already running?)")

    from .store import home
    add("Home folder", True, f"{home()} (all storage local)")
    return rows


def run_doctor() -> int:
    rows = checks()
    failed = 0
    for row in rows:
        mark = "OK  " if row["ok"] else "FAIL"
        if not row["ok"]:
            failed += 1
        print(f"[{mark}] {row['name']}: {row['detail']}")
        if row["fix"]:
            print(f"       fix: {row['fix']}")
    if failed:
        print(f"\n{failed} problem(s) found — run the fix commands "
              "above, then restart Rohost.")
        return 1
    print("\nAll good — Rohost is ready.")
    return 0
