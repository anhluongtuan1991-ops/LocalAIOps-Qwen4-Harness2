"""Qwen4 Tokenizer & Runtime Context Budget Discovery (C05-A).

Uses actual Qwen4 ByteLevel BPE artifacts (`vocab.json`, `merges.txt`, `tokenizer.json`)
and ChatML template when present on disk (`mode="EXACT"`), or a conservative upper-bound
estimator (`mode="ESTIMATED"`) when tokenizer artifacts are unavailable, or `"UNKNOWN"`
if input cannot be serialized. Never fabricates token counts.
"""
from __future__ import annotations

import json
import os
import time
import unicodedata
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Any

DEFAULT_TOKENIZER_DIR = Path(
    os.environ.get(
        "AIOPS_QWEN4_TOKENIZER_DIR",
        "/data/strata/models/qwen4-35b-a3b/main/compact/pack/tokenizer",
    )
)
DEFAULT_STRATA_MODELS_URL = os.environ.get("AIOPS_STRATA_MODELS_URL", "http://127.0.0.1:8080/v1/models")
DEFAULT_FALLBACK_CONTEXT_LIMIT = 262144
DEFAULT_FALLBACK_OUTPUT_RESERVE = 16384

_RUNTIME_CTX_CACHE: dict[tuple[str, str], dict[str, Any]] = {}
DEFAULT_ACTIVE_MODEL_ID = os.environ.get("AIOPS_LEARNING_MODEL", "qwen4-35b-a3b-compact")


def _bytes_to_unicode() -> dict[int, str]:
    bs = (
        list(range(ord("!"), ord("~") + 1))
        + list(range(ord("¡"), ord("¬") + 1))
        + list(range(ord("®"), ord("ÿ") + 1))
    )
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return dict(zip(bs, [chr(c) for c in cs]))


_BYTE_ENCODER = _bytes_to_unicode()


def _qwen_pretokenize(text: str) -> list[str]:
    """Pure-Python approximation of LLAMA_VOCAB_PRE_TYPE_QWEN35 pre-tokenizer."""
    tokens: list[str] = []
    n = len(text)
    i = 0
    contractions = ("'s", "'S", "'t", "'T", "'re", "'RE", "'ve", "'VE", "'m", "'M", "'ll", "'LL", "'d", "'D")
    while i < n:
        matched_c = False
        for c in contractions:
            if text.startswith(c, i):
                tokens.append(c)
                i += len(c)
                matched_c = True
                break
        if matched_c:
            continue

        ch = text[i]
        cat = unicodedata.category(ch)
        if cat[0] in ("L", "M"):
            j = i + 1
            while j < n and unicodedata.category(text[j])[0] in ("L", "M"):
                j += 1
            tokens.append(text[i:j])
            i = j
        elif cat[0] == "N":
            tokens.append(ch)
            i += 1
        elif ch in "\r\n":
            j = i + 1
            while j < n and text[j] in "\r\n":
                j += 1
            tokens.append(text[i:j])
            i = j
        elif ch.isspace():
            j = i + 1
            while j < n and text[j].isspace() and text[j] not in "\r\n":
                j += 1
            if j < n and text[j] not in "\r\n":
                nxt_cat = unicodedata.category(text[j])[0]
                if nxt_cat in ("L", "M"):
                    if j - i == 1:
                        k = j + 1
                        while k < n and unicodedata.category(text[k])[0] in ("L", "M"):
                            k += 1
                        tokens.append(text[i:k])
                        i = k
                        continue
                elif nxt_cat != "N" and not text[j].isspace():
                    if j - i == 1:
                        k = j + 1
                        while k < n and not text[k].isspace() and unicodedata.category(text[k])[0] not in ("L", "M", "N"):
                            k += 1
                        while k < n and text[k] in "\r\n":
                            k += 1
                        tokens.append(text[i:k])
                        i = k
                        continue
            if j - i > 1 and j < n and not text[j].isspace():
                tokens.append(text[i : j - 1])
                i = j - 1
            else:
                tokens.append(text[i:j])
                i = j
        else:
            j = i + 1
            while j < n and not text[j].isspace() and unicodedata.category(text[j])[0] not in ("L", "M", "N"):
                j += 1
            while j < n and text[j] in "\r\n":
                j += 1
            tokens.append(text[i:j])
            i = j
    return tokens


