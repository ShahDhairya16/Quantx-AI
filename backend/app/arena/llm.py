"""The AI contestants and the calls to their providers. Keys stay on the server and never appear in results or errors."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Literal

import httpx

# Reasoning tokens count towards this limit on every provider.
MAX_OUTPUT_TOKENS = 16_000
TIMEOUT_SECONDS = 240


class ProviderError(RuntimeError):
    """A provider could not give a usable answer. The message is safe to show."""


@dataclass(frozen=True)
class Provider:
    """One contestant. Several can share a company's API and key."""

    key: str
    name: str
    api: Literal["nvidia", "gemini", "claude", "openai"]
    free_plan: bool
    key_variable: str
    model_variable: str
    default_model: str

    @property
    def api_key(self) -> str:
        return os.getenv(self.key_variable, "").strip()

    @property
    def model(self) -> str:
        return os.getenv(self.model_variable, "").strip() or self.default_model


PROVIDERS = {
    p.key: p
    for p in (
        Provider("nemotron_ultra", "Nemotron 3 Ultra", "nvidia", True,
                 "NVIDIA_API_KEY", "ARENA_NEMOTRON_ULTRA_MODEL", "nvidia/nemotron-3-ultra-550b-a55b"),
        Provider("nemotron_lightning", "Nemotron 3.5 Lightning", "nvidia", True,
                 "NVIDIA_API_KEY", "ARENA_NEMOTRON_LIGHTNING_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"),
        Provider("gemini_helium", "Gemini Helium", "gemini", True,
                 "GEMINI_API_KEY", "ARENA_GEMINI_HELIUM_MODEL", "gemini-helium"),
        Provider("gemini_hydrogen", "Gemini 4 Hydrogen", "gemini", True,
                 "GEMINI_API_KEY", "ARENA_GEMINI_HYDROGEN_MODEL", "gemini-4-hydrogen"),
        Provider("claude", "Claude Sonnet", "claude", False,
                 "ANTHROPIC_API_KEY", "ARENA_CLAUDE_MODEL", "claude-sonnet-5-6"),
        Provider("openai", "OpenAI GPT", "openai", False,
                 "OPENAI_API_KEY", "ARENA_OPENAI_MODEL", "gpt-6.2-sol"),
    )
}


@dataclass(frozen=True)
class Answer:
    text: str
    usage: dict[str, int | None]
    latency_ms: int


def _request(api: str, model: str, key: str, system: str, user: str) -> tuple[str, dict[str, str], dict[str, Any]]:
    if api == "claude":
        return (
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": key, "anthropic-version": "2023-06-01"},
            {"model": model, "max_tokens": MAX_OUTPUT_TOKENS, "system": system, "messages": [{"role": "user", "content": user}]},
        )
    if api == "nvidia":
        return (
            "https://integrate.api.nvidia.com/v1/chat/completions",
            {"Authorization": f"Bearer {key}", "Accept": "application/json"},
            {"model": model, "max_tokens": MAX_OUTPUT_TOKENS, "stream": False,
             "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
        )
    if api == "gemini":
        return (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            {"x-goog-api-key": key},
            {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": user}]}],
             "generationConfig": {"maxOutputTokens": MAX_OUTPUT_TOKENS}},
        )
    return (
        "https://api.openai.com/v1/responses",
        {"Authorization": f"Bearer {key}"},
        {"model": model, "instructions": system, "input": user, "max_output_tokens": MAX_OUTPUT_TOKENS, "store": False},
    )


def _read(api: str, body: dict[str, Any]) -> tuple[str, dict[str, int | None]]:
    """Final text only; reasoning blocks are skipped."""
    if api == "claude":
        text = "".join(b.get("text", "") for b in body.get("content", []) if b.get("type") == "text")
        usage = body.get("usage") or {}
        return text, {"input": usage.get("input_tokens"), "output": usage.get("output_tokens")}
    if api == "nvidia":
        message = (body.get("choices") or [{}])[0].get("message") or {}
        # Reasoning normally arrives in its own field; drop it if a model leaves it in the text.
        text = (message.get("content") or "").rsplit("</think>", 1)[-1]
        usage = body.get("usage") or {}
        return text, {"input": usage.get("prompt_tokens"), "output": usage.get("completion_tokens")}
    if api == "gemini":
        parts = ((body.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        usage = body.get("usageMetadata") or {}
        output = (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0)
        return "".join(p.get("text", "") for p in parts if not p.get("thought")), {
            "input": usage.get("promptTokenCount"), "output": output or None}
    text = "".join(
        part.get("text", "")
        for item in body.get("output", []) if item.get("type") == "message"
        for part in item.get("content", []) if part.get("type") == "output_text"
    )
    usage = body.get("usage") or {}
    return text, {"input": usage.get("input_tokens"), "output": usage.get("output_tokens")}


async def ask(provider: Provider, model: str, system: str, user: str, client: httpx.AsyncClient) -> Answer:
    if not provider.api_key:
        raise ProviderError(f"{provider.name} is not connected. Set {provider.key_variable} in backend/.env.")
    url, headers, payload = _request(provider.api, model, provider.api_key, system, user)
    started = time.monotonic()
    try:
        response = await client.post(url, headers=headers, json=payload, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException as exc:
        raise ProviderError(f"{provider.name} took too long to answer.") from exc
    except httpx.HTTPError as exc:
        raise ProviderError(f"{provider.name} could not be reached.") from exc
    # Provider error bodies can echo part of a key, so only our own wording is used.
    if response.status_code in (401, 403):
        raise ProviderError(f"{provider.name} rejected the API key. Check {provider.key_variable} in backend/.env.")
    if response.status_code == 410:
        raise ProviderError(f"{provider.name} was retired by its provider ('{model}'). Set {provider.model_variable} to a current "
                            "model; a running season keeps the model it started with, so start a new one.")
    if response.status_code == 404:
        raise ProviderError(f"{provider.name} does not offer the model '{model}' to this key. Check {provider.model_variable}.")
    if response.status_code == 429:
        raise ProviderError(f"{provider.name} refused the request: rate limit reached or no credit left.")
    if response.status_code == 400:
        raise ProviderError(f"{provider.name} did not accept the request. Check the key and the model '{model}'.")
    if response.status_code == 202:
        raise ProviderError(f"{provider.name} took too long to answer.")
    if response.status_code >= 300:
        raise ProviderError(f"{provider.name} returned an error (HTTP {response.status_code}).")
    try:
        text, usage = _read(provider.api, response.json())
    except (ValueError, AttributeError, TypeError, IndexError) as exc:
        raise ProviderError(f"{provider.name} sent an unreadable answer.") from exc
    if not text.strip():
        raise ProviderError(f"{provider.name} sent an empty answer.")
    return Answer(text, usage, int((time.monotonic() - started) * 1000))
