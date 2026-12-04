"""Minimal LLM client over plain HTTP: Anthropic Messages API or Gemini generateContent.

Returns parsed JSON plus token usage. Callers always have a deterministic fallback, so a
missing key or a provider error degrades to rules mode instead of failing the request.
"""

import json
import re
import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings


class LLMUnavailable(Exception):
    pass


@dataclass
class LLMResult:
    data: dict
    provider: str
    input_tokens: int | None
    output_tokens: int | None


def _parse_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("model returned no JSON object")
    return json.loads(match.group(0))


def _post(url: str, headers: dict, body: dict, attempts: int = 3) -> dict:
    for i in range(attempts):
        try:
            r = httpx.post(url, headers=headers, json=body, timeout=30)
            if r.status_code in (429, 500, 502, 503, 529) and i < attempts - 1:
                time.sleep(2**i)
                continue
            r.raise_for_status()
            return r.json()
        except httpx.TransportError:
            if i == attempts - 1:
                raise
            time.sleep(2**i)
    raise LLMUnavailable("exhausted retries")


def call_json(system: str, user: str, max_tokens: int = 800) -> LLMResult:
    s = get_settings()
    provider = s.active_llm
    if provider == "anthropic" and s.anthropic_api_key:
        resp = _post(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01"},
            {
                "model": s.anthropic_model,
                "max_tokens": max_tokens,
                "system": system + "\nRespond with one JSON object only.",
                "messages": [{"role": "user", "content": user}],
            },
        )
        text = "".join(b.get("text", "") for b in resp.get("content", []))
        usage = resp.get("usage", {})
        return LLMResult(_parse_json(text), "anthropic", usage.get("input_tokens"), usage.get("output_tokens"))
    if provider == "gemini" and s.gemini_api_key:
        resp = _post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{s.gemini_model}:generateContent",
            {"x-goog-api-key": s.gemini_api_key},
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": max_tokens},
            },
        )
        text = resp["candidates"][0]["content"]["parts"][0]["text"]
        usage = resp.get("usageMetadata", {})
        return LLMResult(_parse_json(text), "gemini", usage.get("promptTokenCount"), usage.get("candidatesTokenCount"))
    raise LLMUnavailable("no LLM provider configured")
