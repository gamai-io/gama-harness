"""Batch 197: pure compaction threshold/guard policy helpers."""
from __future__ import annotations

import os


def pct_trigger_from_env(env=None, default=80.0):
    env = os.environ if env is None else env
    raw = env.get("GAMA_COMPACT_PCT")
    if raw is None or str(raw).strip() == "":
        return float(default)
    try:
        v = float(raw)
    except Exception:
        return float(default)
    if v <= 1.0:
        v = v * 100.0
    if v < 20.0:
        v = 20.0
    if v > 95.0:
        v = 95.0
    return v


def cooldown_from_env(env=None, default=60.0):
    env = os.environ if env is None else env
    try:
        v = float(env.get("GAMA_COMPACT_COOLDOWN_S", str(default)))
        if v != v or v in (float("inf"), float("-inf")):
            return float(default)
        return max(0.0, min(3600.0, v))
    except Exception:
        return float(default)


def min_new_msgs_from_env(env=None, default=2):
    env = os.environ if env is None else env
    raw = env.get("GAMA_COMPACT_MIN_NEW_MESSAGES")
    if raw is None or str(raw).strip() == "":
        raw = env.get("GAMA_COMPACT_MIN_NEW_MSGS")
    if raw is None or str(raw).strip() == "":
        raw = env.get("GAMA_COMPACT_MIN_NEW")
    if raw is None or str(raw).strip() == "":
        return int(default)
    try:
        v = int(str(raw).strip())
        return max(0, min(100, v))
    except Exception:
        return int(default)


def inflight_ttl_from_env(env=None, default=120.0):
    env = os.environ if env is None else env
    try:
        v = float(env.get("GAMA_COMPACT_INFLIGHT_TTL_S", str(default)))
        if v != v or v in (float("inf"), float("-inf")):
            return float(default)
        return max(0.0, min(900.0, v))
    except Exception:
        return float(default)


def decide_compact(msg_count, tokens, pct, after_n, token_threshold, force=False,
                   keep_last=20, min_messages=21, pct_trigger=80.0):
    """Return deterministic compaction decision preserving legacy trigger rules."""
    try:
        n = int(msg_count)
    except Exception:
        n = 0
    try:
        toks = int(tokens)
    except Exception:
        toks = 0
    try:
        p = float(pct)
    except Exception:
        p = 0.0
    try:
        n_thr = int(after_n)
    except Exception:
        n_thr = 30
    try:
        t_thr = int(token_threshold)
    except Exception:
        t_thr = 0
    try:
        keep = max(0, int(keep_last))
    except Exception:
        keep = 20
    try:
        min_msgs = max(0, int(min_messages))
    except Exception:
        min_msgs = 21
    if not force and not (n > n_thr or toks > t_thr or p >= float(pct_trigger)):
        return {"should_compact": False, "reason": "below_threshold", "keep_last": keep,
                "drop_count": 0, "post_count": min(n, keep), "threshold": t_thr,
                "pct_trigger": float(pct_trigger)}
    if n <= min_msgs:
        return {"should_compact": False, "reason": "too_few", "keep_last": keep,
                "drop_count": 0, "post_count": min(n, keep), "threshold": t_thr,
                "pct_trigger": float(pct_trigger)}
    if force:
        reason = "force"
    elif n > n_thr:
        reason = "count"
    elif toks > t_thr:
        reason = "tokens"
    else:
        reason = "pressure"
    return {"should_compact": True, "reason": reason, "keep_last": keep,
            "drop_count": max(0, n - keep), "post_count": min(n, keep),
            "threshold": t_thr, "pct_trigger": float(pct_trigger)}
