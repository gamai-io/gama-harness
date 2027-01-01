"""Extracted from gama_harness (_compact_threshold) into gama_core.runtime.compact_threshold; live harness context resolved at call time."""


def _compact_threshold(harness, model=None):
    """Token threshold = 50% of window (measured: window-15k is unreachable for real messages).

    CTX_AUDIT_2026-11-30: 49,000 tok needed 245 messages (> HIST_MAX 200) -> threshold dead.
    32,000 (0.5x64k) is reached at ~32 real messages and leaves 32k for step tool results.
    """
    h = harness
    _context_window = h._context_window
    os = h.os
    _win = _context_window(model)
    _ms = str(model or "").lower()
    if ("claude" in _ms) and _win >= 1000000 and not str(os.environ.get("GAMA_COMPACT_PCT") or "").strip():
        # OFFICIAL_COMPACT_V1 (OpenCode 2.6.0 parity): Anthropic 1M default auto-compact ~367k
        return 367000
    try:
        _pct = float(os.environ.get("GAMA_COMPACT_PCT", "0.8"))
    except Exception:
        _pct = 0.8
    return max(2000, int(_win * max(0.2, min(0.95, _pct))))

