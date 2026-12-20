"""OpenAI-compatible streaming client for Strata local inference."""
from __future__ import annotations

import json
import os
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

DEFAULT_STRATA_URL = os.environ.get("STRATA_API_BASE", "http://127.0.0.1:8080/v1")


@dataclass
class ChatResult:
    content: str = ""
    reasoning: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    finish_reason: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    ttft_s: float = 0.0
    total_s: float = 0.0


def get_active_model(base_url: str = DEFAULT_STRATA_URL, timeout: int = 10) -> str:
    with urllib.request.urlopen(f"{base_url.rstrip('/')}/models", timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    models = data.get("data") or []
    if not models:
        raise RuntimeError(f"No models active at {base_url}/models")
    return str(models[0]["id"])


def stream_chat(
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    model: str | None = None,
    base_url: str = DEFAULT_STRATA_URL,
    temperature: float = 0.3,
    max_tokens: int = 4096,
    timeout: int = 300,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> ChatResult:
    """Stream chat completion from Strata, assembling text, reasoning, and tool_calls."""
    model_id = model or get_active_model(base_url)
    payload: dict[str, Any] = {
        "model": model_id,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if tools:
        payload["tools"] = tools

    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    t0 = time.monotonic()
    ttft = 0.0
    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    tc_map: dict[int, dict[str, Any]] = {}
    finish_reason = ""
    prompt_tokens = 0
    completion_tokens = 0

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("data: "):
                continue
            body = line[6:]
            if body == "[DONE]":
                break
            chunk = json.loads(body)
            usage = chunk.get("usage")
            if isinstance(usage, dict):
                prompt_tokens = int(usage.get("prompt_tokens", prompt_tokens) or 0)
                completion_tokens = int(usage.get("completion_tokens", completion_tokens) or 0)
            choices = chunk.get("choices") or []
            if not choices:
                continue
            c0 = choices[0]
            if c0.get("finish_reason"):
                finish_reason = str(c0["finish_reason"])
            delta = c0.get("delta") or {}

            r_tok = delta.get("reasoning_content") or ""
            if r_tok:
                if not ttft:
                    ttft = time.monotonic() - t0
                reasoning_parts.append(r_tok)
                if on_event:
                    on_event({"type": "reasoning_delta", "delta": r_tok})

            c_tok = delta.get("content") or ""
            if c_tok:
                if not ttft:
                    ttft = time.monotonic() - t0
                content_parts.append(c_tok)
                if on_event:
                    on_event({"type": "content_delta", "delta": c_tok})

            for tc in delta.get("tool_calls") or []:
                idx = int(tc.get("index", 0))
                slot = tc_map.setdefault(
                    idx,
                    {"id": tc.get("id") or f"call_{idx}", "type": "function", "function": {"name": "", "arguments": ""}},
                )
                if tc.get("id"):
                    slot["id"] = tc["id"]
                fn = tc.get("function") or {}
                if fn.get("name"):
                    slot["function"]["name"] += fn["name"]
                if fn.get("arguments"):
                    slot["function"]["arguments"] += fn["arguments"]

    ordered_tcs = [tc_map[k] for k in sorted(tc_map)]
    return ChatResult(
        content="".join(content_parts),
        reasoning="".join(reasoning_parts),
        tool_calls=ordered_tcs,
        finish_reason=finish_reason,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        ttft_s=round(ttft, 3),
        total_s=round(time.monotonic() - t0, 3),
    )
