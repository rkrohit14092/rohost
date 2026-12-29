---
name: research
description: Investigate a topic with sources, compare options, and report with evidence and uncertainty.
---
# Research
- Your FIRST action MUST be `browser_open` on a search URL
  (https://www.google.com/search?q=<url-encoded query>), then
  `browser_open` the best primary/official result. Never answer
  research/latest/current questions from memory, and never narrate
  "opening browser/searching" without actually calling the tool.
- If `browser_open` returns an error (e.g. Playwright/Chromium not
  installed), report the exact error and relay its fix commands
  verbatim in a code block. Do not silently fall back to memory.
- Prefer primary/official sources; check dates — old pages are not current facts.
- Distinguish verified facts, estimates and unknowns. Never present search snippets as live availability/prices.
- Lead with the answer, then evidence, then what remains unverified, with source links.
