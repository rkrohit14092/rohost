# Local setup (5 minutes)

Prerequisites: Python 3.10+, Node.js 18+ (Copilot CLI + the web UI),
a Copilot license (corporate or personal).

```bash
# 1. Brain — Copilot
npm install -g @github/copilot

# 2. Body — Rohost
git clone https://github.com/rkrohit14092/rohost.git
cd rohost
pip install -e .            # ".[browser,vault]" adds browser + OS-keychain sign-ins
playwright install chromium # only if you installed the browser extra

# 3. Sign in + initialise (all storage local in ~/.rohost)
rohost setup     # init + proactive; no Rohost login
rohost login     # only if Copilot not linked yet (one-time)
rohost init
rohost doctor

# 4. Web UI — Node frontend + Python backend, started together
rohost ui        # open http://127.0.0.1:8765
# (zero npm dependencies, no build step; `node ui/server.mjs` runs
#  the frontend alone against a backend on port 8766. Without Node,
#  `rohost ui` falls back to the built-in Python UI. The build stamp
#  under the composer shows which build is serving.)

# 5. Teach it, then use it
rohost remember "My name is ..., my priority is ..."
rohost goal add "My main goal"
rohost ask "plan my day from my goals"
rohost schedule add morning "daily 09:00" "Check goals, top 3 actions"
rohost daemon    # background scheduled work
```

Optional: VS Code — open the repo, `.vscode/mcp.json` registers Rohost's
MCP tools and the `rohost` custom agent for Copilot Chat.
VM/Docker: see docker-compose.yml (persistent home volume).

## Always-on background mode (like a hosted agent)

```bash
rohost proactive        # check-ins 09:00 / 14:00 / 19:00
rohost install-service  # systemd user service, auto-restart
systemctl --user enable --now rohost
loginctl enable-linger $USER   # keeps running after logout
```

Scheduled tasks then run on their own — you never re-run anything.
Results arrive as notifications (UI feed + desktop). If a task needs
permission (browser action, sending, spending), you get a
"Rohost needs your permission" notification and approve/deny in the UI
or with `rohost approvals`. For phone/chat alerts set
`ROHOST_NOTIFY_WEBHOOK` to a Slack/Teams/Discord incoming webhook.
On a VM, `docker compose up -d` does the same with a persistent volume.
