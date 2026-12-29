"""`rohost` CLI — talk to your agent, manage memory/goals/schedules, run the daemon."""
from __future__ import annotations

import argparse
import pathlib
import sys
import time

from . import __version__, copilot
from .approvals import execute_approved
from .layout import backup, goal_workspace, init_layout, person_add
from .log import log
from .mcp_server import serve
from .store import Store, home


def _context(store: Store):
    return store.recall(limit=30), store.goal_list()


def cmd_ask(store, args) -> int:
    memories, goals = _context(store)
    from .local_brain import brain, run_local
    if brain() == "local":
        code, out = run_local(" ".join(args.request), memories, goals,
                              dry_run=args.dry_run)
    else:
        if getattr(args, "fleet", False):
            import os; os.environ["ROHOST_FLEET"] = "1"
        request = " ".join(args.request)
        # Mentioned folders need approval before --add-dir (same
        # rule as the UI approval card; here the terminal asks).
        if not args.dry_run and sys.stdin.isatty():
            from .folders import approve_folder, unapproved_paths
            for path in unapproved_paths(request):
                answer = input(
                    f"Allow Rohost to read/write in {path}? [y/N] ")
                if answer.strip().lower() in ("y", "yes"):
                    approve_folder(path)
        code, out = copilot.run(request, memories, goals,
                                dry_run=args.dry_run)
    print(out)
    return code


