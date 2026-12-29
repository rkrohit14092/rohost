# Architecture

## The split: brain vs body

A personal agent is not one model call. It is a model **plus** a runtime: persistent
memory, a computer, a browser with your logins, connectors to your accounts,
scheduling, channels to reach you, subagents, and an approval system.

Copilot gives us the model and an agentic harness (tool use, MCP,
custom agents, skills, headless mode). It does **not** give us the runtime.
So Rohost is the runtime:

| Layer | Provided by | Notes |
|---|---|---|
| Reasoning + tool loop | Copilot | `copilot -p` headless, `--agent=rohost` |
| Persona + rules | `.github/agents/rohost.agent.md` | ask-first boundaries, style |
| Playbooks | `.github/skills/*/SKILL.md` | loaded on demand by Copilot |
| Memory / goals / schedules | Rohost (SQLite, local) | injected into prompts + exposed via MCP |
| Background work | Rohost daemon / cron → `rohost tick` | each due job = one headless Copilot run |
| External tools | MCP servers | Rohost's own + any community server |
| Approvals | Copilot allow/deny tool rules + agent rules | deny always wins; no `--allow-all` default |

## Two directions of hookup

1. **Rohost → Copilot** (`rohost ask`, scheduler): Rohost assembles context
   (memory + goals + request) and runs `copilot -p` with a narrow tool
   allow-list. This is how background/proactive work happens.
2. **Copilot → Rohost** (`rohost mcp`): in VS Code agent mode or interactive
   Copilot CLI, the model calls Rohost's MCP tools to remember, recall, track
   goals, and schedule work.

## Data

Everything under `~/.rohost/` (`ROHOST_HOME` to override):
`rohost.db` (memories, goals, schedules, runs) and `MEMORY.md` (readable mirror).
No telemetry, no cloud sync in core.

## Security model

See [SECURITY.md](SECURITY.md). Short version: local-first data, narrow tool
permissions, prompt-injection treated as a first-class threat, secrets never
in memory/files/chat.
