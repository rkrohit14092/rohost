"""MCP server (stdio, JSON-RPC 2.0, stdlib only).

This is how Copilot — in VS Code agent mode or Copilot CLI — reaches Rohost's
body: memory, goals, and schedules become tools the model can call.
Register it in .vscode/mcp.json or ~/.copilot/mcp-config.json.
"""
from __future__ import annotations

import json
import os
import sys
import time

from . import __version__
from .store import Store

TOOLS = [
    {"name": "memory_remember",
     "description": "Save a durable fact/preference/decision about the user.",
     "inputSchema": {"type": "object", "properties": {
         "text": {"type": "string"}, "tags": {"type": "string"}},
         "required": ["text"]}},
    {"name": "memory_search",
     "description": "Search saved memories about the user.",
     "inputSchema": {"type": "object", "properties": {
         "query": {"type": "string"}}, "required": []}},
    {"name": "goal_add",
     "description": "Track a durable goal the user is working toward.",
     "inputSchema": {"type": "object", "properties": {
         "title": {"type": "string"}, "detail": {"type": "string"}},
         "required": ["title"]}},
    {"name": "goal_list",
     "description": "List the user's active goals.",
     "inputSchema": {"type": "object", "properties": {}, "required": []}},
    {"name": "schedule_add",
     "description": "Schedule recurring/once agent work. Schedule formats: "
                    "'daily HH:MM', 'every 30m', 'every 6h', "
                    "'once YYYY-MM-DD HH:MM'.",
     "inputSchema": {"type": "object", "properties": {
         "name": {"type": "string"}, "prompt": {"type": "string"},
         "schedule": {"type": "string"}},
         "required": ["name", "prompt", "schedule"]}},
    {"name": "schedule_list",
     "description": "List scheduled agent jobs and their next run.",
     "inputSchema": {"type": "object", "properties": {}, "required": []}},
    {"name": "browser_open",
     "description": "Open a URL in the user's persistent browser profile and "
                    "return title, visible text, headings, comment blocks, "
                    "and links. Read-only and "
                    "pre-approved: never needs approval. MUST be called "
                    "for research/search/latest/open-a-site requests and "
                    "for follow-ups about a page/PR/comments just shown "
                    "(reopen that page and read the actual content; "
                    "never claim browser tools are unavailable) "
                    "(e.g. https://www.google.com/search?q=<query>) — "
                    "never answer those from memory. If the page is a "
                    "sign-in page, Rohost handles it securely itself: "
                    "saved credentials from the OS keychain after an "
                    "approval card, or a secure credential card in the "
                    "UI — this call waits and then continues. NEVER "
                    "ask for a password in chat and never tell the "
                    "user to sign in themselves.",
     "inputSchema": {"type": "object", "properties": {
         "url": {"type": "string"}}, "required": ["url"]}},
    {"name": "browser_act",
     "description": "Click or type on a page. Call it directly: Rohost "
                    "shows the user an approval card with this exact action "
                    "and WAITS for their decision inside this call, then "
                    "executes if approved. Never claim approval cannot be "
                    "received. Purchases/messages/deletes always go "
                    "through the same card.",
     "inputSchema": {"type": "object", "properties": {
         "url": {"type": "string"},
         "action": {"type": "string", "enum": ["click", "type", "press-enter"]},
         "selector": {"type": "string"}, "value": {"type": "string"},
         "confirm": {"type": "boolean"}},
         "required": ["url", "action", "confirm"]}},
]


def call_tool(store: Store, name: str, args: dict) -> str:
    from .log import log, snippet
    detail = snippet(str(args.get("url") or args.get("query")
                         or args.get("text") or ""), 100)
    log("mcp", f"tool call start: {name} {detail}".rstrip())
    try:
        result = _call_tool(store, name, args)
    except Exception as e:
        log("mcp", f"tool call FAILED: {name}: {e}")
        raise
    if '"error"' in result[:200]:
        log("mcp", f"tool call error result: {name}: "
                   f"{snippet(result, 160)}")
    else:
        log("mcp", f"tool call finished: {name} "
                   f"({len(result)} chars)")
    return result


