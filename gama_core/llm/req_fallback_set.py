"""Extracted from gama_harness (_req_fallback_set) into gama_core.llm.req_fallback_set; live harness context resolved at call time."""


def _req_fallback_set(harness, body):
    h = harness
    _REQ_FALLBACK_MODEL_V = h._REQ_FALLBACK_MODEL_V
    try:
        v = str((body or {}).get("fallback_model") or "").strip()
        if len(v) > 120 or any(ord(ch) < 32 for ch in v):
            v = ""
        _REQ_FALLBACK_MODEL_V.set(v or None)
    except Exception:
        pass

