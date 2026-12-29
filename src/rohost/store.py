"""Local store: memory, goals, schedules, runs. SQLite, stdlib only.

This is the part Copilot does not give you: a personal agent needs durable
memory of its user, goals it tracks, and work that runs while the user is away.
Everything lives on the user's own machine (~/.rohost by default).
"""
from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from .log import log


def home() -> Path:
    from .config import get
    p = Path(get("home", str(Path.home() / ".rohost")))
    p.mkdir(parents=True, exist_ok=True)
    return p


def _now() -> datetime:
    return datetime.now().astimezone()


SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY, text TEXT NOT NULL, tags TEXT DEFAULT '',
    created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, detail TEXT DEFAULT '',
    status TEXT DEFAULT 'active', created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, prompt TEXT NOT NULL,
    schedule TEXT NOT NULL, next_run TEXT NOT NULL,
    enabled INTEGER DEFAULT 1, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY, title TEXT, body TEXT DEFAULT '',
    read INTEGER DEFAULT 0, created TEXT);
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY, action TEXT, payload TEXT,
    status TEXT DEFAULT 'pending', created TEXT);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY, schedule_id INTEGER, started TEXT NOT NULL,
    finished TEXT, status TEXT NOT NULL, output TEXT DEFAULT '');
"""


class Store:
    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or (home() / "rohost.db")
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # -- memory ---------------------------------------------------------
    def remember(self, text: str, tags: str = "") -> int:
        cur = self.conn.execute(
            "INSERT INTO memories(text,tags,created) VALUES(?,?,?)",
            (text, tags, _now().isoformat()))
        self.conn.commit()
        self._mirror_memory(text)
        return cur.lastrowid

    def recall(self, query: str = "", limit: int = 20) -> list[dict]:
        if query:
            rows = self.conn.execute(
                "SELECT * FROM memories WHERE text LIKE ? OR tags LIKE ? "
                "ORDER BY id DESC LIMIT ?",
                (f"%{query}%", f"%{query}%", limit)).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM memories ORDER BY id DESC LIMIT ?",
                (limit,)).fetchall()
        return [dict(r) for r in rows]

    def runs_today(self) -> int:
        from datetime import date
        row = self.conn.execute(
            "SELECT COUNT(*) c FROM runs WHERE started LIKE ?",
            (date.today().isoformat() + "%",)).fetchone()
        return row["c"]

    def notification_add(self, title: str, body: str = "") -> int:
        cur = self.conn.execute(
            "INSERT INTO notifications(title,body,created) VALUES(?,?,?)",
            (title, body, _now().isoformat()))
        self.conn.commit()
        return cur.lastrowid

    def notification_list(self, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM notifications ORDER BY id DESC LIMIT ?",
            (limit,)).fetchall()
        return [dict(r) for r in rows]

    def approval_add(self, action: str, payload: dict) -> int:
        import json as _j
        cur = self.conn.execute(
            "INSERT INTO approvals(action,payload,created) VALUES(?,?,?)",
            (action, _j.dumps(payload), _now().isoformat()))
        self.conn.commit()
        log("approval", f"#{cur.lastrowid} created: {action} "
                        "(waiting for your decision)")
        return cur.lastrowid

    def approval_list(self, status: str = "pending") -> list[dict]:
        import json as _j
        rows = self.conn.execute(
            "SELECT * FROM approvals WHERE status=? ORDER BY id",
            (status,)).fetchall()
        return [{"id": r["id"], "action": r["action"],
                 "payload": _j.loads(r["payload"]), "status": r["status"]}
                for r in rows]

    def approval_decide(self, aid: int, approve: bool) -> dict | None:
        import json as _j
        row = self.conn.execute(
            "SELECT * FROM approvals WHERE id=? AND status='pending'",
            (aid,)).fetchone()
        if not row:
            log("approval", f"#{aid} decide ignored — not pending")
            return None
        self.conn.execute("UPDATE approvals SET status=? WHERE id=?",
                          ("approved" if approve else "denied", aid))
        self.conn.commit()
        log("approval", f"#{aid} {'approved' if approve else 'denied'}: "
                        f"{row['action']}")
        return {"id": aid, "action": row["action"],
                "payload": _j.loads(row["payload"]),
                "status": "approved" if approve else "denied"}

    def _mirror_memory(self, text: str = "") -> None:
        """Files are source of truth: append to MEMORY.md + daily note."""
        from .layout import daily_note, init_layout
        base = init_layout(home())
        if text:
            daily_note(text, base)
            mem = base / "MEMORY.md"
            content = mem.read_text()
            if text not in content:
                mem.write_text(content.rstrip() + f"\n- {text}\n")

    # -- goals ----------------------------------------------------------
    def goal_add(self, title: str, detail: str = "") -> int:
        cur = self.conn.execute(
            "INSERT INTO goals(title,detail,created) VALUES(?,?,?)",
            (title, detail, _now().isoformat()))
        self.conn.commit()
        return cur.lastrowid

    def goal_list(self, status: str = "active") -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM goals WHERE status=? ORDER BY id", (status,)).fetchall()
        return [dict(r) for r in rows]

    def goal_done(self, goal_id: int) -> bool:
        cur = self.conn.execute(
            "UPDATE goals SET status='done' WHERE id=?", (goal_id,))
        self.conn.commit()
        return cur.rowcount > 0

    # -- schedules ------------------------------------------------------
    def schedule_add(self, name: str, prompt: str, schedule: str) -> int:
        nxt = next_run(schedule)
        cur = self.conn.execute(
            "INSERT INTO schedules(name,prompt,schedule,next_run,created) "
            "VALUES(?,?,?,?,?)",
            (name, prompt, schedule, nxt.isoformat(), _now().isoformat()))
        self.conn.commit()
        return cur.lastrowid

    def schedule_list(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM schedules ORDER BY next_run").fetchall()
        return [dict(r) for r in rows]

    def due_schedules(self, at: datetime | None = None) -> list[dict]:
        at = at or _now()
        rows = self.conn.execute(
            "SELECT * FROM schedules WHERE enabled=1 AND next_run<=? "
            "ORDER BY next_run", (at.isoformat(),)).fetchall()
        return [dict(r) for r in rows]

    def schedule_advance(self, schedule_id: int, schedule: str) -> None:
        nxt = next_run(schedule)
        self.conn.execute("UPDATE schedules SET next_run=? WHERE id=?",
                          (nxt.isoformat(), schedule_id))
        self.conn.commit()

    # -- runs -----------------------------------------------------------
    def run_record(self, schedule_id, status: str, output: str = "") -> int:
        cur = self.conn.execute(
            "INSERT INTO runs(schedule_id,started,finished,status,output) "
            "VALUES(?,?,?,?,?)",
            (schedule_id, _now().isoformat(), _now().isoformat(), status, output))
        self.conn.commit()
        return cur.lastrowid


def next_run(schedule: str, after: datetime | None = None) -> datetime:
    """Schedules: 'daily HH:MM', 'every Nm|Nh', 'once YYYY-MM-DD HH:MM'."""
    after = after or _now()
    s = schedule.strip().lower()
    m = re.fullmatch(r"daily (\d{1,2}):(\d{2})", s)
    if m:
        cand = after.replace(hour=int(m.group(1)), minute=int(m.group(2)),
                             second=0, microsecond=0)
        return cand if cand > after else cand + timedelta(days=1)
    m = re.fullmatch(r"every (\d+)(m|h)", s)
    if m:
        delta = timedelta(minutes=int(m.group(1))) if m.group(2) == "m" \
            else timedelta(hours=int(m.group(1)))
        return after + delta
    m = re.fullmatch(r"once (\d{4}-\d{2}-\d{2}) (\d{1,2}:\d{2})", s)
    if m:
        return datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}").astimezone()
    raise ValueError(
        f"Unknown schedule {schedule!r}. Use 'daily HH:MM', 'every 30m', "
        "'every 6h', or 'once YYYY-MM-DD HH:MM'.")


