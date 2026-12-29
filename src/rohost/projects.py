"""Long-running projects — big tasks that take hours/days.

Example: ".NET Framework 4.8 -> .NET 10 upgrade" on a huge codebase.
Rohost breaks it into a plan file, works in checkpointed sessions
(scheduled continuations), commits incrementally on a branch, runs
tests, updates the plan, and notifies at milestones. It resumes after
restarts because state lives in files, not in a chat session.
Approval is required before pushing or opening a PR.
"""
from __future__ import annotations

import re


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50]


def start_project(store, home, task: str) -> dict:
    slug = slugify(task)
    ws = home / "workspace" / "goals" / slug
    (ws / "files").mkdir(parents=True, exist_ok=True)
    (ws / "hidden_files").mkdir(parents=True, exist_ok=True)
    plan = ws / "PLAN.md"
    if not plan.exists():
        plan.write_text(f"# Project: {task}\n\nStatus: planning\n\n"
                        "## Plan\n- [ ] Assess codebase and risks\n"
                        "- [ ] Break into checkpointed steps\n"
                        "- [ ] Execute step by step, tests after each\n"
                        "- [ ] Final verification + report\n\n"
                        "## Progress log\n", encoding="utf-8")
    store.goal_add(task, detail=f"Long-running project, plan: {plan}")
    prompt = (
        f"Continue the long-running project: {task}. "
        f"Read {plan} first; do the next checkpointed step only, on a "
        "dedicated git branch, run relevant tests, commit incrementally, "
        "update PLAN.md progress log with what changed and what is next. "
        "If blocked or a decision is needed, create an approval request "
        "and report. If the whole project is verifiably complete, write "
        "PROJECT_COMPLETE in PLAN.md and give a final report. "
        "Never push or open a PR without user approval.")
    sid = store.schedule_add(f"project-{slug}", prompt, "every 30m")
    return {"slug": slug, "plan": str(plan), "schedule_id": sid}
