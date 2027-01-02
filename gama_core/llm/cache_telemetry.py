"""Provider-agnostic prompt-cache usage normalization (pure stdlib, never raises).

Supports DeepSeek (prompt_cache_hit_tokens / prompt_cache_miss_tokens), OpenAI
(prompt_tokens_details.cached_tokens / cached_tokens), Anthropic
(cache_read_input_tokens / cache_creation_input_tokens) and Gemini
(promptTokenCount / candidatesTokenCount) usage shapes.
"""
from __future__ import annotations

import math


def _i(v):
    """Best-effort non-negative int: ignores bools, non-finite, negative, junk."""
    try:
        if isinstance(v, bool):
            return 0
        if isinstance(v, float):
            if not math.isfinite(v):
                return 0
        try:
            fv = float(v)
            if not math.isfinite(fv):
                return 0
        except Exception:
            pass
        iv = int(v)
        if iv < 0:
            return 0
        return iv
    except Exception:
        return 0


def normalize_usage(u):
    """Normalize a provider usage dict without ever raising."""
    out = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "cache_read_tokens": 0,
        "cache_creation_tokens": 0,
        "cache_hit_tokens": 0,
        "prompt_cache_miss_tokens": 0,
        "cached_tokens": 0,
        "cache_hit_pct": 0.0,
    }
    try:
        if not isinstance(u, dict):
            return out
        # --- cache reads / hits (all known aliases) ---
        _ds_hit = _i(u.get("prompt_cache_hit_tokens"))
        _anth_read = _i(u.get("cache_read_input_tokens"))
        _canon_read = _i(u.get("cache_read_tokens"))
        _cached = _i(u.get("cached_tokens"))
        for _dk in ("prompt_tokens_details", "input_tokens_details"):
            _det = u.get(_dk)
            if isinstance(_det, dict):
                _cached = max(_cached, _i(_det.get("cached_tokens")))
        _cached = max(_cached, _i(u.get("cachedContentTokenCount")))
        _creation = max(_i(u.get("cache_creation_input_tokens")),
                        _i(u.get("cache_creation_tokens")))
        _hit = max(_ds_hit, _anth_read, _canon_read, _cached)

        # --- prompt / completion totals ---
        _has_pt = "prompt_tokens" in u and u.get("prompt_tokens") is not None
        if _has_pt:
            _pt = _i(u.get("prompt_tokens"))
        else:
            _has_in = "input_tokens" in u and u.get("input_tokens") is not None
            if _has_in or _anth_read or _creation or _canon_read:
                _pt = _i(u.get("input_tokens")) + _anth_read + _creation
                if _canon_read and not _anth_read:
                    _pt += _canon_read
                if _hit > _pt:
                    # cached-only aliases with no base input: treat hit as total
                    _pt = max(_pt, _hit)
            else:
                _pt = _i(u.get("promptTokenCount"))
                if not _pt and "prompt_tokens" in u:
                    _pt = _i(u.get("prompt_tokens"))
        _ct = _i(u.get("completion_tokens"))
        if not _ct and "completion_tokens" not in u:
            _ct = _i(u.get("output_tokens")) or _i(u.get("candidatesTokenCount"))
        else:
            _ct = max(_ct, _i(u.get("output_tokens")), _i(u.get("candidatesTokenCount")))

        if _pt > 0:
            if _hit > _pt:
                _hit = _pt
        else:
            _hit = 0
        _miss = _i(u.get("prompt_cache_miss_tokens"))
        if not _miss and _pt and _hit:
            _miss = max(0, _pt - _hit)
        _pct = round(100.0 * float(_hit) / float(_pt), 2) if _pt > 0 else 0.0
        out.update({
            "prompt_tokens": _pt,
            "completion_tokens": _ct,
            "cache_read_tokens": _hit,
            "cache_creation_tokens": _creation,
            "cache_hit_tokens": _hit,
            "prompt_cache_miss_tokens": _miss,
            "cached_tokens": _cached,
            "cache_hit_pct": _pct,
        })
    except Exception:
        pass
    return out


def optional_cache_fields(u):
    """Return only non-zero cache telemetry keys (preserves exact usage shapes)."""
    try:
        n = normalize_usage(u)
        out = {}
        if n.get("cache_read_tokens"):
            out["cache_read_tokens"] = int(n["cache_read_tokens"])
        if n.get("cache_creation_tokens"):
            out["cache_creation_tokens"] = int(n["cache_creation_tokens"])
        if n.get("cache_hit_pct"):
            out["cache_hit_pct"] = float(n["cache_hit_pct"])
        return out
    except Exception:
        return {}
