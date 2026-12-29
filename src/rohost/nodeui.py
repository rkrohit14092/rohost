"""`rohost ui` launcher: Python backend + Node frontend together.

The frontend is a zero-dependency Node app in ``ui/`` (static files +
an /api proxy with SSE pass-through); all agent logic stays in the
Python backend on the next port. If Node or the ui/ folder is
missing, this falls back to the built-in Python UI with a clear log
line, so `rohost ui` always works.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path

from .buildinfo import version_stamp
from .log import log


def find_ui_dir() -> Path | None:
    """Locate ui/server.mjs: env override, repo checkout, then cwd."""
    candidates = []
    env = os.environ.get("ROHOST_UI_DIR")
    if env:
        candidates.append(Path(env).expanduser())
    candidates += [p / "ui" for p in Path(__file__).resolve().parents]
    candidates.append(Path.cwd() / "ui")
    for cand in candidates:
        if (cand / "server.mjs").is_file():
            return cand
    return None


def _free_backend_port(host: str, start: int) -> int | None:
    """First port >= start with nothing listening (or a Rohost backend
    we can reuse, returned as-is)."""
    from .webui import probe_existing_server
    for port in range(start, start + 6):
        existing = probe_existing_server(host, port)
        if existing is None or existing.get("app") == "rohost":
            return port
    return None


def run_ui(host: str = "127.0.0.1", port: int = 8765) -> int:
    from .webui import probe_existing_server, serve_ui

    url = f"http://{host}:{port}"
    existing = probe_existing_server(host, port)
    if existing is not None and existing.get("app") == "rohost":
        log("server", f"WARNING: Rohost is already running at {url} "
                      f"({existing.get('stamp') or 'unknown build'}) — "
                      "probably an older `rohost ui` still open in "
                      "another terminal.")
        log("server", f"This terminal's build is {version_stamp()}, "
                      "but it will NOT take over the port, so your "
                      "browser will keep showing the already-running "
                      "server.")
        log("server", "To load the new build: stop the old server "
                      "(Ctrl-C in its terminal), then run `rohost ui` "
                      f"again — or run this one elsewhere: "
                      f"`rohost ui --port {port + 2}`.")
        return 0
    if existing is not None:
        log("server", f"ERROR: port {port} is already used by another "
                      f"program (not Rohost). Close it, or run "
                      f"`rohost ui --port {port + 2}`.")
        return 1

    node = shutil.which("node")
    ui_dir = find_ui_dir()
    if not node or ui_dir is None:
        why = ("Node.js not found on PATH" if not node
               else "ui/ folder not found next to the Rohost code")
        log("server", f"{why} — falling back to the built-in Python "
                      "UI. Install Node 18+ and run from the Rohost "
                      "repo for the Node UI.")
        return serve_ui(host=host, port=port)

    backend_port = _free_backend_port(host, port + 1)
    if backend_port is None:
        log("server", f"ERROR: ports {port + 1}-{port + 6} are all "
                      "busy; cannot start the Python backend.")
        return 1
    backend_url = f"http://{host}:{backend_port}"
    already = probe_existing_server(host, backend_port)
    if already is not None and already.get("app") == "rohost":
        log("server", f"reusing Rohost backend already on {backend_url} "
                      f"({already.get('stamp') or 'unknown build'})")
    else:
        thread = threading.Thread(
            target=serve_ui, kwargs={"host": host, "port": backend_port},
            daemon=True, name="rohost-backend")
        thread.start()
        for _ in range(50):  # wait up to ~5s for the backend to answer
            probe = probe_existing_server(host, backend_port, timeout=0.3)
            if probe is not None and probe.get("app") == "rohost":
                break
            time.sleep(0.1)
        else:
            log("server", "ERROR: Python backend did not come up on "
                          f"{backend_url}; not starting the Node UI.")
            return 1

    _tail_mcp_log()
    env = {**os.environ, "PORT": str(port), "HOST": host,
           "ROHOST_BACKEND": backend_url}
    log("server", f"Rohost {version_stamp()} UI: {url} "
                  "(Node frontend + Python backend, Ctrl-C to stop)")
    try:
        proc = subprocess.Popen([node, str(ui_dir / "server.mjs")],
                                cwd=str(ui_dir), env=env)
    except OSError as e:
        log("server", f"could not start Node UI ({e}) — falling back "
                      "to the built-in Python UI.")
        return serve_ui(host=host, port=port)
    def stop_node(*_args):
        # Ctrl-C / SIGTERM on the launcher must not orphan the Node UI
        # (an orphan holding the port is the stale-UI trap).
        if proc.poll() is None:
            proc.terminate()

    old_term = signal.signal(signal.SIGTERM, stop_node)
    try:
        return proc.wait()
    except KeyboardInterrupt:
        log("server", "stopping Node UI…")
        stop_node()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        return 0
    finally:
        signal.signal(signal.SIGTERM, old_term)


def _tail_mcp_log() -> None:
    """Print MCP tool logs (browser calls) in this terminal.

    Copilot captures the MCP server's stderr, so browser_open logs
    would otherwise be invisible; the server mirrors them to
    <home>/rohost.log and we tail that file here.
    """
    def run():
        try:
            from .store import home
            path = home() / "rohost.log"
            path.touch(exist_ok=True)
            with open(path, encoding="utf-8", errors="replace") as fh:
                fh.seek(0, 2)  # only new lines
                while True:
                    line = fh.readline()
                    if line:
                        print(line.rstrip(), flush=True)
                    else:
                        time.sleep(0.3)
        except Exception:  # noqa: BLE001 — log tail must never break UI
            pass
    threading.Thread(target=run, daemon=True,
                     name="rohost-log-tail").start()
