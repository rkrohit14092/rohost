# Roadmap

## v0.1 — body (this release)
CLI, memory, goals, scheduler/daemon, MCP server, custom agent, skills,
approvals, docs, tests.

## v0.2 — senses
- Web research skill + search MCP wiring
- Subagents: `--fleet` passthrough + parallel `rohost ask` workers with a
  coordinator that dedupes and reports once
- Run history UI (`rohost runs`) and failure repair loop

## v0.3 — hands
- Browser module (Playwright, user-owned profile, takeover for login/CAPTCHA)
- Approval cards in terminal before consequential browser actions
- File/document generation skill (reports, decks, sheets)

## v0.4 — accounts
- Connectors as MCP servers: Gmail, Google Calendar, Drive, GitHub
- OAuth flows owned by the user; read-only by default, writes approved

## v0.5 — presence
- Channels: Telegram first, then WhatsApp; voice notes in/out
- Proactive briefings (morning/afternoon/evening) with interruption filter
- People/relationships memory (who matters, last contact, open threads)

## Later
- Plugin/skill marketplace, multi-device sync (user's own storage),
  home control, payments with strict approval + limits.
