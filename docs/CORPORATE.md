# Corporate deployment

Built for corporate environments that already license **Copilot**
for their users.

- **Brain: always Copilot.** The user signs in once (`rohost login`,
  their corporate Copilot account); every action after that is Copilot
  thinking, Rohost executing.
- **Body: fully local.** Memory, storage, goals, files, browser profile,
  scheduled jobs, and run history live in `~/.rohost/` on the user's
  machine/VM — never in a cloud. No telemetry.
- Prompts go to Copilot under the company's existing license and policies,
  exactly like using Copilot in VS Code. Rohost adds the personal-agent body
  around it: memory, goals, scheduling, browser, approvals.

```bash
npm install -g @github/copilot
pip install -e .
rohost login     # corporate Copilot account
rohost init && rohost doctor
rohost ask "plan my day from my goals"
```

Optional: a local-model brain (Ollama/LM Studio) exists for air-gapped
setups (`ROHOST_BRAIN=local`), but Copilot is the intended brain.
