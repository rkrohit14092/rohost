<p align="center">
  <img src="assets/logo.svg" alt="Rohost logo" width="96" height="96">
</p>

# Rohost

**An open-source personal agent — Copilot is the brain, this repo is the body.**

A real personal agent remembers you, tracks your goals, works in the
background, uses your accounts, and asks before anything consequential.

Rohost rebuilds that experience in the open, on top of a subscription
many developers already have — **Copilot**:

```
        ┌─────────────────────────────────────────────┐
        │              Copilot (brain)           │
        │  CLI headless · custom agent · skills · MCP │
        └───────────────▲───────────────┬─────────────┘
              prompt +  │               │ tool calls
              context   │               ▼
        ┌───────────────┴─────────────────────────────┐
        │            Rohost (body)              │
        │  memory · goals · scheduler/daemon ·        │
        │  approvals · connectors · channels          │
        └─────────────────────────────────────────────┘
```

Same purpose as a full personal agent — remember, track goals, work in
the background, act on sites, ask before consequences — but the brain is
Copilot.

Copilot alone is a coding assistant in a session. Rohost gives it a life outside
the session: durable memory of you, goals it tracks, jobs that run while
you're away, and a permission model worthy of your accounts.

## Quick start

```bash
# 1. The brain
npm install -g @github/copilot
copilot login

# 2. The body
git clone <this-repo> rohost && cd rohost
pip install -e .
rohost init
rohost doctor

# 3. Teach it who you are, then put it to work
rohost remember "I prefer short status updates"
rohost goal add "Switch jobs" --detail "above 25 LPA, Delhi NCR or remote"
rohost ask "Research 5 remote backend roles matching my goals and summarise"
rohost schedule add morning-check "daily 09:00" "Check my goals and tell me today's top 3 actions"
rohost daemon   # runs scheduled jobs through Copilot while you're away
```

No Copilot yet? `rohost ask --dry-run "..."` shows the exact command and prompt
Rohost would send. Nothing is faked.

## Use it inside VS Code / Copilot CLI

Rohost is also an **MCP server**, so Copilot can call its memory, goals, and
scheduler as tools:

- VS Code: `.vscode/mcp.json` in this repo already registers it.
- Copilot CLI: merge `examples/mcp-config.copilot-cli.json` into
  `~/.copilot/mcp-config.json`.
- Pick the **rohost** custom agent (`.github/agents/rohost.agent.md`).

## What's inside (v0.1)

| Piece | What it does |
|---|---|
| `rohost ask` | Headless Copilot run with your memory + goals injected, narrow tool allow-list, deny-list always wins |
| Memory | File-based files: `MEMORY.md` + daily notes + people/groups, SQLite index; `remember` / `recall` |
| VM-ready | Dockerfile + compose with persistent home volume; `rohost backup` git-versions memory |
| Goals | Durable goals injected into every run |
| Scheduler | `daily HH:MM`, `every 30m/6h`, `once ...`; `rohost tick` / `rohost daemon` |
| MCP server | `rohost mcp` — memory/goal/schedule tools for Copilot in VS Code & CLI |
| Skills | `.github/skills/` — memory and scheduling playbooks Copilot loads on demand |
| Approvals | Never `--allow-all` by default; ask-first rules in the agent prompt |

See [docs/PARITY.md](docs/PARITY.md) for the honest capability matrix —
what works today, what's next, and what Copilot fundamentally can't do alone
(browser with your logins, phone channels, connectors) and how Rohost will add it.

## Principles

- **Your data stays yours.** Everything local in `~/.rohost`. No telemetry.
- **Approvals before consequences.** Messaging people, spending, deleting,
  sharing private details — the agent asks first.
- **No fake results.** Missing Copilot/connector = clear setup step, not a
  hallucinated success.
- **Stdlib-only core.** Clone, run, read every line.

## Roadmap

Browser automation with your logins (Playwright), connectors (Gmail, Calendar,
GitHub…), channels (Telegram/WhatsApp), subagents/fleet, proactive briefings,
voice. Details in [docs/ROADMAP.md](docs/ROADMAP.md).

MIT licensed. Built by Rohit Kumar.

## Independence

The brain is Copilot under the user's own license;
the body — memory, storage, scheduling, browser, approvals — is this
open-source code running locally.