def _call_tool(store: Store, name: str, args: dict) -> str:
    if name == "memory_remember":
        return json.dumps({"id": store.remember(args["text"], args.get("tags", ""))})
    if name == "memory_search":
        return json.dumps(store.recall(args.get("query", "")))
    if name == "goal_add":
        return json.dumps({"id": store.goal_add(args["title"], args.get("detail", ""))})
    if name == "goal_list":
        return json.dumps(store.goal_list())
    if name == "schedule_add":
        return json.dumps({"id": store.schedule_add(
            args["name"], args["prompt"], args["schedule"])})
    if name == "schedule_list":
        return json.dumps(store.schedule_list())
    if name == "browser_open":
        # Read-only: pre-approved, never an approval card. A sign-in
        # page triggers the secure sign-in flow (keychain + card),
        # which waits here and continues the same run.
        from .browser import browse
        from .signins import handle_signin
        return json.dumps(handle_signin(
            store, browse(args["url"], action="open")))
    if name == "browser_act":
        return json.dumps(_browser_act_approved(store, args))
    raise ValueError(f"unknown tool {name}")


def _approval_timeout() -> float:
    try:
        return max(1.0, float(os.environ.get(
            "ROHOST_APPROVAL_TIMEOUT", "600")))
    except ValueError:
        return 600.0


def _browser_act_approved(store: Store, args: dict) -> dict:
    """browser_act with approval that actually reaches the user.

    Creates an approval card (UI + notification) and waits/polls for
    the decision inside this MCP call, so approving in the UI lets
    the same Copilot run continue. `confirm` from the model is not
    authorization — only the user's card decision is.
    """
    from .browser import browse
    payload = {k: args.get(k, "") for k in
               ("url", "action", "selector", "value")}
    payload["_waiting"] = True  # a live waiter will execute on approval
    aid = store.approval_add("browser_act", payload)
    try:
        from .notify import notify
        what = f"{payload['action']} on {payload['url']}"
        if payload["selector"]:
            what += f" ({payload['selector']})"
        notify(store, "Rohost needs your permission",
               f"Approve in the Rohost UI: {what}")
    except Exception:  # noqa: BLE001 — card exists even if ping fails
        pass
    deadline = time.monotonic() + _approval_timeout()
    while time.monotonic() < deadline:
        status = store.approval_status(aid)
        if status == "denied":
            return {"error": "user denied this browser action",
                    "approval_id": aid}
        if status == "approved":
            if not store.approval_claim(aid):
                return {"error": "approval already being executed",
                        "approval_id": aid}
            result = browse(payload["url"],
                            action=payload["action"] or "click",
                            selector=payload["selector"],
                            value=payload["value"], confirm=True)
            if result.get("signin"):
                from .signins import handle_signin
                result = handle_signin(store, result)
            store.approval_finish(aid, ok="error" not in result)
            result["approval_id"] = aid
            return result
        if status is None:
            return {"error": "approval record disappeared",
                    "approval_id": aid}
        time.sleep(0.5)
    store.approval_expire(aid)
    return {"error": "approval timed out waiting for the user; "
                     "ask them to approve in the Rohost UI and retry",
            "approval_id": aid}


def handle(store: Store, msg: dict) -> dict | None:
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        result = {"protocolVersion": "2024-11-05",
                  "capabilities": {"tools": {}},
                  "serverInfo": {"name": "rohost", "version": __version__}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        p = msg.get("params") or {}
        if not isinstance(p, dict):
            p = {}
        try:
            text = call_tool(store, p["name"], p.get("arguments", {}))
            result = {"content": [{"type": "text", "text": text}]}
        except Exception as e:  # report to model, don't crash the server
            result = {"content": [{"type": "text", "text": f"error: {e}"}],
                      "isError": True}
    elif method == "ping":
        result = {}
    elif mid is None:
        return None  # notification, e.g. notifications/initialized
    else:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": f"unknown method {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve(store: Store | None = None, stdin=None, stdout=None) -> None:
    from .log import log, set_stream
    set_stream(sys.stderr)  # stdout is the MCP protocol channel
    log("mcp", "server started (stdio)")
    store = store or Store()
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(msg, dict):
            continue
        resp = handle(store, msg)
        if resp is not None:
            stdout.write(json.dumps(resp) + "\n")
            stdout.flush()