class Qwen4BPETokenizer:
    def __init__(self, tok_dir: Path) -> None:
        self.tok_dir = tok_dir
        vocab_path = tok_dir / "vocab.json"
        merges_path = tok_dir / "merges.txt"
        self.encoder: dict[str, int] = json.loads(vocab_path.read_text(encoding="utf-8"))
        bpe_ranks: dict[tuple[str, str], int] = {}
        with merges_path.open("r", encoding="utf-8") as fh:
            for idx, line in enumerate(fh):
                line = line.rstrip("\r\n")
                if not line or line.startswith("#"):
                    continue
                parts = line.split(" ")
                if len(parts) == 2:
                    bpe_ranks[(parts[0], parts[1])] = idx
        self.bpe_ranks = bpe_ranks
        self.cache: dict[str, list[str]] = {}

    def _bpe(self, token: str) -> list[str]:
        if token in self.cache:
            return self.cache[token]
        word = tuple(token)
        if len(word) <= 1:
            return list(word)
        pairs = {(word[i], word[i + 1]) for i in range(len(word) - 1)}
        while pairs:
            bigram = min(pairs, key=lambda p: self.bpe_ranks.get(p, float("inf")))
            if bigram not in self.bpe_ranks:
                break
            first, second = bigram
            new_word: list[str] = []
            i = 0
            while i < len(word):
                try:
                    j = word.index(first, i)
                    new_word.extend(word[i:j])
                    i = j
                except ValueError:
                    new_word.extend(word[i:])
                    break
                if i < len(word) - 1 and word[i] == first and word[i + 1] == second:
                    new_word.append(first + second)
                    i += 2
                else:
                    new_word.append(word[i])
                    i += 1
            word = tuple(new_word)
            if len(word) == 1:
                break
            pairs = {(word[i], word[i + 1]) for i in range(len(word) - 1)}
        out = list(word)
        if len(self.cache) < 50000:
            self.cache[token] = out
        return out

    def count_text_tokens(self, text: str) -> int:
        if not text:
            return 0
        total = 0
        for piece in _qwen_pretokenize(text):
            encoded = "".join(_BYTE_ENCODER[b] for b in piece.encode("utf-8"))
            if encoded in self.encoder:
                total += 1
            else:
                total += len(self._bpe(encoded))
        return total

    def count_chat_messages(self, messages: list[dict[str, Any]]) -> int:
        # Pure-Python Qwen4 BPE + ChatML framing WITHOUT baked-in safety margin (C05-01).
        total = 0
        for msg in messages:
            role = str(msg.get("role") or "user")
            content = str(msg.get("content") or "")
            total += 4 + self.count_text_tokens(role) + self.count_text_tokens(content)
        total += 4
        return total


@lru_cache(maxsize=2)
def _load_tokenizer(tok_dir_str: str) -> Qwen4BPETokenizer | None:
    p = Path(tok_dir_str)
    if (p / "vocab.json").is_file() and (p / "merges.txt").is_file():
        try:
            return Qwen4BPETokenizer(p)
        except Exception:
            return None
    return None


def get_runtime_context_capability(*, force_refresh: bool = False, model_id: str | None = None) -> dict[str, Any]:
    """C05-P1-1: Query Strata /v1/models for the active model_id; env/missing-field/fallback are unverified."""
    eff_model = (model_id or DEFAULT_ACTIVE_MODEL_ID).strip()
    models_url = os.environ.get("AIOPS_STRATA_MODELS_URL", DEFAULT_STRATA_MODELS_URL)
    out_res = int(os.environ.get("AIOPS_OUTPUT_RESERVE_TOKENS", str(DEFAULT_FALLBACK_OUTPUT_RESERVE)))

    env_ctx = os.environ.get("AIOPS_CONTEXT_LIMIT")
    if env_ctx and env_ctx.isdigit():
        ctx = int(env_ctx)
        return {
            "model_id": eff_model,
            "context_limit": ctx,
            "output_reserve": min(out_res, max(0, ctx - 1)),
            "source": "env_override",
            "context_verified": False,
        }

    cache_key = (models_url, eff_model)
    now = time.monotonic()
    cached = _RUNTIME_CTX_CACHE.get(cache_key)
    if not force_refresh and cached and (now - cached["ts"]) < 60.0:
        return dict(cached["val"])

    try:
        with urllib.request.urlopen(models_url, timeout=2.0) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
        models = data.get("data") or []
        matched = next((m for m in models if isinstance(m, dict) and str(m.get("id") or "") == eff_model), None)
        if matched is None:
            return {
                "model_id": eff_model,
                "context_limit": DEFAULT_FALLBACK_CONTEXT_LIMIT,
                "output_reserve": min(out_res, DEFAULT_FALLBACK_CONTEXT_LIMIT - 1),
                "source": "model_not_found_in_v1_models",
                "context_verified": False,
            }
        raw_ctx = (matched.get("limit") or {}).get("context") or matched.get("context_length") or matched.get("max_model_len")
        if not isinstance(raw_ctx, (int, float)) or int(raw_ctx) <= 0:
            return {
                "model_id": eff_model,
                "context_limit": DEFAULT_FALLBACK_CONTEXT_LIMIT,
                "output_reserve": min(out_res, DEFAULT_FALLBACK_CONTEXT_LIMIT - 1),
                "source": "v1_models_missing_context_field",
                "context_verified": False,
            }
        ctx = int(raw_ctx)
        val = {
            "model_id": eff_model,
            "context_limit": ctx,
            "output_reserve": min(out_res, max(0, ctx - 1)),
            "source": "strata_v1_models",
            "context_verified": True,
        }
        _RUNTIME_CTX_CACHE[cache_key] = {"ts": now, "val": val}
        return dict(val)
    except Exception:
        pass

    return {
        "model_id": eff_model,
        "context_limit": DEFAULT_FALLBACK_CONTEXT_LIMIT,
        "output_reserve": min(out_res, DEFAULT_FALLBACK_CONTEXT_LIMIT - 1),
        "source": "fallback_unverified",
        "context_verified": False,
    }


