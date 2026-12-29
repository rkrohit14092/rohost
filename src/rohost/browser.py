"""Browser module — Rohost's hands on the web.

Playwright with a persistent profile inside the Rohost home
(~/.rohost/browser-profile), so logins survive restarts and VM moves
with the home volume. The user logs in once, headed (`rohost browser-login`);
after that the agent can read and act on sites as the user.

Safety: reading is free. Clicking/typing/submitting requires confirm=True,
which the agent may only pass after the user approved that exact action
(see .github/skills/browser/SKILL.md). Purchases, sending messages, and
deleting always need explicit approval.
"""
from __future__ import annotations

from pathlib import Path

from .store import home

INSTALL_HINT = ("Browser module needs Playwright:\n"
                "  pip install 'rohost[browser]'\n"
                "  playwright install chromium")


def profile_dir() -> Path:
    p = home() / "browser-profile"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


def available() -> bool:
    return _playwright() is not None


def _snapshot(page) -> dict:
    text = page.inner_text("body")[:8000]
    links = page.eval_on_selector_all(
        "a[href]", "els => els.slice(0,80).map(e => "
        "({text: e.innerText.trim().slice(0,80), href: e.href}))")
    return {"url": page.url, "title": page.title(),
            "text": text, "links": links}


def browse(url: str, action: str = "open", selector: str = "",
           value: str = "", confirm: bool = False,
           headed: bool = False, screenshot: str = "") -> dict:
    """Open a page (persistent profile) and optionally act on it.

    action: open | click | type | press-enter
    click/type require confirm=True (user approved this exact action).
    """
    if action in ("click", "type", "press-enter") and not confirm:
        return {"error": "approval required: ask the user, then retry "
                         "with confirm=true"}
    sync_playwright = _playwright()
    if sync_playwright is None:
        return {"error": INSTALL_HINT}
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(profile_dir()), headless=not headed)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        if action == "click":
            page.click(selector, timeout=15000)
            page.wait_for_load_state("domcontentloaded")
        elif action == "type":
            page.fill(selector, value, timeout=15000)
        elif action == "press-enter":
            page.keyboard.press("Enter")
            page.wait_for_load_state("domcontentloaded")
        if screenshot:
            page.screenshot(path=screenshot)
        result = _snapshot(page)
        ctx.close()
        return result


def login(url: str) -> dict:
    """Headed window so the user can sign in once; profile persists."""
    return browse(url, headed=True)
