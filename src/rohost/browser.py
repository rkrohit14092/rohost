"""Browser module — Rohost's hands on the web.

Playwright with a persistent profile inside the Rohost home
(~/.rohost/browser-profile), so logins survive restarts and VM moves
with the home volume. The user logs in once, headed (`rohost browser-login`);
after that the agent can read and act on sites as the user.

The browser session stays open between actions so the UI can show a live
view (current page screenshot, URL, action log) in its browser panel.
The user can take over at any time: the same persistent profile reopens
in a headed window on their machine, agent browser actions pause, and
handing back resumes headless work where it left off.

Safety: reading is free. Clicking/typing/submitting requires confirm=True,
which the agent may only pass after the user approved that exact action
(see .github/skills/browser/SKILL.md). Purchases, sending messages, and
deleting always need explicit approval.
"""
from __future__ import annotations

import datetime
import json
import os
import queue
import time
import threading
from pathlib import Path

from .log import log, snippet
from .store import home

INSTALL_HINT = ("Playwright is not installed, so Rohost cannot open "
                "the browser yet. Install it, then restart Rohost:\n"
                "```\n"
                'pip install -e .\n'
                "playwright install chromium\n"
                "```")
CHROMIUM_HINT = ("Playwright is installed but its Chromium browser is "
                 "not, so Rohost cannot open the browser yet. "
                 "Install it, then restart Rohost:\n"
                 "```\n"
                 "playwright install chromium\n"
                 "```")

_MAX_ACTIONS = 50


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


_readiness_cache: dict | None = None


def readiness(force: bool = False) -> dict:
    """Can the browser actually open? Playwright package AND Chromium.

    `available()` only proves the Python package imports; the common
    corporate-machine failure is the package present but the Chromium
    download missing, which used to fail silently at launch time.
    Cached: probing starts the Playwright driver briefly.
    """
    global _readiness_cache
    if _readiness_cache is not None and not force:
        return dict(_readiness_cache)
    result = {"playwright": False, "chromium": False, "ready": False,
              "detail": "", "fix": [], "hint": INSTALL_HINT}
    sync_playwright = _playwright()
    if sync_playwright is None:
        result["detail"] = "Playwright package is not installed."
        result["fix"] = ['pip install -e .',
                         "playwright install chromium"]
    else:
        result["playwright"] = True
        try:
            with sync_playwright() as pw:
                exe = pw.chromium.executable_path
            if exe and Path(exe).exists():
                result.update(chromium=True, ready=True, hint=None,
                              detail=f"Chromium ready ({exe}).")
            else:
                result.update(detail="Chromium is not downloaded yet "
                              f"(expected at {exe}).",
                              fix=["playwright install chromium"],
                              hint=CHROMIUM_HINT)
        except Exception as e:  # noqa: BLE001 — report, never crash UI
            result.update(detail=f"Playwright check failed: {e}",
                          fix=["playwright install chromium"],
                          hint=CHROMIUM_HINT)
    _readiness_cache = result
    return dict(result)


def log_readiness() -> dict:
    """Startup line so a broken browser is visible immediately."""
    r = readiness()
    if r["ready"]:
        log("browser", "ready — Playwright + Chromium installed")
    else:
        log("browser", "NOT READY — " + r["detail"]
            + " Fix: " + " && ".join(r["fix"])
            + " (then restart Rohost)")
    return r


# --------------------------------------------------------------------------
# Session state (read by the UI browser panel; never raises)
# --------------------------------------------------------------------------

_lock = threading.Lock()
_state = {
    "active": False,       # a browser context is open right now
    "headed": False,       # open in a visible window (takeover/login)
    "takeover": False,     # user is driving; agent actions pause
    "url": "",
    "title": "",
    "error": "",
    "actions": [],         # [{time, action, detail}], newest last
    "screenshot_error": "",
    "last_url": "",        # page before auto-close (follow-ups reopen it)
}


def _state_file():
    return home() / "browser-state.json"


def _shot_file():
    return home() / "browser-shot.png"


def _persist() -> None:
    """Mirror state to disk: browsing runs in the MCP process while
    the UI panel is served by another process, so in-memory state
    alone leaves the panel blind."""
    try:
        with _lock:
            snap = dict(_state)
            snap["actions"] = list(_state["actions"])
        snap["updated"] = time.time()
        snap["pid"] = os.getpid()
        _state_file().write_text(json.dumps(snap), encoding="utf-8")
    except Exception:  # noqa: BLE001 — panel aid, never break browsing
        pass