def cmd_tick(store, args) -> int:
    """Run every due scheduled job through Copilot. Cron/systemd/daemon call this."""
    due = store.due_schedules()
    if not due:
        log("schedule", "tick — nothing due")
        return 0
    log("schedule", f"tick — {len(due)} job(s) due")
    memories, goals = _context(store)
    from .local_brain import brain, run_local
    import os as _os
    from .config import get as _cfg
    try:
        cap = int(_cfg("daily_run_cap", "50"))
    except ValueError:
        log("schedule", "daily_run_cap is not a number — using 50")
        cap = 50
    today = store.runs_today()
    for job in due:
        if today >= cap:
            log("schedule", f"daily run cap {cap} reached; "
                            f"skipping {job['name']}")
            continue
        today += 1
        runner = run_local if brain() == "local" else copilot.run
        log("schedule", f"job #{job['id']} '{job['name']}' started")
        try:
            code, out = runner(job["prompt"], memories, goals,
                               dry_run=args.dry_run)
        except Exception as e:  # one bad job must not kill daemon/rest
            code, out = 1, f"job failed: {e}"
            log("schedule", f"job #{job['id']} '{job['name']}' FAILED: {e}")
        status = "ok" if code == 0 else f"failed({code})"
        if not args.dry_run:
            store.run_record(job["id"], status, out[:4000])
            store.schedule_advance(job["id"], job["schedule"])
            if "NOTHING_TO_REPORT" not in out:
                from .notify import notify
                notify(store, f"Rohost: {job['name']} {status}", out[:1000])
            pending = store.approval_list()
            if pending:
                from .notify import notify
                notify(store, "Rohost needs your permission",
                       f"{len(pending)} approval(s) waiting — open Rohost UI "
                       "or run: rohost approvals")
        log("schedule", f"job #{job['id']} '{job['name']}' {status}")
        print(f"[{job['name']}] {status}\n{out}\n")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="rohost", description="Rohost — "
                                "open-source personal agent on Copilot")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="create ~/.rohost and show next steps")
    sub.add_parser("doctor", help="check Copilot, Node, browser, MCP, ports — with fix commands")
    sub.add_parser("login", help="link Copilot (only sign-in; Rohost has no own login)")
    su = sub.add_parser("setup", help="one-command setup: init + proactive + service")
    su.add_argument("--role", choices=["developer","pm","support","qa","hr","sales"])

    a = sub.add_parser("ask", help="ask your agent to do something")
    a.add_argument("request", nargs="+")
    a.add_argument("--dry-run", action="store_true")
    a.add_argument("--fleet", action="store_true", help="Copilot fleet: parallel sub-agents")
    dg = sub.add_parser("delegate", help="run tasks in parallel sub-agents, then synthesise")
    dg.add_argument("tasks", nargs="+")
    pj = sub.add_parser("project", help="long-running big task (checkpointed, resumable)")
    pj.add_argument("task", nargs="+")

    r = sub.add_parser("remember", help="save a durable fact")
    r.add_argument("text", nargs="+")
    r.add_argument("--tags", default="")

    rc = sub.add_parser("recall", help="search memory")
    rc.add_argument("query", nargs="*", default=[])

    g = sub.add_parser("goal", help="track goals")
    gsub = g.add_subparsers(dest="gcmd", required=True)
    ga = gsub.add_parser("add"); ga.add_argument("title", nargs="+")
    ga.add_argument("--detail", default="")
    gsub.add_parser("list")
    gd = gsub.add_parser("done"); gd.add_argument("id", type=int)

    s = sub.add_parser("schedule", help="scheduled agent work")
    ssub = s.add_subparsers(dest="scmd", required=True)
    sa = ssub.add_parser("add")
    sa.add_argument("name"); sa.add_argument("schedule")
    sa.add_argument("prompt", nargs="+")
    ssub.add_parser("list")

    t = sub.add_parser("tick", help="run due scheduled jobs once")
    t.add_argument("--dry-run", action="store_true")

    d = sub.add_parser("daemon", help="keep ticking (Ctrl-C to stop)")
    d.add_argument("--interval", type=int, default=60)

    sub.add_parser("mcp", help="serve MCP over stdio (for Copilot/VS Code)")
    sub.add_parser("backup", help="git-commit the home directory (memory history)")
    pp = sub.add_parser("people", help="remember a person")
    pp.add_argument("name", nargs="+")
    pp.add_argument("--note", default="")
    br = sub.add_parser("browse", help="open a URL in Rohost's browser profile")
    br.add_argument("url")
    bl = sub.add_parser("browser-login", help="headed login; profile persists")
    bl.add_argument("url")
    sub.add_parser("app", help="desktop application window")
    ui = sub.add_parser("ui", help="local web chat UI (127.0.0.1 only)")
    ui.add_argument("--port", type=int, default=8765)
    ap = sub.add_parser("approvals", help="pending approval cards")
    ap.add_argument("decision", nargs="?", choices=["approve", "deny"])
    ap.add_argument("id", nargs="?", type=int)
    cn = sub.add_parser("connectors", help="MCP connectors Copilot can use")
    cn.add_argument("preset", nargs="?", help="preset to add: github/filesystem/fetch/memory")
    cf = sub.add_parser("config", help="show/set settings (home folder, caps, webhook)")
    cf.add_argument("key", nargs="?"); cf.add_argument("value", nargs="?")
    vt = sub.add_parser("vault", help="OS-keychain credential store")
    vt.add_argument("action", choices=["set", "delete", "check"])
    vt.add_argument("name", nargs="?")
    sub.add_parser("skills", help="built-in skills + persona files")
    sub.add_parser("proactive", help="enable background check-ins 9/14/19h")
    sub.add_parser("notify", help="recent notifications")
    sub.add_parser("install-service",
                   help="install systemd user service (daemon auto-start)")

    args = p.parse_args(argv)
    # Repair/inspection commands must work even if the home/DB is
    # broken, so they don't construct Store first.
    store = None
    if args.cmd not in ("doctor", "config", "skills", "vault",
                        "connectors", "login", "install-service"):
        try:
            store = Store()
        except Exception as e:
            print(f"Rohost home/database problem: {e}\n"
                  "Run `rohost doctor`, or point home elsewhere: "
                  "rohost config home <path>")
            return 1

    if args.cmd == "init":
        init_layout()
        print(f"Home: {home()}\nMemory: {home()/'MEMORY.md'}\n"
              f"Layout: IDENTITY/USER/SOUL/AGENTS/MEMORY.md, memory/ daily "
              f"notes + people/groups, workspace/goals/\n\n"
              "Next:\n  npm install -g @github/copilot && copilot login\n"
              "  rohost remember \"My name is ...\"\n"
              "  rohost ask \"plan my morning\"")
        return 0
    if args.cmd == "login":
        import shutil, subprocess
        if not shutil.which("copilot"):
            print(copilot.INSTALL_HINT); return 1
        print("Signing in to Copilot — your corporate license "
              "account. Memory/storage stay local; Copilot is the brain.")
        try:
            return subprocess.run(["copilot", "login"]).returncode
        except OSError as e:
            print(f"Could not start Copilot login: {e}")
            return 1
    if args.cmd == "doctor":
        from .doctor import run_doctor
        return run_doctor()
    if args.cmd == "ask":
        return cmd_ask(store, args)
    if args.cmd == "remember":
        print("remembered #" + str(store.remember(" ".join(args.text), args.tags)))
        return 0
    if args.cmd == "recall":
        rows = store.recall(" ".join(args.query))
        for m in rows:
            print(f"#{m['id']} {m['text']}")
        if not rows:
            print("Nothing remembered yet." if not args.query
                  else "No memories match that.")
        return 0
    if args.cmd == "goal":
        if args.gcmd == "add":
            title = " ".join(args.title)
            gid = store.goal_add(title, args.detail)
            ws = goal_workspace(title, args.detail)
            print(f"goal #{gid} workspace {ws}")
        elif args.gcmd == "list":
            if not store.goal_list():
                print("No active goals. Add one: rohost goal add <title>")
            for g_ in store.goal_list():
                print(f"#{g_['id']} {g_['title']}" +
                      (f" — {g_['detail']}" if g_["detail"] else ""))
        elif args.gcmd == "done":
            ok = store.goal_done(args.id)
            print("done" if ok else "no such active goal")
            return 0 if ok else 1
        return 0
    if args.cmd == "schedule":
        if args.scmd == "add":
            sid = store.schedule_add(args.name, " ".join(args.prompt), args.schedule)
            print(f"scheduled #{sid}")
        else:
            if not store.schedule_list():
                print("Nothing scheduled yet.")
            for j in store.schedule_list():
                print(f"#{j['id']} {j['name']} [{j['schedule']}] "
                      f"next {j['next_run'][:16]} — {j['prompt']}")
        return 0
    if args.cmd == "tick":
        return cmd_tick(store, args)
    if args.cmd == "daemon":
        interval = max(5, args.interval)
        log("daemon", f"running (tick every {interval}s); "
                      "Ctrl-C to stop")
        try:
            while True:
                try:
                    cmd_tick(store, argparse.Namespace(dry_run=False))
                except Exception as e:  # daemon must survive a bad tick
                    log("daemon", f"tick error (continuing): {e}")
                time.sleep(interval)
        except KeyboardInterrupt:
            return 0
    if args.cmd == "mcp":
        serve(store)
        return 0
    if args.cmd == "backup":
        out = backup()
        print(out)
        return 1 if out.startswith("backup failed") else 0
    if args.cmd in ("browse", "browser-login"):
        from .browser import browse
        import json as _json
        result = browse(args.url, headed=args.cmd == "browser-login")
        print(_json.dumps(result, indent=2)[:4000])
        return 1 if "error" in result else 0
    if args.cmd == "app":
        from .app import run_app
        return run_app()
    if args.cmd == "ui":
        from .nodeui import run_ui
        return run_ui(port=args.port)
    if args.cmd == "approvals":
        if args.decision and not args.id:
            print("Usage: rohost approvals approve|deny <id>")
            return 2
        if args.decision and args.id:
            d = store.approval_decide(args.id, args.decision == "approve")
            if d is None:
                print(f"No pending approval #{args.id}.")
                return 1
            print(f"#{d['id']} {d['status']}: {d['action']}")
            if d and d["status"] == "approved":
                a = d["payload"]
                if a.get("_waiting"):
                    print("Approved — the waiting Rohost run will "
                          "execute it and continue.")
                elif (handled := execute_approved(store, d)) is not None:
                    print(handled)
                elif store.approval_claim(args.id):
                    from .browser import browse
                    result = browse(
                        a.get("url", ""), action=a.get("action", "click"),
                        selector=a.get("selector", ""),
                        value=a.get("value", ""), confirm=True)
                    store.approval_finish(args.id,
                                          ok="error" not in result)
                    print(result)
        else:
            rows = store.approval_list()
            for a in rows:
                p = a["payload"] or {}
                print(f"#{a['id']} {a['action']} "
                      f"{p.get('description') or p.get('url') or ''}")
            if not rows:
                print("Nothing waiting for your permission.")
        return 0
    if args.cmd == "setup":
        from .proactive import enable
        init_layout(home())
        enable(store)
        if getattr(args, "role", None):
            from .profiles import apply_profile
            apply_profile(store, home(), args.role)
            print(f"Configured for role: {args.role}")
        import os, shutil
        linked = bool(os.environ.get("COPILOT_GITHUB_TOKEN")) or \
            (pathlib.Path.home() / ".copilot").exists()
        print("Rohost ready. No Rohost login — it runs on this machine/VM.")
        print("Copilot linked." if linked else
              "Link Copilot once: rohost login  "
              "(or set COPILOT_GITHUB_TOKEN on a headless VM)")
        import platform as _pf
        if _pf.system() == "Windows":
            print("Background: keep `rohost daemon` running, or add it "
                  "to Windows Task Scheduler.")
        else:
            print("Background: rohost install-service, then "
                  "systemctl --user enable --now rohost")
        print("Chat UI: rohost ui")
        return 0
    if args.cmd == "connectors":
        from .connectors import PRESETS, connect, servers
        if args.preset:
            if args.preset not in PRESETS:
                print(f"unknown preset; choose: {', '.join(PRESETS)}")
                return 2
            if not connect(args.preset):
                print("Could not update mcp-config.json (see log); "
                      "it was left untouched.")
                return 1
            print("connected")
        print("MCP connectors available to Rohost via Copilot:")
        for name in servers() or {}:
            print(f"  - {name}")
        if not servers():
            print("  (none yet — add one: rohost connectors github)")
        return 0
    if args.cmd == "delegate":
        from concurrent.futures import ThreadPoolExecutor
        memories, goals = _context(store)
        def one(task):
            return task, copilot.run(task, memories, goals)
        with ThreadPoolExecutor(max_workers=min(4, len(args.tasks))) as ex:
            results = list(ex.map(one, args.tasks))
        for task, (code, out) in results:
            print(f"[{task}] {out}\n")
        joined = "\n\n".join(f"Task: {t}\nResult: {o}" for t, (_, o) in results)
        code, out = copilot.run(
            "Synthesise these sub-agent results into one short report:\n" + joined,
            memories, goals)
        print("=== Synthesis ===\n" + out)
        return code
    if args.cmd == "project":
        from .projects import start_project
        info = start_project(store, home(), " ".join(args.task))
        print(f"Project started: {info['slug']}")
        print(f"Plan: {info['plan']}")
        print("Works in checkpointed sessions every 30m, notifies at "
              "milestones, asks approval before push/PR.")
        return 0
    if args.cmd == "config":
        from .config import CONFIG_PATH, load, set_value
        if args.key and args.value is not None:
            try:
                set_value(args.key, args.value)
            except ValueError as e:
                print(e)
                return 2
            print(f"{args.key} = {args.value}  (saved to {CONFIG_PATH})")
        elif args.key:
            print(f"{args.key} = {load().get(args.key, '(not set)')}")
        else:
            print(f"settings file: {CONFIG_PATH}")
            from .config import get as _get
            print(f"home = {_get('home', '(default ~/.rohost)')}")
            for k, v in sorted(load().items()):
                print(f"{k} = {v}")
            print("set: rohost config home <path> | daily_run_cap <n> | "
                  "quiet_hours 22-7 | notify_webhook <url> | role <role> | "
                  "model auto | effort low")
        return 0
    if args.cmd == "vault":
        if not args.name:
            print("Usage: rohost vault set|check|delete <name>")
            return 2
        from .vault import vault_delete, vault_get, vault_set
        if args.action == "set":
            import getpass
            secret = getpass.getpass(f"Secret for {args.name} (hidden): ")
            ok = vault_set(args.name, secret)
            print("saved to OS keychain" if ok else
                  "no OS keychain available — install rohost[vault]; "
                  "refusing plain-text storage")
            return 0 if ok else 1
        if args.action == "delete":
            ok = vault_delete(args.name)
            print("deleted" if ok else "not found")
            return 0 if ok else 1
        present = bool(vault_get(args.name))
        print("present" if present else "absent")
        return 0 if present else 1
    if args.cmd == "skills":
        from .skills import builtin_skills, persona_files
        init_layout()
        print("Built-in skills (playbooks Copilot loads on demand):")
        for s in builtin_skills():
            print(f"  {s['name']:<18} {s['description']}")
        print("\nPersona & memory files (edit them — Rohost reads them "
              "on every work run and never overwrites your edits):")
        for p in persona_files():
            print(f"  {p['path']}\n{'':<4}{p['description']}")
        return 0
    if args.cmd == "proactive":
        from .proactive import enable
        ids = enable(store)
        print(f"proactive check-ins on ({len(ids)} new schedules); "
              "daemon will run them and notify you")
        return 0
    if args.cmd == "notify":
        if not store.notification_list():
            print("No notifications yet.")
        for n in store.notification_list():
            print(f"[{n['created']}] {n['title']}\n{n['body']}\n")
        return 0
    if args.cmd == "install-service":
        import platform as _pf
        if _pf.system() != "Linux":
            print("install-service is for Linux (systemd). On this "
                  "system, run `rohost daemon` at login instead "
                  "(Windows Task Scheduler / macOS LaunchAgent).")
            return 1
        import shutil, sys
        unit_dir = pathlib.Path.home() / ".config/systemd/user"
        unit_dir.mkdir(parents=True, exist_ok=True)
        exe = shutil.which("rohost") or f"{sys.executable} -m rohost"
        (unit_dir / "rohost.service").write_text(
            "[Unit]\nDescription=Rohost personal agent daemon\n"
            "After=network-online.target\n\n[Service]\n"
            f"ExecStart={exe} daemon\nRestart=always\nRestartSec=10\n\n"
            "[Install]\nWantedBy=default.target\n", encoding="utf-8")
        print("installed ~/.config/systemd/user/rohost.service")
        print("enable: systemctl --user enable --now rohost")
        print("survive logout: loginctl enable-linger $USER")
        return 0
    if args.cmd == "people":
        print(person_add(" ".join(args.name), args.note))
        return 0
    return 2


def _main_safe(argv=None) -> int:
    try:
        return main(argv)
    except (ValueError, KeyError) as e:
        print(f"Error: {e}")
        return 2
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(_main_safe())