def _conservative_estimate_chat_tokens(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> int:
    """C05-P1-2: Proven ByteLevel BPE upper bound over full serialized request (messages + structured tools)."""
    total = 64
    for m in messages:
        # Serialize entire message object so tool_calls, tool_call_id, attachments, and metadata are all counted
        serialized = json.dumps(m, ensure_ascii=False)
        total += len(serialized.encode("utf-8", errors="replace")) + 32
    if tools:
        total += len(json.dumps(tools, ensure_ascii=False).encode("utf-8", errors="replace")) + 64
    return total


def count_chat_tokens(
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    context_limit: int | None = None,
    output_reserve: int | None = None,
    model_id: str | None = None,
) -> dict[str, Any]:
    """C05-P1-1/C05-P1-2: Separate token_estimate, safety_bound, output_reserve, effective_context, available_input_budget."""
    cap = get_runtime_context_capability(model_id=model_id)
    ctx_lim = int(context_limit if context_limit is not None else cap["context_limit"])
    out_res = int(output_reserve if output_reserve is not None else cap["output_reserve"])
    ctx_verified = bool(cap.get("context_verified", False)) and (context_limit is None)

    if not isinstance(messages, list):
        avail_raw = max(0, ctx_lim - out_res)
        return {
            "token_estimate": 0,
            "token_count": 0,
            "tokens": 0,
            "safety_bound": 0,
            "safety_margin": 0,
            "output_reserve": out_res,
            "effective_context": ctx_lim,
            "context_limit": ctx_lim,
            "available_input_budget": avail_raw,
            "available_input_tokens": avail_raw,
            "mode": "UNKNOWN",
            "tokenizer_impl": "none",
            "context_verified": ctx_verified,
            "context_source": cap["source"],
            "fits": False,
        }

    tok_dir = os.environ.get("AIOPS_QWEN4_TOKENIZER_DIR", str(DEFAULT_TOKENIZER_DIR))
    tok = _load_tokenizer(tok_dir)
    if tok is not None:
        try:
            n_tok = tok.count_chat_messages(messages)
            # Include any structured fields (tool_calls, attachments, etc.) and tool schemas
            extra_struct = []
            for m in messages:
                extra = {k: v for k, v in m.items() if k not in ("role", "content")}
                if extra:
                    extra_struct.append(extra)
            if extra_struct:
                n_tok += tok.count_text_tokens(json.dumps(extra_struct, ensure_ascii=False))
            if tools:
                n_tok += tok.count_text_tokens(json.dumps(tools, ensure_ascii=False)) + 32
            bound = max(64, int(n_tok * 0.04) + 32)
            avail_in = max(0, ctx_lim - out_res - bound)
            return {
                "token_estimate": n_tok,
                "token_count": n_tok,
                "tokens": n_tok,
                "safety_bound": bound,
                "safety_margin": bound,
                "output_reserve": out_res,
                "effective_context": ctx_lim,
                "context_limit": ctx_lim,
                "available_input_budget": avail_in,
                "available_input_tokens": avail_in,
                "mode": "ESTIMATED",
                "tokenizer_impl": "pure_python_qwen4_bpe",
                "context_verified": ctx_verified,
                "context_source": cap["source"],
                "fits": (n_tok <= avail_in),
            }
        except Exception:
            pass

    est = _conservative_estimate_chat_tokens(messages, tools=tools)
    bound = 0  # already 1-byte/token upper bound over full serialized JSON
    avail_in = max(0, ctx_lim - out_res - bound)
    return {
        "token_estimate": est,
        "token_count": est,
        "tokens": est,
        "safety_bound": bound,
        "safety_margin": bound,
        "output_reserve": out_res,
        "effective_context": ctx_lim,
        "context_limit": ctx_lim,
        "available_input_budget": avail_in,
        "available_input_tokens": avail_in,
        "mode": "ESTIMATED",
        "tokenizer_impl": "utf8_byte_upper_bound",
        "context_verified": ctx_verified,
        "context_source": cap["source"],
        "fits": (est <= avail_in),
    }
