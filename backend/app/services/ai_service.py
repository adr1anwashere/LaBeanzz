"""
ai_service.py

Single abstraction over OpenRouter (OpenAI-compatible API).
All backend services call complete_json() and embed() through here.
Changing model or provider touches this file only.
"""
import json
import os
import time
import httpx
from typing import Any

_DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
_TIMEOUT = 90  # seconds — generation can be slow

# Must match the vector(n) column created in migration 0003
EMBEDDING_DIM = 1536


def _chat_endpoint() -> tuple[str, str]:
    return (
        os.environ.get("OPENROUTER_BASE_URL") or _DEFAULT_BASE_URL,
        os.environ.get("OPENROUTER_API_KEY", ""),
    )


def _embed_endpoint() -> tuple[str, str]:
    """
    Embeddings go to OpenRouter by default. Blueprint section F's fallback is to call
    an embeddings API directly; set EMBED_BASE_URL and EMBED_API_KEY to do that
    (any OpenAI-compatible /embeddings endpoint).
    """
    base, key = _chat_endpoint()
    return (os.environ.get("EMBED_BASE_URL") or base, os.environ.get("EMBED_API_KEY") or key)


def _client(base_url: str, api_key: str) -> httpx.Client:
    return httpx.Client(
        base_url=base_url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": os.environ.get("PUBLIC_APP_URL", "http://localhost:3000"),
            "X-Title": "LaBeans",
        },
        timeout=_TIMEOUT,
    )


def _post(path: str, payload: dict, endpoint: tuple[str, str] | None = None) -> httpx.Response:
    """
    POST to the provider. Every failure mode (bad key, DNS, timeout, dropped
    connection) is raised as ValueError, so callers have one exception to handle.
    """
    try:
        base_url, api_key = endpoint or _chat_endpoint()
        with _client(base_url, api_key) as client:
            return client.post(path, json=payload)
    except httpx.HTTPError as exc:
        raise ValueError(f"Could not reach the AI provider: {type(exc).__name__}: {exc}") from exc


def complete_json(
    messages: list[dict],
    schema: dict,
    model: str | None = None,
    temperature: float = 0.3,
) -> tuple[dict, int]:
    """
    Call the LLM and return (parsed_dict, latency_ms).

    Sends a JSON-schema response_format so the model is constrained.
    Falls back to parsing the raw content if the provider ignores the format.
    Raises ValueError on unparseable output.
    """
    chosen_model = model or os.environ.get("OPENROUTER_MODEL", "openai/gpt-4o-mini")

    payload: dict[str, Any] = {
        "model": chosen_model,
        "messages": messages,
        "temperature": temperature,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "labeans_output",
                "strict": True,
                "schema": schema,
            },
        },
        # Route only to providers that enforce response_format. Without this OpenRouter
        # may pick an endpoint that ignores the schema and returns free text.
        "provider": {"require_parameters": True},
    }

    start = time.monotonic()
    resp = _post("/chat/completions", payload)
    latency_ms = int((time.monotonic() - start) * 1000)

    if resp.status_code != 200:
        raise ValueError(
            f"OpenRouter returned {resp.status_code}: {resp.text[:300]}"
        )

    try:
        raw_content: str = resp.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ValueError(f"Unexpected response shape from OpenRouter: {resp.text[:300]}") from exc

    # Some providers wrap JSON in markdown code fences — strip them
    stripped = raw_content.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("```")[1]
        if stripped.startswith("json"):
            stripped = stripped[4:]
        stripped = stripped.strip()

    try:
        return json.loads(stripped), latency_ms
    except json.JSONDecodeError as exc:
        raise ValueError(f"Model output was not valid JSON: {exc}\n{raw_content[:400]}") from exc


def embed(texts: list[str]) -> list[list[float]]:
    """
    Embed a list of strings via OpenRouter (or a dedicated embeddings endpoint).
    Returns a list of float vectors in the same order as inputs.
    Raises ValueError on failure.
    """
    embed_model = os.environ.get(
        "OPENROUTER_EMBED_MODEL", "openai/text-embedding-3-small"
    )

    payload = {"model": embed_model, "input": texts}

    resp = _post("/embeddings", payload, _embed_endpoint())

    if resp.status_code != 200:
        raise ValueError(
            f"Embeddings endpoint returned {resp.status_code}: {resp.text[:300]}"
        )

    try:
        # Sort by index to preserve order
        items = sorted(resp.json()["data"], key=lambda x: x["index"])
        return [item["embedding"] for item in items]
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"Unexpected embeddings response: {resp.text[:300]}") from exc
