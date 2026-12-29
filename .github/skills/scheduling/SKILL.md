---
name: scheduling
description: Schedule recurring or one-time agent work (reminders, daily checks, watches) that runs while the user is away. Use whenever you would otherwise promise to check back later.
---

# Scheduling

- Never promise "I'll let you know" without a mechanism. Use `schedule_add`
  (rohost MCP) so the daemon actually runs it.
- Formats: `daily HH:MM`, `every 30m`, `every 6h`, `once YYYY-MM-DD HH:MM`.
- Write the job prompt self-contained: the future run has memory and goals,
  but not this conversation.
- Scope each job to what the user approved; a one-time task is not recurring.
