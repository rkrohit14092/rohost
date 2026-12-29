"""Local brain — for corporate / air-gapped environments.

Rohost's main purpose is running inside a corporate environment where storage,
memory, and work stay LOCAL. Copilot is a cloud brain: prompts leave
the machine. So Rohost also supports a fully local brain:

  ROHOST_BRAIN=local
  ROHOST_LOCAL_URL=http://localhost:11434   # Ollama (default)
  ROHOST_MODEL=llama3.1                     # or any local model

Any OpenAI-compatible local server (LM Studio, vLLM, llama.cpp server)
works too: set ROHOST_LOCAL_URL=http://localhost:1234/v1 and Rohost uses
/v1/chat/completions. In local mode nothing leaves the machine: no
telemetry, no cloud calls, memory and files stay in ~/.rohost.
"""
from __future__ import annotations

import json
import os
import urllib.request

from .copilot import build_prompt
from .log import log


def brain() -> str:
    return os.environ.get("ROHOST_BRAIN", "copilot").lower()


def local_url() -> str:
    return os.environ.get("ROHOST_LOCAL_URL", "http://localhost:11434")


def build_payload(prompt: str, model: str, url: str) -> tuple[str, dict]:
    if url.rstrip("/").endswith("/v1"):
        return (url.rstrip("/") + "/chat/completions",
                {"model": model,
                 "messages": [{"role": "user", "content": prompt}]})
    return (url.rstrip("/") + "/api/chat",
            {"model": model, "stream": False,
             "messages": [{"role": "user", "content": prompt}]})


def parse_response(data: dict) -> str:
    if "choices" in data:  # OpenAI-compatible
        return data["choices"][0]["message"]["content"]
    return data.get("message", {}).get("content", "")  # Ollama


def run_local(request: str, memories: list, goals: list,
              dry_run: bool = False) -> tuple[int, str]:
    prompt = build_prompt(request, memories, goals)
    model = os.environ.get("ROHOST_MODEL", "llama3.1")
    url, payload = build_payload(prompt, model, local_url())
    if dry_run:
        log("local", "dry run — local model not called")
        return 0, (f"DRY RUN — local brain, nothing leaves this machine\n"
                   f"POST {url} model={model}\n\n{prompt}")
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"})
    log("local", f"run started (model {model})")
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as e:
        log("local", f"run error: {e}")
        return 1, (f"Local model unreachable at {url} ({e}).\n"
                   "Start one: `ollama serve && ollama pull llama3.1` "
                   "or point ROHOST_LOCAL_URL at LM Studio/vLLM.")
    out = parse_response(data)
    log("local", f"run finished ({len(out)} chars)")
    return 0, out
