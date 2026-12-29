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
pip install -e ".[browser,vault]"
playwright install chromium
rohost setup --role developer

# 3. The UI (Node frontend + Python backend, started together)
rohost ui        # then open http://127.0.0.1:8765

# 4. Teach it who you are, then put it to work
rohost remember "I prefer short status updates"
rohost goal add "Ship the release" --detail "first version by end of month"
rohost ask "Research 5 options matching my goals and summarise"
rohost schedule add morning-check "daily 09:00" "Check my goals and tell me today's top 3 actions"
rohost daemon   # runs scheduled jobs through Copilot while you're away
```

No Copilot yet? `rohost ask --dry-run "..."` shows the exact command and prompt
Rohost would send. Nothing is faked.

### Web UI

`rohost ui` starts everything: the Python backend (agent logic) on
port 8766 and the Node frontend in `ui/` on
http://127.0.0.1:8765. The frontend is zero-dependency Node
(built-in http server, no `npm install`, no build step) and proxies
`/api/*` — including the live chat stream — to the backend. You can
also run the pieces yourself:

```bash
rohost ui                       # backend + Node UI together (recommended)
node ui/server.mjs              # Node UI only (expects a backend on 8766)
cd ui && npm start              # same, via package.json
```

Updating: `git pull`, `pip install -e ".[browser,vault]"`, restart
`rohost ui`. The build stamp under the composer (and in
Settings → About) shows exactly which build is serving; pages are
served no-cache, and if an older `rohost ui` still holds the port,
the new one says so instead of silently serving old code. If Node
is missing, `rohost ui` falls back to the built-in Python UI.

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
| Skills | `.github/skills/` — 8 playbooks Copilot loads on demand (below) |
| Approvals | Never `--allow-all` by default; ask-first rules in the agent prompt |

## Soul, identity, memory, skills

Rohost's personality is not hard-coded — it lives in plain files in
your Rohost home (`~/.rohost` by default), seeded on `rohost init` /
`rohost setup` and **never overwritten once you edit them**:

| File | What it holds |
|---|---|
| `SOUL.md` | Personality: warm, opinionated, resourceful, concise, acts instead of just advising. Edit the tone and rules to make Rohost yours. |
| `IDENTITY.md` | Name, character (the house mascot), vibe. Rename your agent here. |
| `AGENTS.md` | Operating conventions and lessons learned while working for you. |
| `USER.md` | Who you are and what you care about. |
| `MEMORY.md` + `memory/` | Curated long-term memory, daily notes, people/groups pages. |

`SOUL.md`, `IDENTITY.md` and `AGENTS.md` are injected (capped, so
replies stay fast) into every work run — whatever you write there
shapes the next run. See them any time in **Settings → Soul & skills**
or with `rohost skills`.

Built-in skills are playbooks in `.github/skills/` that Copilot loads
on demand:

| Skill | For |
|---|---|
| `memory` | Remember/recall durable facts across sessions |
| `scheduling` | Recurring or one-time work that runs while you're away |
| `browser` | Read sites in your real browser; act only with approval |
| `email-management` | Triage, draft and (with approval) send email |
| `meeting-follow-up` | Notes → decisions, action items, recap |
| `documents` | Documents, reports, decks, spreadsheets tied to sources |
| `calendar` | Find times, book meetings, send invites |
| `research` | Investigate with sources; report evidence + uncertainty |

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
