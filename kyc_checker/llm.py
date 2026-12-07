"""Bring-your-own-key LLM clients.

Free tiers: Groq and Google Gemini (both via their OpenAI-compatible endpoints).
Also: Anthropic (official SDK) and any OpenAI-compatible server (OpenAI, a local
Ollama, etc.). Keys come from environment variables or are passed in (the
Streamlit app keeps a pasted key in the browser session only).

Every outbound payload goes through a leak guard first.
"""
from __future__ import annotations

import json
import os
import re

import httpx

from .pii import LeakBlocked

PROVIDERS = {
    "groq": {"base_url": "https://api.groq.com/openai/v1", "env": "GROQ_API_KEY",
             "model": "llama-3.3-70b-versatile", "free": True},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "env": "GEMINI_API_KEY",
               "model": "gemini-2.5-flash", "free": True},
    "anthropic": {"env": "ANTHROPIC_API_KEY", "model": "claude-opus-5-5", "free": False},
    "openai": {"base_url": "https://api.openai.com/v1", "env": "OPENAI_API_KEY", "model": "gpt-4o-mini", "free": False},
    "claude_code": {"env": "", "model": "sonnet", "free": False,
                    "note": "uses the local Claude Code CLI (`claude -p`) and its login; handy for developers"},
    "custom": {"base_url": os.environ.get("KYC_LLM_BASE_URL", "http://localhost:11434/v1"), "env": "KYC_LLM_API_KEY",
               "model": os.environ.get("KYC_LLM_MODEL", "llama3.1"), "free": True},
}


def _json_from(text: str) -> dict:
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0) if m else text)


class LLMClient:
    def __init__(self, provider: str, api_key: str | None = None, model: str | None = None,
                 proxy=None, audit=None, transport: httpx.BaseTransport | None = None):
        if provider not in PROVIDERS:
            raise ValueError(f"unknown provider {provider}; choose from {list(PROVIDERS)}")
        cfg = PROVIDERS[provider]
        self.provider = provider
        self.model = model or os.environ.get("KYC_MODEL") or cfg["model"]
        self.api_key = api_key or os.environ.get(cfg["env"], "")
        if not self.api_key and provider not in ("custom", "claude_code"):
            raise ValueError(f"no API key: set {cfg['env']} or paste a key")
        self.base_url = cfg.get("base_url")
        self.proxy = proxy
        self.audit = audit
        self.transport = transport
        self.calls = 0
        self.sent_payloads: list[str] = []

    def _guard(self, payload: str):
        if self.proxy is not None:
            leaked = self.proxy.leaks(payload)
            if leaked:
                if self.audit:
                    self.audit.write("llm_request_blocked", provider=self.provider, leaked_count=len(leaked))
                raise LeakBlocked(f"refused to send: {len(leaked)} raw sensitive value(s) in payload")
        self.sent_payloads.append(payload)
        if self.audit:
            import hashlib
            self.audit.write("llm_request", provider=self.provider, model=self.model,
                             payload_sha256=hashlib.sha256(payload.encode()).hexdigest(), leak_check="pass")

    def complete_json(self, system: str, user: str) -> dict:
        return _json_from(self.complete(system, user, json_mode=True))

    def complete(self, system: str, user: str, json_mode: bool = False) -> str:
        self._guard(system + "\n" + user)
        self.calls += 1
        if self.provider == "anthropic":
            return self._anthropic(system, user)
        if self.provider == "claude_code":
            return self._claude_code(system, user)
        body = {"model": self.model, "temperature": 0,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        with httpx.Client(timeout=60, transport=self.transport) as http:
            r = http.post(f"{self.base_url}/chat/completions", json=body, headers=headers)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]

    def _claude_code(self, system: str, user: str) -> str:
        import subprocess

        out = subprocess.run(
            ["claude", "-p", "--output-format", "text", "--model", self.model, "--no-session-persistence",
             "--system-prompt", system, "--disallowedTools", "Bash,Edit,Write,Read,WebFetch,WebSearch"],
            input=user, capture_output=True, text=True, timeout=300,
        )
        if out.returncode != 0:
            raise RuntimeError(f"claude CLI failed: {out.stderr[-300:]}")
        return out.stdout

    def _anthropic(self, system: str, user: str) -> str:
        import anthropic

        client = anthropic.Anthropic(api_key=self.api_key)
        resp = client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError("model declined the request")
        return "".join(b.text for b in resp.content if b.type == "text")
