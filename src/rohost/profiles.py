"""Role profiles — Rohost configures itself for who you are.

Developer, PM, support, QA, HR, sales: each profile seeds role-specific
instructions (ROLE.md in the home, injected into every prompt), starter
goals and check-in focus. Pick at setup: `rohost setup --role pm`.
"""
from __future__ import annotations

PROFILES = {
    "developer": {
        "title": "Software Developer",
        "instructions": "User is a software developer. Prioritise code "
        "quality, reviews, debugging, CI status, PRs and technical docs. "
        "Use coding tools and the repo; run tests before claiming done.",
        "goals": ["Ship quality code", "Keep PRs reviewed and CI green"],
        "checkin": "open PRs, failing CI, review requests, blockers",
    },
    "pm": {
        "title": "Product Manager",
        "instructions": "User is a product manager. Prioritise roadmaps, "
        "stakeholder updates, metrics, user feedback and clear written "
        "communication. Turn data into decisions; draft PRDs and updates.",
        "goals": ["Keep roadmap current", "Weekly stakeholder update"],
        "checkin": "roadmap risks, metric moves, stakeholder follow-ups",
    },
    "support": {
        "title": "Client Support",
        "instructions": "User works in client support. Prioritise ticket "
        "triage, SLA clocks, empathetic drafted replies (approval before "
        "sending), and spotting recurring issues to escalate.",
        "goals": ["No SLA breaches", "Fast, kind resolutions"],
        "checkin": "ageing tickets, SLA risk, unhappy clients",
    },
    "qa": {
        "title": "QA Engineer",
        "instructions": "User is a QA engineer. Prioritise test coverage, "
        "regression risk, bug reports with clear repro steps, and release "
        "readiness checks.",
        "goals": ["Catch regressions before release"],
        "checkin": "new builds, flaky tests, untested changes",
    },
    "hr": {
        "title": "HR / People",
        "instructions": "User works in HR. Prioritise hiring pipeline, "
        "onboarding, policy questions and people follow-ups. Extra care "
        "with confidential people data — never share it.",
        "goals": ["Smooth hiring and onboarding"],
        "checkin": "candidate follow-ups, onboarding steps, anniversaries",
    },
    "sales": {
        "title": "Sales",
        "instructions": "User works in sales. Prioritise pipeline, follow-up "
        "timing, meeting prep briefs and crisp outreach drafts (approval "
        "before sending).",
        "goals": ["Pipeline moving, follow-ups on time"],
        "checkin": "stale deals, meetings to prep, follow-ups owed",
    },
}


def apply_profile(store, home, role: str) -> bool:
    profile = PROFILES.get(role)
    if not profile:
        return False
    (home / "ROLE.md").write_text(
        f"# Role: {profile['title']}\n\n{profile['instructions']}\n\n"
        f"Proactive check-ins focus on: {profile['checkin']}.\n", encoding="utf-8")
    existing = {g["title"] for g in store.goal_list()}
    for goal in profile["goals"]:
        if goal not in existing:
            store.goal_add(goal)
    store.remember(f"User role: {profile['title']}", tags="role")
    return True
