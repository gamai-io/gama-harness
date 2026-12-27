# -*- coding: utf-8 -*-
"""COMPACTION_POLICY_V1: model-aware context-window and token-budget policy.

Pure stdlib, deterministic fallback. Used by gama_agent.context.budget() and the P2 loop
to decide when to compact history; never calls a model itself.
"""
import hashlib
import json
import os
import re

# Context windows (tokens) for common model families; longest prefix wins.
MODEL_WINDOWS = {
    "deepseek": 128000,
    "deepseek-chat": 128000,
    "deepseek-reasoner": 128000,
    "gpt-4o": 128000,
    "gpt-4.1": 128000,
    "gpt-4": 128000,
    "gpt-5": 240000,
    "gpt-6": 500000,
    "gpt-6.1": 500000,
    "gpt-6.2": 500000,
    "gpt-6.3": 500000,
    "o1": 200000,
    "o3": 200000,
    "o4": 200000,
    "claude": 200000,
    "claude-sonnet-5": 1000000,
    "gemini": 1000000,
    "qwen": 131072,
    "qwen3": 131072,
    "llama": 131072,
    "mistral": 131072,
    "mujo": 32768,
    "lumi-9b": 32768,
    "local": 32768,
}
DEFAULT_WINDOW = 120000
DEFAULT_BUFFER = 0.15
DEFAULT_KEEP_TOKENS = 12000
# OFFICIAL_COMPACT_V1 (OpenCode 2.6.0 parity): 1M-context Claude models auto-compact
# near Anthropic's default (~367k) instead of 850k. Direct OpenAI GPT-6.1+ Sol/Terra
# models use Codex's 500k window (MODEL_WINDOWS gpt-6* entries).
OFFICIAL_CLAUDE_1M_COMPACT_AT = 367000


def _norm_model(model):
    return str(model or "").strip().lower().split("/")[-1]


def window_tokens(model):
    """Return the context window in tokens for a model id (env override allowed)."""
    try:
        env = str(os.environ.get("GAMA_CTX_TOKENS") or "").strip()
        if env.isdigit() and int(env) > 0:
            return int(env)
    except Exception:
        pass
    m = _norm_model(model)
    if not m:
        return DEFAULT_WINDOW
    best = None
    for key, val in MODEL_WINDOWS.items():
        if key in m and (best is None or len(key) > len(best[0])):
            best = (key, val)
    return best[1] if best else DEFAULT_WINDOW


def estimate_tokens(messages):
    """Conservative deterministic token estimate (~4 chars/token) with dedicated media budgets."""
    total = 0
    try:
        import gama_media_read as _MR
    except Exception:
        _MR = None
    for m in (messages or []):
        if not isinstance(m, dict):
            continue
        _c = m.get("content")
        if isinstance(_c, list) and _MR is not None:
            # MEDIA_TOKEN_BUDGET_V1: count text parts as chars; inline media by rolling media estimate
            # instead of counting megabytes of base64 as tokens.
            _media_t = 0
            try:
                _media_t = int(_MR.media_tokens_estimate(_c) or 0)
            except Exception:
                _media_t = 0
            _text_chars = 0
            for _part in _c:
                if isinstance(_part, dict) and str(_part.get("type") or "") in (
                        "image", "image_url", "input_image", "audio", "input_audio", "audio_url",
                        "video", "video_url", "input_video"):
                    continue
                try:
                    _text_chars += len(json.dumps(_part, ensure_ascii=False, default=str))
                except Exception:
                    _text_chars += len(str(_part))
            total += _text_chars + _media_t * 4
        else:
            total += len(str(_c or ""))
        tc = m.get("tool_calls")
        if tc:
            try:
                total += len(json.dumps(tc, ensure_ascii=False, default=str))
            except Exception:
                total += len(str(tc))
        if m.get("role"):
            total += 8
    return max(1, total // 4)


def budget_chars(model="", reserve_tokens=8000, keep_tokens=DEFAULT_KEEP_TOKENS):
    """Character budget for history before compaction; preserves legacy default scale."""
    try:
        env_chars = str(os.environ.get("GAMA_CTX_BUDGET_CHARS") or "").strip()
        if env_chars.isdigit() and int(env_chars) > 0:
            return int(env_chars)
    except Exception:
        pass
    win = window_tokens(model)
    usable = max(4000, int(win - int(reserve_tokens or 0)))
    return max(8000, usable * 4)


def compact_threshold(model="", buffer_ratio=None):
    """Token level at which auto-compaction triggers (before tail keep is subtracted)."""
    m = _norm_model(model)
    win = window_tokens(model)
    explicit = bool(buffer_ratio is not None or str(os.environ.get("GAMA_COMPACT_BUFFER") or "").strip())
    if ("claude" in m) and win >= 1000000 and not explicit:
        return OFFICIAL_CLAUDE_1M_COMPACT_AT
    try:
        buf = float(buffer_ratio if buffer_ratio is not None else os.environ.get("GAMA_COMPACT_BUFFER", str(DEFAULT_BUFFER)))
    except Exception:
        buf = DEFAULT_BUFFER
    buf = max(0.01, min(0.5, buf))
    return max(1, int(win * (1.0 - buf)))


def should_compact(tokens_or_messages, model="", buffer_ratio=None, keep_tokens=None):
    """True when used tokens exceed compact_threshold(model) minus the kept tail."""
    try:
        used = estimate_tokens(tokens_or_messages) if isinstance(tokens_or_messages, (list, tuple)) else int(tokens_or_messages or 0)
        keep = int(keep_tokens if keep_tokens is not None else os.environ.get("GAMA_COMPACT_KEEP_TOKENS", str(DEFAULT_KEEP_TOKENS)) or DEFAULT_KEEP_TOKENS)
        return used >= max(1, compact_threshold(model, buffer_ratio) - max(0, keep))
    except Exception:
        return False


def prompt_cache_key(model="", messages=None, tools=None):
    """Stable hash of model + first system prefix + sorted tool names (no user text/session)."""
    try:
        prefix = ""
        for m in (messages or []):
            if isinstance(m, dict) and m.get("role") == "system" and str(m.get("content") or "").strip():
                prefix = str(m.get("content") or "")[:1200]
                break
        names = []
        for t in (tools or []):
            if isinstance(t, dict):
                fn = t.get("function") if isinstance(t.get("function"), dict) else t
                n = str(fn.get("name") or "")
                if n:
                    names.append(n)
        raw = "%s|%s|%s" % (str(model or ""), sorted(set(names)), prefix)
        return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:32]
    except Exception:
        return ""


def _selftest():
    assert window_tokens("deepseek-v4.1-flash") == 128000
    assert window_tokens("mujo-9b") == 32768
    msg = [{"role": "user", "content": "x" * 4000}]
    assert estimate_tokens(msg) == 1001 or estimate_tokens(msg) >= 1000
    assert should_compact(120000, "deepseek") is True
    assert should_compact(1000, "deepseek") is False
    assert compact_threshold("claude-sonnet-5") == 367000
    assert window_tokens("gpt-6.1-sol") == 500000
    assert window_tokens("gpt-6.1-terra") == 500000
    assert len(prompt_cache_key("m", [{"role": "system", "content": "S"}], [{"function": {"name": "b"}}, {"function": {"name": "a"}}])) == 32
    return True


if __name__ == "__main__":
    print(json.dumps({"ok": _selftest(), "window_deepseek": window_tokens("deepseek-v4.1-flash")}))
