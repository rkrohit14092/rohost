# Capability matrix (honest)

What a full personal agent does, and where Rohost stands. ✅ works today,
🚧 next, 🔭 planned, ⚠️ hard limit of building on Copilot.

| Capability | Rohost status | How / what's missing |
|---|---|---|
| Chat + do work with tools | ✅ | `rohost ask` → Copilot headless + custom agent |
| Long-term memory of user | ✅ | SQLite + `MEMORY.md`, injected + MCP tools |
| Goals tracking | ✅ | goals table, injected into every run |
| Scheduled / background jobs | ✅ | scheduler + daemon; each job is a Copilot run |
| Skills / playbooks | ✅ | `.github/skills/` (Copilot loads on demand) |
| Approvals before consequential actions | ✅ | allow/deny tool rules + agent ask-first rules |
| Subagents / parallel work | 🚧 | Copilot `--fleet` + multiple `rohost ask` processes |
| Web research | 🚧 | Copilot web tools / MCP search servers |
| Browser with your logins (apply, book, buy) | 🔭 | Playwright profile the user controls; approval cards |
| Connectors (Gmail, Calendar, Drive…) | 🔭 | MCP servers per service, OAuth by user |
| Channels (WhatsApp/Telegram/voice) | 🔭 | bot adapters → `rohost ask`; voice via TTS/STT |
| Proactive briefings | 🔭 | scheduled jobs + channel delivery + "worth interrupting?" filter |
| Phone/device control | ⚠️ | only via user-paired device APIs; no magic |
| Always-on cloud VM | ⚠️ | runs where you run it: laptop, home server, or your VPS |
| Model quality | ⚠️ | whatever your Copilot plan serves; pin with `ROHOST_MODEL` |

The point of this table: Rohost will never claim parity it doesn't have.
Each 🚧/🔭 row is a module with the same shape — a connector or channel that
feeds the same memory/goals/approval core.
