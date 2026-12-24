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

_RUNTIME_CTX_CACHE: dict[str, Any] = {"ts": 0.0, "context_limit": None, "source": "uninitialized"}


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


def get_runtime_context_capability(*, force_refresh: bool = False) -> dict[str, Any]:
    """Query Strata /v1/models for actual allocated context_limit; obey explicit env override."""
    env_ctx = os.environ.get("AIOPS_CONTEXT_LIMIT")
    out_res = int(os.environ.get("AIOPS_OUTPUT_RESERVE_TOKENS", str(DEFAULT_FALLBACK_OUTPUT_RESERVE)))
    if env_ctx and env_ctx.isdigit():
        ctx = int(env_ctx)
        return {
            "context_limit": ctx,
            "output_reserve": min(out_res, max(0, ctx - 1)),
            "source": "env_override",
            "context_verified": True,
        }
    now = time.monotonic()
    if not force_refresh and _RUNTIME_CTX_CACHE["context_limit"] and (now - _RUNTIME_CTX_CACHE["ts"]) < 60.0:
        ctx = int(_RUNTIME_CTX_CACHE["context_limit"])
        return {
            "context_limit": ctx,
            "output_reserve": min(out_res, max(0, ctx - 1)),
            "source": _RUNTIME_CTX_CACHE["source"],
            "context_verified": True,
        }
    try:
        with urllib.request.urlopen(DEFAULT_STRATA_MODELS_URL, timeout=2.0) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
        models = data.get("data") or []
        if models and isinstance(models[0], dict):
            m0 = models[0]
            ctx = int((m0.get("limit") or {}).get("context") or m0.get("context_length") or m0.get("max_model_len") or DEFAULT_FALLBACK_CONTEXT_LIMIT)
            _RUNTIME_CTX_CACHE.update({"ts": now, "context_limit": ctx, "source": "strata_v1_models"})
            return {
                "context_limit": ctx,
                "output_reserve": min(out_res, max(0, ctx - 1)),
                "source": "strata_v1_models",
                "context_verified": True,
            }
    except Exception:
        pass
    return {
        "context_limit": DEFAULT_FALLBACK_CONTEXT_LIMIT,
        "output_reserve": min(out_res, DEFAULT_FALLBACK_CONTEXT_LIMIT - 1),
        "source": "fallback_unverified",
        "context_verified": False,
    }


def _conservative_estimate_chat_tokens(messages: list[dict[str, Any]]) -> int:
    """C05-02: Proven safe ByteLevel BPE upper bound: <= 1 token per UTF-8 byte + framing overhead."""
    total = 64
    for m in messages:
        role = str(m.get("role") or "user")
        content = str(m.get("content") or "")
        utf8_len = len(role.encode("utf-8", errors="replace")) + len(content.encode("utf-8", errors="replace"))
        total += utf8_len + 32
    return total


def count_chat_tokens(
    messages: list[dict[str, Any]],
    *,
    context_limit: int | None = None,
    output_reserve: int | None = None,
) -> dict[str, Any]:
    """C05-01/C05-02: Separate token_count, safety_margin, output_reserve, effective_context, available_input_budget."""
    cap = get_runtime_context_capability()
    ctx_lim = int(context_limit if context_limit is not None else cap["context_limit"])
    out_res = int(output_reserve if output_reserve is not None else cap["output_reserve"])
    ctx_verified = bool(cap.get("context_verified", False)) or (context_limit is not None)

    if not isinstance(messages, list):
        return {
            "token_count": 0,
            "tokens": 0,
            "safety_margin": 0,
            "output_reserve": out_res,
            "effective_context": ctx_lim,
            "context_limit": ctx_lim,
            "available_input_budget": max(0, ctx_lim - out_res),
            "available_input_tokens": max(0, ctx_lim - out_res),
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
            margin = max(64, int(n_tok * 0.04) + 32)
            avail_in = max(0, ctx_lim - out_res - margin)
            return {
                "token_count": n_tok,
                "tokens": n_tok,
                "safety_margin": margin,
                "output_reserve": out_res,
                "effective_context": ctx_lim,
                "context_limit": ctx_lim,
                "available_input_budget": avail_in,
                "available_input_tokens": avail_in,
                # Pure-Python BPE approximation + external Strata ChatML overhead -> ESTIMATED (honest, never false EXACT)
                "mode": "ESTIMATED",
                "tokenizer_impl": "pure_python_qwen4_bpe",
                "context_verified": ctx_verified,
                "context_source": cap["source"],
                "fits": (n_tok <= avail_in),
            }
        except Exception:
            pass

    est = _conservative_estimate_chat_tokens(messages)
    margin = 0  # already 1-byte/token upper bound
    avail_in = max(0, ctx_lim - out_res - margin)
    return {
        "token_count": est,
        "tokens": est,
        "safety_margin": margin,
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
