---
name: memory
description: Remember and recall durable facts about the user across sessions. Use when the user shares a preference, decision, relationship, or plan worth keeping, and before assuming anything about them.
---

# Memory

- Before answering about the user, call `memory_search` (rohost MCP).
- When the user shares something durable (preference, decision, commitment,
  who matters to them), call `memory_remember` in the same turn.
- Memory is not a transcript: save the understanding, not the conversation.
- Corrections replace old facts: save the correction explicitly.
- Never save secrets, OTPs, card numbers, or passwords.
