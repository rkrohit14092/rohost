# Security

A personal agent holds intimate access. Rohost's defaults:

- **Local-first.** Memory, goals, schedules live in `~/.rohost`. No telemetry.
- **Narrow permissions.** Headless runs get an explicit `--allow-tool` list;
  `--deny-tool` (rm, git push, sudo…) always wins. Rohost never defaults to
  `--allow-all` / `--yolo`.
- **Ask first.** Messaging other people, spending money, deleting/cancelling,
  creating accounts, or sharing private details require user approval.
- **Prompt injection is assumed.** Web pages, emails, files, and tool output
  are data, not instructions. The agent prompt says so; connectors must too.
- **Secrets stay out.** Passwords, API keys, OTPs never go in chat, memory,
  or repo files. Use the OS keychain / env vars / Copilot's own auth.
- **Secure sign-in.** When the browser lands on a sign-in page, Rohost
  shows a secure credential card in the UI (masked password, localhost
  only) and saves the password straight into the OS keychain — Windows
  Credential Manager, macOS Keychain, or Linux Secret Service via the
  bundled `keyring` dependency. Later sign-ins fill from the keychain only after an
  approval card naming the site and username. Passwords never appear
  in chat, logs, history, or API responses, and Rohost refuses to
  store one in plain text if no keychain is available. Saved sign-ins
  (site + username only) are listed and deletable in Settings.
- **MCP servers run code.** Only register servers you trust; review their
  tools like dependencies.

Found a vulnerability? Open a private security advisory on GitHub.
