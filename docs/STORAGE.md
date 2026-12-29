# Storage — File-based, VM-ready

Rohost stores memory **plain files in a home directory are
the source of truth**, readable and editable by the user, with SQLite only as
a rebuildable index.

```
~/.rohost/
  IDENTITY.md  USER.md  SOUL.md  AGENTS.md   who the agent / user are
  MEMORY.md                                  curated long-term memory
  memory/2026-12-29.md                       daily notes (append-only)
  memory/people/INDEX.md + <person>.md       relationships
  memory/groups/INDEX.md + <group>.md
  workspace/goals/<slug>/GOAL.md             one workspace per goal
  workspace/goals/<slug>/files/              deliverables for that goal
  workspace/user/                            files the user hands over
  chats/<id>.md                              chat transcripts
  rohost.db                                     SQLite index (gitignored)
```

- Chat history is saved locally: conversations/messages in SQLite for the
  UI, mirrored as a plain Markdown transcript per conversation in
  `chats/<id>.md`. Reloading the UI restores the most recent chat; the
  sidebar lists saved chats and can delete them.

- `rohost remember "..."` appends to `MEMORY.md` **and** today's daily note.
- `rohost goal add ...` creates the goal workspace on disk.
- `rohost people "Name" --note "..."` creates a person page + index entry.
- `rohost backup` git-commits the whole home — memory history, versioned.

## Running on a VM

The agent is meant to live on your VM (always-on). Storage is
the one thing that must survive restarts and VM replacement, so:

```bash
export COPILOT_GITHUB_TOKEN=github_pat_...   # Copilot Requests permission
docker compose up -d
```

`docker-compose.yml` mounts a named volume at `~/.rohost`. Replace the VM,
reattach the volume (or restore from `rohost backup`'s git history), and Rohost
wakes up with its memory intact. Without Docker, point `ROHOST_HOME` at
any persistent disk and run `rohost daemon` under systemd.
