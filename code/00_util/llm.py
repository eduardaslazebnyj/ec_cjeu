"""
Calls to the local Gemma models served by vLLM (OpenAI-compatible API).

Used by 01_commission 05, 08, 12 and 03_matching 02, 03. The server address,
key and model come from environment variables, so the same notebook runs
against any server::

    VLLM_BASE_URL   default http://localhost:8000/v1
    VLLM_API_KEY    default EMPTY
    VLLM_MODEL      default google/gemma-4-31B-it

Every request asks vLLM for structured output: the reply must match the
JSON schema given, so it can be parsed with ``extract_json_object``. Prompts,
schemas and the checks on each field stay in the notebooks.

Typical use::

    config = VLLMConfig.from_env()
    async with make_client(config, concurrency=6) as client:
        reply = await call_vllm(client, config, system=SYSTEM, user=prompt,
                                max_tokens=2000, json_schema=SCHEMA)
    data = extract_json_object(reply["content"])
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

try:
    import httpx
except Exception:  # pragma: no cover - optional dependency
    httpx = None

__all__ = [
    "VLLMConfig", "make_client", "call_vllm", "server_info", "extract_json_object",
    "head_tail_snippet", "read_text_for_llm",
]

DEFAULT_BASE_URL = "http://localhost:8000/v1"
DEFAULT_MODEL = "google/gemma-4-31B-it"


@dataclass(frozen=True)
class VLLMConfig:
    """Where the model runs and how it is called."""

    base_url: str = DEFAULT_BASE_URL
    api_key: str = "EMPTY"
    model: str = DEFAULT_MODEL
    temperature: float = 0.0
    timeout_seconds: float = 3600

    @classmethod
    def from_env(cls, **overrides: Any) -> "VLLMConfig":
        """Read VLLM_BASE_URL, VLLM_API_KEY and VLLM_MODEL; keyword arguments
        override them (e.g. ``model="google/gemma-4-26B-A4B-it"``)."""
        config = cls(
            base_url=os.getenv("VLLM_BASE_URL", DEFAULT_BASE_URL),
            api_key=os.getenv("VLLM_API_KEY", "EMPTY"),
            model=os.getenv("VLLM_MODEL", DEFAULT_MODEL),
        )
        return replace(config, **overrides)

    @property
    def chat_url(self) -> str:
        return f"{self.base_url.rstrip('/')}/chat/completions"

    def describe(self) -> dict[str, Any]:
        """Settings to record with each run (the API key is left out)."""
        return {
            "base_url": self.base_url, "model": self.model,
            "temperature": self.temperature, "timeout_seconds": self.timeout_seconds,
        }


def make_client(config: VLLMConfig, *, concurrency: int = 4) -> "httpx.AsyncClient":
    """An ``httpx.AsyncClient`` sized for ``concurrency`` parallel requests.

    Use it as ``async with make_client(...) as client:``. Limit how many
    requests run at once with an ``asyncio.Semaphore(concurrency)``.
    """
    if httpx is None:
        raise RuntimeError("httpx is not installed.")
    return httpx.AsyncClient(
        timeout=httpx.Timeout(config.timeout_seconds),
        limits=httpx.Limits(
            max_connections=max(concurrency * 2, 8),
            max_keepalive_connections=max(concurrency, 4),
        ),
    )


async def call_vllm(
    client: "httpx.AsyncClient",
    config: VLLMConfig,
    *,
    system: str,
    user: str,
    max_tokens: int,
    json_schema: dict[str, Any] | None = None,
    compact_json: bool = False,
) -> dict[str, Any]:
    """Send one chat request; return the reply text and metadata.

    Returns ``{"content", "finish_reason", "max_tokens", "usage"}``. A
    ``finish_reason`` of ``"length"`` means the reply was cut off at
    ``max_tokens``. ``compact_json`` asks vLLM for JSON without whitespace
    between tokens. Raises on HTTP errors and on empty replies.
    """
    payload: dict[str, Any] = {
        "model": config.model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": config.temperature,
        "max_tokens": int(max_tokens),
    }
    if json_schema is not None:
        payload["structured_outputs"] = {"json": json_schema}
        if compact_json:
            # No whitespace between JSON tokens: a reply cannot fill up with line breaks.
            payload["structured_outputs"]["disable_any_whitespace"] = True

    response = await client.post(
        config.chat_url, json=payload, headers={"Authorization": f"Bearer {config.api_key}"}
    )
    response.raise_for_status()
    body = response.json()

    choices = body.get("choices") or []
    if not choices:
        raise ValueError("vLLM response contains no choices.")
    content = (choices[0].get("message") or {}).get("content")
    if not content:
        raise ValueError("vLLM response contains no message content.")
    return {
        "content": str(content),
        "finish_reason": str(choices[0].get("finish_reason") or ""),
        "max_tokens": int(max_tokens),
        "usage": body.get("usage") or {},
    }


def server_info(config: VLLMConfig, *, timeout_seconds: float = 10) -> dict[str, str]:
    """What the server reports about itself, to record with the results.

    ``served_model`` and ``model_root`` (the weights the name points to) come
    from ``/v1/models``; ``vllm_version`` from vLLM's ``/version``. Values the
    server does not report are ``"unknown"``.
    """
    info = {"served_model": "unknown", "model_root": "unknown", "vllm_version": "unknown"}
    if httpx is None:
        return info
    headers = {"Authorization": f"Bearer {config.api_key}"}
    base = config.base_url.rstrip("/")
    try:
        models = httpx.get(f"{base}/models", headers=headers, timeout=timeout_seconds).json().get("data") or []
        entry = next((m for m in models if m.get("id") == config.model), models[0] if models else {})
        info["served_model"] = str(entry.get("id") or "unknown")
        info["model_root"] = str(entry.get("root") or "unknown")
    except Exception:
        pass
    try:
        root = base[:-3] if base.endswith("/v1") else base
        info["vllm_version"] = str(httpx.get(f"{root}/version", timeout=timeout_seconds).json().get("version") or "unknown")
    except Exception:
        pass
    return info


def extract_json_object(text: Any) -> dict[str, Any]:
    """Parse a model reply as a JSON object.

    If the whole reply is not valid JSON, the part from the first ``{`` to
    the last ``}`` is tried. Raises ``ValueError`` if no object can be read.
    """
    text = "" if text is None else str(text).strip()
    if not text:
        raise ValueError("Empty model response.")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError(f"Could not parse JSON response: {text[:500]}") from None
        try:
            parsed = json.loads(text[start:end + 1])
        except json.JSONDecodeError as exc:
            raise ValueError(f"Could not parse JSON response: {text[:500]}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("Model response is not a JSON object.")
    return parsed


def head_tail_snippet(
    text: str,
    *,
    head_chars: int,
    tail_chars: int,
    omitted_marker: str = "\n\n[... MIDDLE OMITTED ...]\n\n",
    head_label: str = "",
    tail_label: str = "",
) -> tuple[str, bool]:
    """Beginning and end of a long text, for a model that does not need the middle.

    Texts no longer than ``head_chars + tail_chars`` are returned whole.
    Returns ``(snippet, was_shortened)``. The labels are put before each part;
    01_commission/12 uses ``"[BEGINNING OF PROCESSED DOCUMENT]\\n"`` and
    ``"[ENDING OF PROCESSED DOCUMENT]\\n"`` with 15,000 + 10,000 characters,
    05 and 08 use no labels, 50,000 + 50,000 characters and the marker
    ``"\\n\\n[... middle omitted for classification ...]\\n\\n"``.
    """
    if len(text) <= head_chars + tail_chars:
        return text, False
    return (
        head_label + text[:head_chars] + omitted_marker + tail_label + text[-tail_chars:],
        True,
    )


def read_text_for_llm(path: Path | str) -> str:
    """Read an extracted-text file and tighten its whitespace (runs of spaces
    become one, at most one empty line in a row)."""
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
