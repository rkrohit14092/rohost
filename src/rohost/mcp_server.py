"""MCP server (stdio, JSON-RPC 2.0, stdlib only).

This is how Copilot — in VS Code agent mode or Copilot CLI — reaches Rohost's
body: memory, goals, and schedules become tools the model can call.
Register it in .vscode/mcp.json or ~/.copilot/mcp-config.json.
"""
from __future__ import annotations

import json
import sys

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
                    "return title, visible text, and links. Reading is free; "
                    "logins persist from `rohost browser-login`.",
     "inputSchema": {"type": "object", "properties": {
         "url": {"type": "string"}}, "required": ["url"]}},
    {"name": "browser_act",
     "description": "Click or type on a page. REQUIRES confirm=true, which "
                    "you may only pass after the user approved this exact "
                    "action. Purchases/messages/deletes always need approval.",
     "inputSchema": {"type": "object", "properties": {
         "url": {"type": "string"},
         "action": {"type": "string", "enum": ["click", "type", "press-enter"]},
         "selector": {"type": "string"}, "value": {"type": "string"},
         "confirm": {"type": "boolean"}},
         "required": ["url", "action", "confirm"]}},
]


def call_tool(store: Store, name: str, args: dict) -> str:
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
    if name == "browser_act" and not args.get("confirm"):
        aid = store.approval_add("browser_act", args)
        return json.dumps({"approval_pending": aid,
                           "note": "User must approve in Rohost UI/CLI"})
    if name in ("browser_open", "browser_act"):
        from .browser import browse
        return json.dumps(browse(
            args["url"], action=args.get("action", "open"),
            selector=args.get("selector", ""), value=args.get("value", ""),
            confirm=bool(args.get("confirm", False))))
    raise ValueError(f"unknown tool {name}")


def handle(store: Store, msg: dict) -> dict | None:
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        result = {"protocolVersion": "2024-11-05",
                  "capabilities": {"tools": {}},
                  "serverInfo": {"name": "rohost", "version": __version__}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        p = msg.get("params", {})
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
        resp = handle(store, msg)
        if resp is not None:
            stdout.write(json.dumps(resp) + "\n")
            stdout.flush()
