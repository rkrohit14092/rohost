"""Local store: memory, goals, schedules, runs. SQLite, stdlib only.

This is the part Copilot does not give you: a personal agent needs durable
memory of its user, goals it tracks, and work that runs while the user is away.
Everything lives on the user's own machine (~/.rohost by default).
"""
from __future__ import annotations

import os
import re
import sqlite3
import uuid
import threading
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
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL DEFAULT 'New chat',
    created TEXT NOT NULL, updated TEXT NOT NULL,
    copilot_session TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    role TEXT NOT NULL, text TEXT NOT NULL, created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS messages_conversation
    ON messages(conversation_id, id);
CREATE TABLE IF NOT EXISTS signin_requests (
    id INTEGER PRIMARY KEY, site TEXT NOT NULL, url TEXT NOT NULL,
    title TEXT DEFAULT '', status TEXT DEFAULT 'pending',
    created TEXT NOT NULL);
"""


class Store:
    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or (home() / "rohost.db")
        # Plain-file transcripts live beside the database, i.e. in the
        # Rohost home (chats/<id>.md) for the default location.
        self.base = Path(self.db_path).parent
        self._chat_lock = threading.RLock()
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False,
                                    timeout=30)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        # Migration for databases created before session reuse.
        cols = [r[1] for r in self.conn.execute(
            "PRAGMA table_info(conversations)")]
        if "copilot_session" not in cols:
            self.conn.execute(
                "ALTER TABLE conversations ADD COLUMN "
                "copilot_session TEXT NOT NULL DEFAULT ''")
        self.conn.commit()

    def __getattribute__(self, name):
        # One shared connection + ThreadingHTTPServer: serialise every
        # public method so concurrent polls/writes cannot corrupt or
        # lose data (InterfaceError / dropped memories).
        attr = super().__getattribute__(name)
        if name.startswith("_") or name not in vars(type(self)):
            return attr
        lock = super().__getattribute__("_lock")
        def wrapped(*a, **kw):
            with lock:
                return attr(*a, **kw)
        return wrapped

    def expire_stale(self) -> int:
        """Startup sweep: approvals/sign-ins left pending by a previous
        process have no waiter — expire them instead of lying."""
        n = 0
        for table in ("approvals", "signin_requests"):
            cur = self.conn.execute(
                f"UPDATE {table} SET status='expired' "
                "WHERE status IN ('pending','executing','approved')")
            n += cur.rowcount
        self.conn.commit()
        if n:
            log("store", f"expired {n} stale approval/sign-in card(s) "
                         "from a previous run")
        return n

    def notifications_mark_read(self) -> int:
        cur = self.conn.execute("UPDATE notifications SET read=1 WHERE read=0")
        self.conn.commit()
        return cur.rowcount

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
                "SELECT * FROM memories WHERE text LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\' "
                "ORDER BY id DESC LIMIT ?",
                (f"%{query.replace(chr(92), chr(92)*2).replace('%', chr(92)+'%').replace('_', chr(92)+'_')}%",
                 f"%{query.replace(chr(92), chr(92)*2).replace('%', chr(92)+'%').replace('_', chr(92)+'_')}%",
                 limit)).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM memories ORDER BY id DESC LIMIT ?",
                (limit,)).fetchall()
        return [dict(r) for r in rows]

    # -- chat history ---------------------------------------------------
    # Conversations and messages are durable: SQLite for the UI, plus a
    # plain Markdown transcript at chats/<id>.md in the Rohost home so
    # history survives restarts and can be read/backed up as a file.
    def _transcript_path(self, conversation_id: int) -> Path:
        return self.base / "chats" / f"{int(conversation_id)}.md"

    def _write_transcript(self, conversation_id: int) -> None:
        chat = self._conversation_row(conversation_id)
        if chat is None:
            return
        lines = [f"# {chat['title']}", "",
                 f"- Conversation: {chat['id']}",
                 f"- Created: {chat['created']}",
                 f"- Updated: {chat['updated']}", ""]
        for m in self._message_rows(conversation_id):
            who = "You" if m["role"] == "user" else "Rohost"
            lines += [f"## {who} — {m['created']}", "", m["text"], ""]
        path = self._transcript_path(conversation_id)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join(lines), encoding="utf-8")
        except OSError as e:  # SQLite copy is already saved; never lose it
            log("chat", f"transcript write failed for #{conversation_id}: {e}")

    def _conversation_row(self, conversation_id) -> dict | None:
        try:
            cid = int(conversation_id)
        except (TypeError, ValueError):
            return None
        row = self.conn.execute(
            "SELECT c.*, COUNT(m.id) AS message_count FROM conversations c "
            "LEFT JOIN messages m ON m.conversation_id = c.id "
            "WHERE c.id=? GROUP BY c.id", (cid,)).fetchone()
        if row is None:
            return None
        chat = dict(row)
        chat.pop("copilot_session", None)  # internal, not for the UI
        return chat

    def conversation_session(self, conversation_id) -> str | None:
        """The Copilot session pinned to this conversation.

        Generated once and stored, then passed as --session-id on
        every message: the first run creates that session, later runs
        resume it instead of cold-starting."""
        with self._chat_lock:
            try:
                cid = int(conversation_id)
            except (TypeError, ValueError):
                return None
            row = self.conn.execute(
                "SELECT copilot_session FROM conversations WHERE id=?",
                (cid,)).fetchone()
            if row is None:
                return None
            if row[0]:
                return row[0]
            session_id = str(uuid.uuid4())
            self.conn.execute(
                "UPDATE conversations SET copilot_session=? WHERE id=?",
                (session_id, cid))
            self.conn.commit()
            return session_id

    def conversation_set_session(self, conversation_id,
                                 session_id: str) -> None:
        """Re-pin only when Copilot reports a different session id
        (e.g. it created the session itself, or a rejected pin was
        retried fresh) — later messages then resume that one."""
        if not session_id:
            return
        with self._chat_lock:
            cid = int(conversation_id)
            row = self.conn.execute(
                "SELECT copilot_session FROM conversations WHERE id=?",
                (cid,)).fetchone()
            if row is None or row[0] == str(session_id):
                return
            self.conn.execute(
                "UPDATE conversations SET copilot_session=? WHERE id=?",
                (str(session_id), cid))
            self.conn.commit()
            log("chat", f"conversation #{cid} Copilot session "
                        f"{(row[0] or 'none')[:8]} -> "
                        f"{str(session_id)[:8]} (reported by Copilot)")

    def _message_rows(self, conversation_id: int) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, conversation_id, role, text, created FROM messages "
            "WHERE conversation_id=? ORDER BY id",
            (int(conversation_id),)).fetchall()
        return [dict(r) for r in rows]

    def conversation_create(self, title: str = "New chat") -> dict:
        with self._chat_lock:
            now = _now().isoformat()
            # One Copilot session per chat, pinned at creation: every
            # message in this chat resumes it, a new chat gets its
            # own, reopening this chat resumes this one.
            session_id = str(uuid.uuid4())
            cur = self.conn.execute(
                "INSERT INTO conversations(title,created,updated,"
                "copilot_session) VALUES(?,?,?,?)",
                (title or "New chat", now, now, session_id))
            self.conn.commit()
            chat = self._conversation_row(cur.lastrowid)
            self._write_transcript(chat["id"])
            log("chat", f"conversation #{chat['id']} created "
                        f"(Copilot session {session_id[:8]})")
            return chat

    def conversation_list(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT c.*, COUNT(m.id) AS message_count FROM conversations c "
            "LEFT JOIN messages m ON m.conversation_id = c.id "
            "GROUP BY c.id ORDER BY c.updated DESC, c.id DESC LIMIT ?",
            (int(limit),)).fetchall()
        chats = []
        for r in rows:
            chat = dict(r)
            chat.pop("copilot_session", None)
            chats.append(chat)
        return chats

    def conversation_get(self, conversation_id) -> dict | None:
        chat = self._conversation_row(conversation_id)
        if chat is None:
            return None
        chat["messages"] = self._message_rows(chat["id"])
        return chat

    def conversation_add_message(self, conversation_id, role: str,
                                 text: str) -> dict | None:
        """Save one message; returns it, or None if no such conversation."""
        role = "user" if role in ("user", "me") else "assistant"
        text = "" if text is None else str(text)
        with self._chat_lock:
            chat = self._conversation_row(conversation_id)
            if chat is None:
                return None
            now = _now().isoformat()
            cur = self.conn.execute(
                "INSERT INTO messages(conversation_id,role,text,created) "
                "VALUES(?,?,?,?)", (chat["id"], role, text, now))
            title = chat["title"]
            if role == "user" and title == "New chat" and text.strip():
                title = " ".join(text.split())[:60]
            self.conn.execute(
                "UPDATE conversations SET title=?, updated=? WHERE id=?",
                (title, now, chat["id"]))
            self.conn.commit()
            self._write_transcript(chat["id"])
            log("chat", f"saved {role} message in conversation "
                        f"#{chat['id']} ({len(text)} chars)")
            return {"id": cur.lastrowid, "conversation_id": chat["id"],
                    "role": role, "text": text, "created": now,
                    "title": title}

    def conversation_delete(self, conversation_id) -> bool:
        with self._chat_lock:
            chat = self._conversation_row(conversation_id)
            if chat is None:
                return False
            self.conn.execute("DELETE FROM messages WHERE conversation_id=?",
                              (chat["id"],))
            self.conn.execute("DELETE FROM conversations WHERE id=?",
                              (chat["id"],))
            self.conn.commit()
            try:
                self._transcript_path(chat["id"]).unlink(missing_ok=True)
            except OSError as e:
                log("chat", f"transcript delete failed for "
                            f"#{chat['id']}: {e}")
            log("chat", f"conversation #{chat['id']} deleted "
                        f"({chat['message_count']} messages)")
            return True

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
        out = []
        for r in rows:
            try:
                payload = _j.loads(r["payload"] or "{}")
            except Exception:
                payload = {}
            out.append({"id": r["id"], "action": r["action"],
                        "payload": payload if isinstance(payload, dict) else {},
                        "status": r["status"]})
        return out

    def approval_status(self, aid: int) -> str | None:
        """Current status of one approval (fresh read: the decision
        is usually made by another process, the UI server)."""
        row = self.conn.execute(
            "SELECT status FROM approvals WHERE id=?", (aid,)).fetchone()
        return row["status"] if row else None

    def approval_claim(self, aid: int) -> bool:
        """Atomically claim an approved approval for execution, so
        exactly one waiter (MCP call or UI) runs the action."""
        cur = self.conn.execute(
            "UPDATE approvals SET status='executing' "
            "WHERE id=? AND status='approved'", (aid,))
        self.conn.commit()
        return cur.rowcount > 0

    def approval_finish(self, aid: int, ok: bool = True) -> None:
        self.conn.execute(
            "UPDATE approvals SET status=? WHERE id=? AND status='executing'",
            ("done" if ok else "failed", aid))
        self.conn.commit()

    def approval_expire(self, aid: int) -> bool:
        cur = self.conn.execute(
            "UPDATE approvals SET status='expired' "
            "WHERE id=? AND status='pending'", (aid,))
        self.conn.commit()
        return cur.rowcount > 0

    def approval_decide(self, aid: int, approve: bool) -> dict | None:
        import json as _j
        row = self.conn.execute(
            "SELECT * FROM approvals WHERE id=? AND status='pending'",
            (aid,)).fetchone()
        if not row:
            log("approval", f"#{aid} decide ignored — not pending")
            return None
        cur = self.conn.execute(
            "UPDATE approvals SET status=? WHERE id=? AND status='pending'",
            ("approved" if approve else "denied", aid))
        self.conn.commit()
        if cur.rowcount == 0:
            log("approval", f"#{aid} decide lost race — already decided")
            return None
        log("approval", f"#{aid} {'approved' if approve else 'denied'}: "
                        f"{row['action']}")
        return {"id": aid, "action": row["action"],
                "payload": _j.loads(row["payload"]),
                "status": "approved" if approve else "denied"}

    # -- secure sign-in requests ---------------------------------------
    # A row exists only while Rohost waits for the user to fill the
    # credential card in the UI. It NEVER holds a username/password:
    # the password goes straight from the card POST into the OS
    # keychain (see signins.py), so nothing secret lands in SQLite,
    # chat history, or logs.
    def signin_request_add(self, site: str, url: str,
                           title: str = "") -> int:
        cur = self.conn.execute(
            "INSERT INTO signin_requests(site,url,title,created) "
            "VALUES(?,?,?,?)", (site, url, title, _now().isoformat()))
        self.conn.commit()
        log("signin", f"#{cur.lastrowid} credential card shown for {site}")
        return cur.lastrowid

    def signin_request_list(self, status: str = "pending") -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM signin_requests WHERE status=? ORDER BY id",
            (status,)).fetchall()
        return [dict(r) for r in rows]

    def signin_request_get(self, rid: int) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM signin_requests WHERE id=?", (rid,)).fetchone()
        return dict(row) if row else None

    def signin_request_status(self, rid: int) -> str | None:
        row = self.conn.execute(
            "SELECT status FROM signin_requests WHERE id=?",
            (rid,)).fetchone()
        return row["status"] if row else None

    def signin_request_set(self, rid: int, status: str,
                           only_from: str | None = None) -> bool:
        if only_from:
            cur = self.conn.execute(
                "UPDATE signin_requests SET status=? "
                "WHERE id=? AND status=?", (status, rid, only_from))
        else:
            cur = self.conn.execute(
                "UPDATE signin_requests SET status=? WHERE id=?",
                (status, rid))
        self.conn.commit()
        return cur.rowcount > 0

    def _mirror_memory(self, text: str = "") -> None:
        """Files are source of truth: append to MEMORY.md + daily note."""
        from .layout import daily_note, init_layout
        base = init_layout(home())
        if text:
            daily_note(text, base)
            mem = base / "MEMORY.md"
            content = mem.read_text(encoding="utf-8", errors="replace")
            if text not in content:
                mem.write_text(content.rstrip() + f"\n- {text}\n", encoding="utf-8")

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
            "UPDATE goals SET status='done' WHERE id=? AND status='active'", (goal_id,))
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
        try:
            nxt = next_run(schedule)
        except ValueError:
            # Legacy past 'once' / every-0 job: disable, never refire.
            self.conn.execute(
                "UPDATE schedules SET enabled=0 WHERE id=?", (schedule_id,))
            self.conn.commit()
            return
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
    if m and (int(m.group(1)) > 23 or int(m.group(2)) > 59):
        raise ValueError(f"Invalid time in schedule {schedule!r} (use HH:MM, 24h).")
    if m:
        cand = after.replace(hour=int(m.group(1)), minute=int(m.group(2)),
                             second=0, microsecond=0)
        return cand if cand > after else cand + timedelta(days=1)
    m = re.fullmatch(r"every (\d+)(m|h)", s)
    if m:
        if int(m.group(1)) < 1:
            raise ValueError("Interval must be at least 1 (e.g. 'every 30m').")
        delta = timedelta(minutes=int(m.group(1))) if m.group(2) == "m" \
            else timedelta(hours=int(m.group(1)))
        return after + delta
    m = re.fullmatch(r"once (\d{4}-\d{2}-\d{2}) (\d{1,2}:\d{2})", s)
    if m:
        when = datetime.fromisoformat(
            f"{m.group(1)}T{m.group(2)}").astimezone()
        if when <= after:
            raise ValueError(
                f"That time is in the past ({schedule!r}); "
                "pick a future date/time.")
        return when
    raise ValueError(
        f"Unknown schedule {schedule!r}. Use 'daily HH:MM', 'every 30m', "
        "'every 6h', or 'once YYYY-MM-DD HH:MM'.")


