# Rohost — instructions

This repository is an open-source personal agent runtime. Copilot is the
brain; this repo is the body (memory, goals, scheduler, MCP tools, approvals).

- Python 3.10+, stdlib only in core. No new dependency without a strong reason.
- Every capability must degrade honestly: if Copilot or a connector is
  missing, say so and show the exact setup step. Never fake a result.
- Approvals are a feature, not friction: default tool allow-lists stay narrow,
  deny-lists always win, never default to `--allow-all`.
- User data stays local (`~/.rohost`). No telemetry.
- Tests: `PYTHONPATH=src python3 -m unittest discover -s tests`
