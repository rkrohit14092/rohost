"""Terminal action log: what Rohost is doing, in the command prompt.

Every action (HTTP request, chat ask, Copilot run, approval, upload,
settings change, scheduled job, notification) prints one timestamped line
to stdout, flushed immediately, so the terminal running `rohost ui` or
`rohost daemon` shows live activity.

    [11:32:29] server  Rohost UI: http://127.0.0.1:8765 (local only)
    [11:32:31] http    GET / -> 200
    [11:32:35] chat    ask received: "hello" (5 chars)
    [11:32:35] copilot run started
    [11:32:41] copilot run finished in 6.2s (exit 0, 142 chars)

Never log secrets: no tokens, passwords, device codes, or full prompts —
only short snippets of what the user typed and sizes/durations.

Set ROHOST_LOG=off to silence, ROHOST_LOG=stderr to log to stderr
(the MCP server does this itself, since its stdout is the protocol).
"""
from __future__ import annotations

import datetime
import os
import sys

_stream = None  # None = stdout unless env says otherwise


def set_stream(stream) -> None:
    """Redirect log output (e.g. sys.stderr inside the MCP server)."""
    global _stream
    _stream = stream


def _out():
    if _stream is not None:
        return _stream
    return sys.stderr if os.environ.get("ROHOST_LOG") == "stderr" else sys.stdout


def log(event: str, message: str = "") -> None:
    if os.environ.get("ROHOST_LOG") == "off":
        return
    stamp = datetime.datetime.now().strftime("%H:%M:%S")
    line = f"[{stamp}] {event:<8} {message}".rstrip()
    try:
        print(line, file=_out(), flush=True)
    except Exception:  # noqa: BLE001 — logging must never break the action
        pass
    # Mirror to a file when asked: the MCP server's stderr is captured
    # by Copilot, so without this the user never sees browser tool
    # logs in their terminal. `rohost ui` tails this file instead.
    log_file = os.environ.get("ROHOST_LOG_FILE")
    if log_file:
        try:
            with open(log_file, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except Exception:  # noqa: BLE001
            pass


def snippet(text: str, limit: int = 80) -> str:
    """One-line, truncated preview of user-typed text for the log."""
    flat = " ".join((text or "").split())
    return flat if len(flat) <= limit else flat[:limit - 1] + "…"
