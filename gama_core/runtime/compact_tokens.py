"""Extracted from gama_harness (_compact_tokens) into gama_core.runtime.compact_tokens; live harness context resolved at call time."""


def _compact_tokens(harness, sid=None):
    h = harness
    CONFIG = h.CONFIG
    _compact_threshold = h._compact_threshold
    _sess_model_get = h._sess_model_get
    os = h.os
    _env = str(os.environ.get("GAMA_COMPACT_TOKENS") or "").strip()
    if _env:
        try:
            return max(2000, int(_env))
        except Exception:
            pass
    try:
        return _compact_threshold(_sess_model_get(sid) or str(CONFIG.get("model") or ""))
    except Exception:
        return 60000

