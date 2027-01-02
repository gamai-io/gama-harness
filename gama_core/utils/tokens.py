# -*- coding: utf-8 -*-
"""TOKEN_ACCOUNTING_V1: one estimator for budgets and logging.

chars/4 is rough, but better than `len(str())`; if tiktoken is available, use it.
Batch 172: cache the tiktoken encoder (module-level, locked), configurable
chars-per-token fallback and estimator mode, structured message counting.
"""
import json
import os
import threading

_ENC_LOCK = threading.Lock()
_ENCODER = None


def _estimator_mode():
    try:
        v = str(os.environ.get("GAMA_TOKEN_ESTIMATOR") or "auto").strip().lower()
    except Exception:
        return "auto"
    if v in ("auto", "tiktoken", "heuristic"):
        return v
    return "auto"


def _chars_per_tok():
    try:
        raw = os.environ.get("GAMA_TOKEN_CHARS_PER_TOK")
        if raw is None or str(raw).strip() == "":
            return 4.0
        v = float(str(raw).strip())
        if v <= 0:
            return 4.0
        return v
    except Exception:
        return 4.0


def _heuristic_count(s):
    try:
        n = int(len(s) / _chars_per_tok())
    except Exception:
        n = len(s) // 4
    return max(1, n)


def _get_encoder():
    """Return cached tiktoken encoder (cl100k_base) or None. Never raises."""
    global _ENCODER
    if _ENCODER is not None:
        return _ENCODER
    with _ENC_LOCK:
        if _ENCODER is not None:
            return _ENCODER
        try:
            import tiktoken
            _ENCODER = tiktoken.get_encoding("cl100k_base")
        except Exception:
            return None
        return _ENCODER


def count(text):
    s = str(text or "")
    mode = _estimator_mode()
    if mode == "heuristic":
        return _heuristic_count(s)
    if mode in ("auto", "tiktoken"):
        enc = _get_encoder()
        if enc is not None:
            try:
                return len(enc.encode(s, disallowed_special=()))
            except Exception:
                if mode == "tiktoken":
                    return _heuristic_count(s)
        elif mode == "tiktoken":
            return _heuristic_count(s)
    return _heuristic_count(s)


def _media_estimate(obj):
    try:
        mod = None
        try:
            import gama_media_read as mod
        except Exception:
            try:
                from gama_core.media import media_read as mod
            except Exception:
                mod = None
        if mod is not None:
            fn = getattr(mod, "media_tokens_estimate", None)
            if callable(fn):
                try:
                    return max(0, int(fn(obj) or 0))
                except Exception:
                    return 0
    except Exception:
        pass
    return 0


def _content_count(content):
    if content is None:
        return 0
    if isinstance(content, str):
        return count(content)
    if isinstance(content, (bytes, bytearray)):
        try:
            return count(content.decode("utf-8", "replace"))
        except Exception:
            return 0
    if isinstance(content, (list, tuple)):
        total = 0
        for part in content:
            total += _part_count(part)
        return total
    if isinstance(content, dict):
        return _part_count(content)
    try:
        return count(str(content))
    except Exception:
        return 0


def _part_count(part):
    if isinstance(part, str):
        return count(part)
    if not isinstance(part, dict):
        try:
            return count(str(part))
        except Exception:
            return 0
    mt = _media_estimate(part)
    if mt:
        total = mt
        txt = part.get("text")
        if isinstance(txt, str) and txt:
            total += count(txt)
        return total
    txt = part.get("text")
    if isinstance(txt, str):
        return count(txt)
    try:
        return count(json.dumps(part, ensure_ascii=False, default=str))
    except Exception:
        return count(str(part))


def _tools_tokens(tools):
    if not tools:
        return 0
    try:
        blob = json.dumps(tools, ensure_ascii=False, default=str)
    except Exception:
        try:
            blob = str(tools)
        except Exception:
            return 0
    try:
        return max(1, int(len(blob) / _chars_per_tok()))
    except Exception:
        return max(1, len(blob) // 4)


def messages(messages, model="", tools=None):
    try:
        msgs = messages if messages is not None else []
        total = 0
        for m in msgs:
            if isinstance(m, dict):
                total += 8  # per-message role/template overhead
                role = m.get("role")
                if role:
                    total += count(str(role))
                name = m.get("name")
                if name:
                    total += count(str(name))
                total += _content_count(m.get("content"))
                tc = m.get("tool_calls")
                if tc:
                    try:
                        total += count(json.dumps(tc, ensure_ascii=False, default=str, sort_keys=True))
                    except Exception:
                        total += count(str(tc))
            elif m is not None:
                try:
                    total += count(str(m))
                except Exception:
                    pass
        total += _tools_tokens(tools)
        return max(0, int(total))
    except Exception:
        return 0


def limit(model=""):
    try:
        return int(os.environ.get("GAMA_CTX_TOKENS") or "120000")
    except Exception:
        return 120000


def budget_chars(model=""):
    return int(limit(model) * 0.8 * 4)
