"""Secure sign-in flow — credential card + OS keychain, never chat.

When the browser lands on a sign-in page, Rohost does not tell the
user to go sign in themselves, and never asks for a password in
chat. Instead:

1. A saved credential for the site exists in the OS keychain
   (Windows Credential Manager / macOS Keychain / Linux Secret
   Service): Rohost shows an approval card naming the site and
   username (never the password), and on approval fills + submits
   the login form itself, then continues the original task in the
   same run.
2. No saved credential: a secure credential card appears live in
   the UI (masked password field). On submit the password goes
   straight from the localhost POST into the OS keychain — it is
   never written to SQLite, chat history, memory, or logs — and
   Rohost fills the form and continues in the same run.

Session cookies persist in the persistent browser profile, so most
later visits need no sign-in at all. If no OS keychain is
available Rohost refuses to store the password in plain text and
says so clearly.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

from . import vault
from .log import log
from .store import home

_SIGNIN_RE = re.compile(
    r"sign[\s\-_]in\b|signin\b|log[\s\-_]in\b|login\b|/auth\b|"
    r"/sso\b|authenticate|account/login", re.IGNORECASE)


def site_key(url: str) -> str:
    """Stable per-site key: lowercase hostname without www."""
    host = (urlparse(url or "").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def detect_signin(url: str, title: str = "",
                  has_password: bool = False) -> bool:
    """Is this page a sign-in page? A visible password field is the
    strongest signal; sign-in URL/title patterns cover pages whose
    password field appears after a first username step."""
    if has_password:
        return True
    path = urlparse(url or "").path.lower()
    if re.search(r"/(login|signin|sign-in|auth|sso)(/|$)", path):
        return True
    return bool(re.search(r"^\s*(sign in|log in|login)\b",
                          title or "", re.IGNORECASE))


# --------------------------------------------------------------------------
# Saved sign-ins index: site + username only, plain JSON in the home.
# The password itself lives ONLY in the OS keychain, as a JSON value
# under vault name "signin:<site>".
# --------------------------------------------------------------------------

def _index_path(base: Path | None = None) -> Path:
    return (Path(base) if base else home()) / "signins.json"


def _load_index(base: Path | None = None) -> list[dict]:
    try:
        data = json.loads(_index_path(base).read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:  # noqa: BLE001 — no index yet
        return []


def _save_index(rows: list[dict], base: Path | None = None) -> None:
    path = _index_path(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=1), encoding="utf-8")


def saved_signins(base: Path | None = None) -> list[dict]:
    """Site + username only — safe for Settings/API responses."""
    return [{"site": r.get("site", ""), "username": r.get("username", "")}
            for r in _load_index(base) if r.get("site")]


def get_credential(site: str,
                   base: Path | None = None) -> tuple[str, str] | None:
    raw = vault.vault_get(f"signin:{site}")
    if not raw:
        return None
    try:
        data = json.loads(raw)
        username, password = data.get("username", ""), data.get("password", "")
    except (ValueError, AttributeError):
        return None
    return (username, password) if username and password else None


def save_credential(site: str, username: str, password: str,
                    base: Path | None = None) -> bool:
    """Save to the OS keychain. False = no keychain; nothing stored."""
    if not vault.vault_set(f"signin:{site}",
                           json.dumps({"username": username,
                                       "password": password})):
        return False
    rows = [r for r in _load_index(base) if r.get("site") != site]
    rows.append({"site": site, "username": username})
    _save_index(sorted(rows, key=lambda r: r["site"]), base)
    log("signin", f"saved sign-in for {site} (user {username}) "
                  f"in {vault.store_name()}")
    return True


def delete_signin(site: str, base: Path | None = None) -> bool:
    vault.vault_delete(f"signin:{site}")
    rows = _load_index(base)
    kept = [r for r in rows if r.get("site") != site]
    _save_index(kept, base)
    log("signin", f"deleted saved sign-in for {site}")
    return len(kept) != len(rows)


def vault_info() -> dict:
    return {"available": vault.vault_available(),
            "store": vault.store_name()}


# --------------------------------------------------------------------------
# Credential-card submit (called by the UI backend on localhost POST)
# --------------------------------------------------------------------------

def submit_signin(store, request_id, username: str,
                  password: str) -> dict:
    """Handle the card POST. Password goes to the keychain only."""
    try:
        rid = int(request_id)
    except (TypeError, ValueError):
        return {"error": "unknown sign-in request"}
    req = store.signin_request_get(rid)
    if req is None or req["status"] != "pending":
        return {"error": "this sign-in card is no longer active"}
    username = (username or "").strip()
    if not username or not password:
        return {"error": "enter both username and password"}
    if not save_credential(req["site"], username, password,
                           base=store.base):
        store.signin_request_set(rid, "failed", only_from="pending")
        log("signin", f"#{rid} refused: no OS keychain available")
        return {"error": (
            f"No {vault.store_name()} is available on this machine, "
            "so Rohost will not store your password in plain text. "
            "Reinstall Rohost (keyring is a default dependency) and "
            "restart, then ask again:\n```\npip install -e .\n```\n"
            "Or use Take over in the Browser panel to sign in "
            "yourself this once.")}
    store.signin_request_set(rid, "submitted", only_from="pending")
    log("signin", f"#{rid} credential received for {req['site']} "
                  f"(user {username}); signing in")
    return {"ok": True, "site": req["site"], "username": username,
            "note": f"Saved in {vault.store_name()}. Rohost is "
                    "signing in and continuing your task."}


def cancel_signin(store, request_id) -> dict:
    try:
        rid = int(request_id)
    except (TypeError, ValueError):
        return {"error": "unknown sign-in request"}
    if store.signin_request_set(rid, "denied", only_from="pending"):
        log("signin", f"#{rid} credential card cancelled by user")
        return {"ok": True}
    return {"error": "this sign-in card is no longer active"}


# --------------------------------------------------------------------------
# Orchestration: called after browser_open lands on a sign-in page.
# Waits inside the same MCP run, like the browser_act approval, so
# the original task continues without the user re-asking.
# --------------------------------------------------------------------------

def _timeout() -> float:
    try:
        return max(1.0, float(os.environ.get("ROHOST_SIGNIN_TIMEOUT",
                                             "600")))
    except ValueError:
        return 600.0


def _notify(store, title: str, body: str) -> None:
    try:
        from .notify import notify
        notify(store, title, body)
    except Exception:  # noqa: BLE001 — card exists even if ping fails
        pass


def _fill(store, site: str, url: str, username: str, password: str,
          fill_fn) -> dict:
    result = fill_fn(url, username, password)
    if "error" in result:
        return result
    result["signin"] = {"site": site, "username": username,
                        "status": "signed-in"}
    return result


def handle_signin(store, result: dict, fill_fn=None,
                  timeout: float | None = None) -> dict:
    """If `result` is a sign-in page, run the secure sign-in flow.

    Returns the post-sign-in page snapshot (same run), or a clear
    error. Non-sign-in results pass through untouched."""
    info = result.get("signin") if isinstance(result, dict) else None
    if not info or "error" in result:
        return result
    if fill_fn is None:
        from .browser import fill_signin
        fill_fn = fill_signin
    url = result.get("url", "")
    site = info.get("site") or site_key(url)
    wait = _timeout() if timeout is None else timeout
    log("signin", f"sign-in page detected at {site} ({url})")

    cred = get_credential(site, base=store.base)
    if cred:
        username, password = cred
        # Approval card naming site + username; password never shown.
        aid = store.approval_add("signin_fill", {
            "site": site, "url": url, "username": username,
            "_waiting": True,
            "action": f"Sign in to {site} as {username} using the "
                      f"saved password from {vault.store_name()}"})
        _notify(store, "Rohost needs your permission",
                f"Approve sign-in to {site} as {username} "
                "in the Rohost UI.")
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            status = store.approval_status(aid)
            if status == "denied":
                return {"error": f"user denied sign-in to {site}",
                        "url": url, "signin": {"site": site,
                                               "status": "denied"}}
            if status == "approved":
                if not store.approval_claim(aid):
                    return {"error": "sign-in already being executed",
                            "url": url}
                filled = _fill(store, site, url, username, password,
                               fill_fn)
                store.approval_finish(aid, ok="error" not in filled)
                return filled
            if status is None:
                break
            time.sleep(0.5)
        store.approval_expire(aid)
        return {"error": f"sign-in to {site} timed out waiting for "
                         "approval in the Rohost UI; ask again and "
                         "approve the card",
                "url": url, "signin": {"site": site, "status": "timeout"}}

    # No saved credential: secure card in the UI, wait for submit.
    rid = store.signin_request_add(site, url, result.get("title", ""))
    _notify(store, "Rohost needs your sign-in",
            f"Enter your {site} username and password in the secure "
            "card in the Rohost UI — never in chat. It will be saved "
            f"in {vault.store_name()}.")
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        status = store.signin_request_status(rid)
        if status == "submitted":
            cred = get_credential(site, base=store.base)
            if not cred:
                store.signin_request_set(rid, "failed")
                return {"error": "saved credential could not be read "
                                 f"back from {vault.store_name()}",
                        "url": url}
            filled = _fill(store, site, url, cred[0], cred[1], fill_fn)
            store.signin_request_set(
                rid, "done" if "error" not in filled else "failed")
            return filled
        if status == "denied":
            return {"error": f"user cancelled the {site} sign-in card",
                    "url": url,
                    "signin": {"site": site, "status": "denied"}}
        if status == "failed":
            return {"error": (
                f"could not save the {site} password: no "
                f"{vault.store_name()} available, and Rohost never "
                "stores passwords in plain text. Run "
                "pip install -e ., restart, and ask again — or Take "
                "over in the Browser panel to sign in yourself."),
                "url": url, "signin": {"site": site, "status": "failed"}}
        if status is None:
            break
        time.sleep(0.5)
    store.signin_request_set(rid, "expired", only_from="pending")
    return {"error": f"sign-in card for {site} timed out; ask again "
                     "and fill the secure card in the Rohost UI",
            "url": url, "signin": {"site": site, "status": "timeout"}}