def _record(action: str, detail: str = "") -> None:
    entry = {"time": datetime.datetime.now().strftime("%H:%M:%S"),
             "action": action, "detail": snippet(detail, 120)}
    with _lock:
        _state["actions"] = (_state["actions"] + [entry])[-_MAX_ACTIONS:]
    _persist()
    log("browser", f"{action} {entry['detail']}".rstrip())


def _disk_state() -> dict:
    """The on-disk mirror, whichever process wrote it last."""
    try:
        data = json.loads(_state_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001 — no mirror yet
        return {}


def _valid_url(url) -> str:
    url = (url or "").strip()
    return url if url.startswith(("http://", "https://")) else ""


def _last_action_url(actions) -> str:
    """Newest http(s) URL mentioned in the action log, if any."""
    import re
    for entry in reversed(actions or []):
        match = re.search(r"https?://[^\s\"'<>]+",
                          str(entry.get("detail", "")))
        if match:
            return match.group(0).rstrip(").,")
    return ""


def _current_url() -> str:
    """Where the browser actually is, across processes.

    Browsing runs in the MCP process; takeover runs in the UI
    process, whose in-memory URL is empty. Reading only memory
    reopened the profile on about:blank instead of the page the
    panel was showing (e.g. a sign-in page). Prefer the live page,
    then this process's state, then the disk mirror, then the
    last URL in the action log."""
    if _page is not None:
        try:
            url = _valid_url(_page.url)
            if url:
                return url
        except Exception:  # noqa: BLE001 — page may be closing
            pass
    with _lock:
        url = _valid_url(_state["url"])
        actions = list(_state["actions"])
    if url:
        return url
    disk = _disk_state()
    return (_valid_url(disk.get("url"))
            or _last_action_url(disk.get("actions"))
            or _last_action_url(actions))


def last_url() -> str:
    """Last page the browser showed, across processes ("" if none).

    Follow-up turns ("any comment on that?") reopen this page
    instead of answering from memory or claiming no browser.
    Survives the auto-close after a task (close_browser keeps it
    in last_url while clearing the live page state)."""
    url = _current_url()
    if url:
        return url
    with _lock:
        url = _valid_url(_state.get("last_url"))
    return url or _valid_url(_disk_state().get("last_url"))


def _adopt_disk_state() -> None:
    """Pull url/title/actions from the mirror into this process so
    taking over (or handing back) does not lose the current page."""
    disk = _disk_state()
    if not disk or disk.get("pid") == os.getpid():
        return
    with _lock:
        if not _valid_url(_state["url"]) and _valid_url(disk.get("url")):
            _state["url"] = disk["url"]
            _state["title"] = disk.get("title", "")
        if disk.get("actions"):
            _state["actions"] = disk["actions"][-_MAX_ACTIONS:]


def state() -> dict:
    """Snapshot for the UI panel. Safe when no browser is running.

    Merges the on-disk mirror so activity from the MCP process
    (where Copilot's browser tools run) shows in the UI process.
    """
    with _lock:
        snap = dict(_state)
        snap["actions"] = list(_state["actions"])
    disk = _disk_state()
    if disk and disk.get("pid") != os.getpid():
        for key in ("active", "headed", "url", "title", "error",
                    "actions", "last_url"):
            if key in disk:
                snap[key] = disk[key]
        snap["takeover"] = snap["takeover"] or disk.get(
            "takeover", False)
    try:
        snap["screenshot_mtime"] = _shot_file().stat().st_mtime
    except OSError:
        snap["screenshot_mtime"] = None
    snap["installed"] = available()
    snap["readiness"] = readiness()
    snap["install_hint"] = snap["readiness"]["hint"]
    return snap


def _set(**kw) -> None:
    with _lock:
        _state.update(kw)
    _persist()


# --------------------------------------------------------------------------
# Worker thread: Playwright's sync API is thread-affine, so every browser
# operation runs on one dedicated thread, queued in order.
# --------------------------------------------------------------------------

_jobs: queue.Queue = queue.Queue()
_worker: threading.Thread | None = None
_pw = None
_ctx = None
_page = None


def _worker_loop() -> None:
    while True:
        fn, done, box = _jobs.get()
        try:
            box["result"] = fn()
        except Exception as e:  # noqa: BLE001 — reported to the caller
            box["error"] = e
        finally:
            done.set()


def _submit(fn, timeout: float = 90):
    global _worker
    if _worker is None or not _worker.is_alive():
        _worker = threading.Thread(target=_worker_loop, daemon=True,
                                   name="rohost-browser")
        _worker.start()
    done, box = threading.Event(), {}
    _jobs.put((fn, done, box))
    if not done.wait(timeout):
        raise TimeoutError("browser operation timed out")
    if "error" in box:
        raise box["error"]
    return box.get("result")


def _close_locked() -> None:
    """Worker thread only."""
    global _pw, _ctx, _page
    for closer in (lambda: _ctx and _ctx.close(),
                   lambda: _pw and _pw.stop()):
        try:
            closer()
        except Exception:  # noqa: BLE001 — closing must not crash
            pass
    _pw = _ctx = _page = None
    _set(active=False, headed=False)


def _pid_alive(pid) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0 or pid == os.getpid():
        return pid == os.getpid()
    if os.name == "nt":
        try:
            import ctypes
            handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
            if handle:
                ctypes.windll.kernel32.CloseHandle(handle)
                return True
            return False
        except Exception:  # noqa: BLE001 — assume alive, wait briefly
            return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _request_release(timeout: float = 10.0) -> bool:
    """Ask the process holding the profile to close its context.

    The persistent profile allows one Chromium at a time. Browsing
    (MCP process) keeps it open headless; takeover (UI process)
    launching the same profile then contends for the singleton
    lock and can land on a blank window. The owner watches the
    mirror (see _monitor_loop) and closes, preserving its URL."""
    deadline = time.time() + timeout
    while True:
        disk = _disk_state()
        owner = disk.get("pid")
        if not disk.get("active") or owner == os.getpid() \
                or not _pid_alive(owner):
            return True
        disk["release_request"] = {"by": os.getpid(), "ts": time.time()}
        try:
            _state_file().write_text(json.dumps(disk), encoding="utf-8")
        except Exception:  # noqa: BLE001
            return False
        if time.time() >= deadline:
            log("browser", f"profile still held by pid {owner}; "
                           "launching anyway with retries")
            return False
        time.sleep(0.4)


_monitor: threading.Thread | None = None


def _check_release_request() -> bool:
    """Owner side: another process wants the profile — close ours."""
    if _ctx is None:
        return False
    req = _disk_state().get("release_request") or {}
    if req.get("by") in (None, os.getpid()):
        return False
    if time.time() - float(req.get("ts") or 0) > 60:
        return False
    log("browser", "releasing browser profile to pid "
                   f"{req.get('by')} (current page: {_current_url()})")
    try:
        _submit(_close_locked, timeout=20)
    except Exception as e:  # noqa: BLE001
        log("browser", f"profile release failed: {e}")
        return False
    return True


_capture_pending = threading.Event()
_last_live_capture = 0.0


def _maybe_live_capture() -> None:
    """Queue a panel screenshot ~1x/sec while a page is open, so
    the live browser panel actually moves (navigation, typing,
    takeover) instead of only refreshing after each action.
    One pending capture max — never piles up behind a long job."""
    global _last_live_capture
    if _ctx is None or _page is None or not _state["active"]:
        return
    now = time.time()
    if now - _last_live_capture < 1.0 or _capture_pending.is_set():
        return
    _last_live_capture = now
    _capture_pending.set()

    def job():
        try:
            if _page is not None:
                _refresh_page_info()
                _capture(_page, quiet=True, wait_ms=0)
        finally:
            _capture_pending.clear()

    _jobs.put((job, threading.Event(), {}))


def _monitor_loop() -> None:
    while True:
        time.sleep(0.5)
        try:
            _check_release_request()
            _maybe_live_capture()
        except Exception:  # noqa: BLE001 — monitor must survive
            pass


def _start_monitor() -> None:
    global _monitor
    if _monitor is None or not _monitor.is_alive():
        _monitor = threading.Thread(target=_monitor_loop, daemon=True,
                                    name="rohost-browser-monitor")
        _monitor.start()


def _goto(page, url: str) -> bool:
    """Navigate with retries; never silently leave a blank page."""
    for attempt in range(1, 4):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            if _valid_url(page.url):
                log("browser", f"opened {page.url}")
                return True
            log("browser", f"goto {url} left page at {page.url!r} "
                           f"(attempt {attempt})")
        except Exception as e:  # noqa: BLE001 — retry, then report
            log("browser", f"goto {url} failed (attempt {attempt}): {e}")
        if attempt < 3:
            time.sleep(1)
    return False


def _ensure(headed: bool, resume_url: str = ""):
    """Worker thread only: open (or reopen in the other mode) the session,
    landing on the exact current page — never a blank window."""
    global _pw, _ctx, _page
    target = _valid_url(resume_url) or _current_url()
    if _ctx is not None and _state["headed"] == headed and _page is not None:
        if target and not _valid_url(_page.url):
            _goto(_page, target)
            _refresh_page_info()
        return _page
    _close_locked()
    _request_release()
    _adopt_disk_state()
    target = target or _current_url()
    sync_playwright = _playwright()
    last_error = None
    for attempt in range(1, 4):
        try:
            _pw = sync_playwright().start()
            _ctx = _pw.chromium.launch_persistent_context(
                str(profile_dir()), headless=not headed)
            break
        except Exception as e:  # noqa: BLE001 — profile lock race
            last_error = e
            log("browser", f"profile launch failed (attempt {attempt}): {e}")
            try:
                _pw and _pw.stop()
            except Exception:  # noqa: BLE001
                pass
            _pw = _ctx = _page = None
            if attempt < 3:
                _request_release(timeout=3)
                time.sleep(1)
    if _ctx is None:
        raise RuntimeError(f"could not open browser profile: {last_error}")
    _page = _ctx.pages[0] if _ctx.pages else _ctx.new_page()
    _set(active=True, headed=headed, error="")
    _start_monitor()
    if target:
        log("browser", f"{'takeover' if headed else 'browser'} "
                       f"opening current page: {target}")
        if not _goto(_page, target):
            _set(error=f"could not reopen {target}; "
                       "the browser window is open — paste the "
                       "address there, or ask Rohost again")
    _refresh_page_info()
    return _page


def _refresh_page_info() -> None:
    """Worker thread only: cache URL/title for state()."""
    if _page is None:
        return
    try:
        _set(url=_page.url, title=_page.title())
    except Exception:  # noqa: BLE001
        pass


def _capture(page, quiet: bool = False, wait_ms: int = 250) -> None:
    """Worker thread: screenshot for the live panel, with logging.

    Written to <home>/browser-shot.png — the same home the UI
    process reads (ROHOST_HOME is pinned in the MCP registration),
    so the panel can show MCP-process browsing. quiet=True is the
    1s live-panel capture: no per-frame log spam.
    """
    try:
        if wait_ms:
            page.wait_for_timeout(wait_ms)  # let first paint land
        data = page.screenshot()
        _shot_file().write_bytes(data)
        _set(screenshot_error="")
        if not quiet:
            log("browser", f"screenshot captured ({len(data)} bytes) "
                           f"-> {_shot_file()}")
    except Exception as e:  # noqa: BLE001 — panel aid, but say why
        _set(screenshot_error=str(e))
        if not quiet:
            log("browser", f"screenshot capture FAILED: {e}")


def _has_password_field(page) -> bool:
    try:
        return bool(page.evaluate(
            "() => [...document.querySelectorAll("
            "'input[type=password]')].some(e => {"
            " const r = e.getBoundingClientRect();"
            " const s = getComputedStyle(e);"
            " return r.width > 0 && r.height > 0"
            "   && s.visibility !== 'hidden' && s.display !== 'none'; })"))
    except Exception:  # noqa: BLE001 — detection aid only
        return False


def _signin_info(page) -> dict | None:
    """Sign-in page? Worker thread only. Screenshot is captured
    before this runs, so the panel shows the sign-in page live."""
    from .signins import detect_signin, site_key
    try:
        url, title = page.url, page.title()
    except Exception:  # noqa: BLE001
        return None
    if detect_signin(url, title, _has_password_field(page)):
        return {"site": site_key(url), "url": url, "title": title,
                "status": "sign-in-required"}
    return None


def _settle(page) -> None:
    """Give SPA content (PR comments etc.) a moment to render.

    domcontentloaded alone often snapshots a dashboard shell whose
    comments/activity have not loaded yet — the model then sees a
    comment count with no comment content. Best effort only."""
    for state, timeout in (("networkidle", 3000),):
        try:
            page.wait_for_load_state(state, timeout=timeout)
        except Exception:  # noqa: BLE001 — SPA may never go idle
            pass
    try:
        page.wait_for_timeout(500)
    except Exception:  # noqa: BLE001
        pass


# Comment/activity blocks, extracted separately so they are not
# buried (or truncated away) in the page text: a follow-up asking
# "any comment on that?" needs who wrote what, not just "2".
_COMMENT_SELECTORS = (
    "[data-testid*='comment' i]", "[class*='comment' i]",
    "[id*='comment' i]", "[aria-label*='comment' i]",
    "article", "[role='article']",
)


def _page_comments(page) -> list[str]:
    try:
        found = page.evaluate(
            """(selectors) => {
              const seen = new Set(), out = [];
              for (const sel of selectors) {
                for (const el of document.querySelectorAll(sel)) {
                  const text = (el.innerText || '').trim()
                    .replace(/\\n{3,}/g, '\\n\\n');
                  if (text.length < 3 || text.length > 4000) continue;
                  if (seen.has(text)) continue;
                  // skip containers that merely wrap a smaller block
                  if (out.some(t => t.includes(text))) continue;
                  seen.add(text); out.push(text);
                  if (out.length >= 30) return out;
                }
              }
              return out;
            }""", list(_COMMENT_SELECTORS))
    except Exception:  # noqa: BLE001 — extraction aid only
        return []
    comments, used = [], 0
    for item in found or []:
        text = str(item).strip()
        if not text or used + len(text) > 8000:
            continue
        comments.append(text)
        used += len(text)
    return comments


def _snapshot(page) -> dict:
    try:
        text = page.inner_text("body")[:16000]
    except Exception:  # noqa: BLE001 — still return what we can
        text = ""
    try:
        links = page.eval_on_selector_all(
            "a[href]", "els => els.slice(0,120).map(e => "
            "({text: e.innerText.trim().slice(0,120), href: e.href}))")
    except Exception:  # noqa: BLE001
        links = []
    try:
        headings = page.eval_on_selector_all(
            "h1,h2,h3", "els => els.slice(0,40).map(e => "
            "e.innerText.trim()).filter(Boolean)")
    except Exception:  # noqa: BLE001
        headings = []
    snap = {"url": page.url, "title": page.title(),
            "text": text, "links": links, "headings": headings,
            "comments": _page_comments(page)}
    info = _signin_info(page)
    if info:
        snap["signin"] = info
    return snap


_USERNAME_SELECTORS = (
    "input[autocomplete='username']", "input[type='email']",
    "input[name*='user' i]", "input[id*='user' i]",
    "input[name*='email' i]", "input[id*='email' i]",
    "input[name*='login' i]", "input[id*='login' i]",
)
_SUBMIT_SELECTORS = (
    "button[type='submit']", "input[type='submit']",
    "button:has-text('Sign in')", "button:has-text('Log in')",
    "button:has-text('Login')", "button:has-text('Continue')",
)


def _fill_first(page, selectors, value, timeout=5000) -> bool:
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if loc.is_visible(timeout=500):
                loc.fill(value, timeout=timeout)
                return True
        except Exception:  # noqa: BLE001 — try the next selector
            continue
    return False


def fill_signin(url: str, username: str, password: str) -> dict:
    """Fill + submit the sign-in form on the current page.

    Called only after the secure card / approval card. The password
    is never logged or recorded — only site + username are."""
    from .signins import site_key
    site = site_key(url)
    if _state["takeover"] or _disk_takeover():
        return {"error": "paused: you have taken over the browser. "
                         "Hand it back in the browser panel to resume."}
    ready = readiness()
    if not ready["ready"]:
        return {"error": ready["hint"]}
    _record("sign-in", f"{site} as {username}")

    def job():
        page = _ensure(False)
        if site_key(page.url) != site or not _has_password_field(page):
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
        # Some flows are two-step: username first, password next.
        _fill_first(page, _USERNAME_SELECTORS, username)
        if not _has_password_field(page):
            for sel in _SUBMIT_SELECTORS:
                try:
                    loc = page.locator(sel).first
                    if loc.is_visible(timeout=500):
                        loc.click(timeout=5000)
                        break
                except Exception:  # noqa: BLE001
                    continue
            try:
                page.wait_for_selector("input[type='password']",
                                       state="visible", timeout=10000)
            except Exception:  # noqa: BLE001
                pass
            _fill_first(page, _USERNAME_SELECTORS, username)
        if not _fill_first(page, ("input[type='password']",), password):
            _capture(page)
            return {"error": f"could not find the password field on "
                             f"{site}; Take over in the Browser panel "
                             "to sign in yourself this once",
                    "url": page.url}
        submitted = False
        for sel in _SUBMIT_SELECTORS:
            try:
                loc = page.locator(sel).first
                if loc.is_visible(timeout=500):
                    loc.click(timeout=10000)
                    submitted = True
                    break
            except Exception:  # noqa: BLE001
                continue
        if not submitted:
            page.keyboard.press("Enter")
        try:
            page.wait_for_load_state("domcontentloaded", timeout=30000)
        except Exception:  # noqa: BLE001 — SPA may not navigate
            pass
        page.wait_for_timeout(800)
        _capture(page)
        _refresh_page_info()
        snap = _snapshot(page)
        if snap.get("signin"):
            _record("sign-in failed", f"{site} still on sign-in page")
            return {"error": f"sign-in to {site} did not go through "
                             "(wrong password, or a verification step "
                             "is showing). Check the Browser panel; "
                             "update the saved sign-in in Settings if "
                             "the password changed.",
                    "url": snap["url"], "title": snap["title"],
                    "text": snap["text"]}
        _record("signed in", f"{site} as {username}")
        return snap

    try:
        return _submit(job)
    except Exception as e:  # noqa: BLE001
        _record("error", f"sign-in to {site} failed")
        log("browser", f"sign-in FAILED for {site}: {e}")
        return {"error": f"sign-in to {site} failed: {e}"}


# --------------------------------------------------------------------------
# Public operations
# --------------------------------------------------------------------------

def _disk_takeover() -> bool:
    """Takeover may have been requested in the UI process while
    browsing runs in the MCP process: check the mirrored state."""
    return bool(_disk_state().get("takeover"))


def browse(url: str, action: str = "open", selector: str = "",
           value: str = "", confirm: bool = False,
           headed: bool = False, screenshot: str = "") -> dict:
    """Open a page (persistent profile) and optionally act on it.

    action: open | click | type | press-enter
    click/type require confirm=True (user approved this exact action).
    The session stays open during the task for the live UI panel;
    the UI closes it (close_browser) once the task is done.
    """
    from urllib.parse import urlparse as _up
    if _up(url or "").scheme not in ("http", "https"):
        return {"error": "only http/https URLs can be opened"}
    if action not in ("open", "click", "type", "press-enter"):
        return {"error": f"unknown browser action {action!r}"}
    if action in ("click", "type", "press-enter") and not confirm:
        return {"error": "approval required: ask the user, then retry "
                         "with confirm=true"}
    if (_state["takeover"] or _disk_takeover()) and not headed:
        _record("paused", "agent action blocked during takeover")
        return {"error": "paused: you have taken over the browser. "
                         "Hand it back in the browser panel to resume."}
    _record("opening", f"{action} {url}")
    ready = readiness()
    if not ready["ready"]:
        _set(error=ready["hint"])
        _record("error", ready["detail"])
        log("browser", "open FAILED — " + ready["detail"]
            + " Fix: " + " && ".join(ready["fix"]))
        return {"error": ready["hint"]
                + "\nRelay these exact commands to the user in a "
                  "code block; do not answer from memory instead."}

    def job():
        page = _ensure(headed)
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        _record("open", url)
        if action == "click":
            page.click(selector, timeout=15000)
            page.wait_for_load_state("domcontentloaded")
            _record("click", selector)
        elif action == "type":
            page.fill(selector, value, timeout=15000)
            _record("type", selector)
        elif action == "press-enter":
            page.keyboard.press("Enter")
            page.wait_for_load_state("domcontentloaded")
            _record("press-enter", page.url)
        _settle(page)
        _capture(page)
        if screenshot:
            page.screenshot(path=screenshot)
        _refresh_page_info()
        return _snapshot(page)

    try:
        result = _submit(job)
        log("browser", f"{action} finished: {result.get('url', url)}"
                       f" — {result.get('title', '')}")
        return result
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "executable" in msg.lower() and "exist" in msg.lower():
            readiness(force=True)
            msg = CHROMIUM_HINT
        _set(error=msg)
        _record("error", msg)
        log("browser", f"{action} FAILED for {url}: {e}")
        return {"error": f"browser action failed: {msg}"}


def screenshot_png() -> bytes | None:
    """Current page as PNG bytes, or None if none captured yet.

    Serves the on-disk frame even if Playwright is missing in this
    process — the MCP process may have captured it with its own.
    """
    if not _state["active"]:
        # Browsing may be running in the MCP process; serve its
        # last saved frame.
        try:
            return _shot_file().read_bytes()
        except OSError as e:
            log("browser", f"no screenshot frame yet: {e}")
            return None

    def job():
        if _page is None:
            return None
        _refresh_page_info()
        data = _page.screenshot()
        try:
            _shot_file().write_bytes(data)
        except OSError as e:
            log("browser", f"screenshot save failed: {e}")
        return data

    try:
        return _submit(job, timeout=15)
    except Exception as e:  # noqa: BLE001 — placeholder + reason shown
        _set(screenshot_error=str(e))
        log("browser", f"screenshot failed: {e}")
        return None


def set_takeover(on: bool) -> dict:
    """Hand the browser to the user (headed) or take it back (headless),
    on the exact page currently showing — e.g. the sign-in page in
    the panel, so the user can log in themselves right there."""
    if not available():
        _set(error=INSTALL_HINT)
        return state()
    if on == _state["takeover"] and _state["active"] \
            and _valid_url(_current_url()):
        return state()
    _adopt_disk_state()
    target = _current_url()
    log("browser", f"{'takeover' if on else 'hand-back'} requested; "
                   f"current page: {target or '(none recorded)'}")
    if on:
        # Pause the agent process immediately, before the headed
        # window opens, so it cannot grab the profile back.
        _set(takeover=True)

    def job():
        _ensure(headed=on, resume_url=target)
        _set(takeover=on)
        _record("takeover" if on else "hand-back",
                _current_url() or target or "browser window")
        return None

    try:
        _submit(job, timeout=90)
    except Exception as e:  # noqa: BLE001
        _set(error=str(e), takeover=False)
        _record("error", f"takeover change failed: {e}")
    return state()


def close_browser(reason: str = "task done") -> dict:
    """Close the browser page/context and clear the panel state.

    Called by the UI when a command finishes: the browser tab does
    not linger after the work is done. The persistent profile
    (logins/session cookies) is kept, and last_url is remembered
    so follow-ups ("any comment on that?") can reopen the page.
    Never closes while the user has taken over — they may be
    mid-login in the headed window.
    """
    if _state["takeover"] or _disk_takeover():
        log("browser", "auto-close skipped: user has taken over")
        return state()
    prev_url = last_url()
    if _ctx is not None:
        try:
            _submit(_close_locked, timeout=20)
        except Exception as e:  # noqa: BLE001 — clear state anyway
            log("browser", f"auto-close failed: {e}")
    else:
        # Browsing ran in the MCP process: ask it to close.
        _request_release(timeout=10)
    try:
        _shot_file().unlink(missing_ok=True)
    except OSError:
        pass
    _set(active=False, headed=False, takeover=False, url="",
         title="", error="", screenshot_error="",
         last_url=prev_url)
    log("browser", f"browser closed ({reason}); profile/session kept"
                   + (f", last page {prev_url}" if prev_url else ""))
    return state()


def shutdown() -> None:
    """Close the session (tests / clean exit). Safe to call anytime."""
    if _worker is not None and _worker.is_alive() and _state["active"]:
        try:
            _submit(_close_locked, timeout=15)
        except Exception:  # noqa: BLE001
            pass
    _set(active=False, headed=False, takeover=False)


def login(url: str) -> dict:
    """Headed window so the user can sign in once; profile persists."""
    result = browse(url, headed=True)
    if "error" not in result:
        _set(takeover=True)
        _record("takeover", "sign-in window opened for you")
    return result
