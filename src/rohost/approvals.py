"""Executing approved approval cards that Rohost itself can grant:
folder access (remembered, passed via --add-dir next run) and tool
rules (remembered, added to --allow-tool next run). Cards with a
live waiter (`_waiting`) are executed by that waiter instead; plain
browser-action cards keep their existing path in the UI/CLI."""
from __future__ import annotations


def execute_approved(store, decided: dict) -> str | None:
    """Run a just-approved folder/tool card. Returns the user-facing
    reply, or None if this card kind is not handled here."""
    payload = decided.get("payload") or {}
    kind = payload.get("kind")
    if kind not in ("folder_access", "tool_access"):
        return None
    if not store.approval_claim(decided["id"]):
        return "Already being executed."
    try:
        if kind == "folder_access":
            from .folders import approve_folder
            approve_folder(payload.get("path", ""))
            reply = (f"Folder approved: {payload.get('path', '')}. "
                     "Ask again and Rohost will work there.")
        else:
            from .copilot import remember_tool_rule
            remember_tool_rule(payload.get("rule", ""))
            reply = (f"Approved for future runs: "
                     f"{payload.get('rule', '')}. Ask again and "
                     "Rohost will use it without asking.")
    except Exception as e:  # noqa: BLE001 — report, don't crash UI
        store.approval_finish(decided["id"], ok=False)
        return f"Approval could not be saved: {e}"
    store.approval_finish(decided["id"], ok=True)
    return reply
