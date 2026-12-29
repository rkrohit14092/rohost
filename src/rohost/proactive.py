"""Proactive background check-ins — Rohost works while you're away.

Three times a day the daemon wakes Copilot with your goals and memory:
look for something genuinely useful (a goal stalling, a deadline near,
a follow-up owed, a useful idea) and either act within the approval
rules or report. If nothing earns attention, it stays silent — the
NOTHING_TO_REPORT marker suppresses the notification.
"""
from __future__ import annotations

CHECKIN_PROMPT = """Proactive check-in. Review my active goals, memory and
scheduled work. Look for: a goal stalling or a deadline approaching, a
follow-up I owe someone, something that changed that I should know, or
one concrete useful action you can prepare for me. Do the preparatory
work you can within the approval rules (never message people, spend
money, or delete anything without my approval — create an approval
request instead). Then reply with a short report: what you found, what
you did, and the one decision you need from me, if any. If genuinely
nothing earns my attention right now, reply with exactly:
NOTHING_TO_REPORT"""

CHECKINS = [("proactive-morning", "daily 09:00"),
            ("proactive-afternoon", "daily 14:00"),
            ("proactive-evening", "daily 19:00")]


def enable(store) -> list[int]:
    existing = {j["name"] for j in store.schedule_list()}
    ids = []
    for name, schedule in CHECKINS:
        if name not in existing:
            ids.append(store.schedule_add(name, CHECKIN_PROMPT, schedule))
    return ids
