"""Extracted from gama_harness (_reason_from_payload) into gama_core.llm.reason_from_payload; live harness context resolved at call time."""


def _reason_from_payload(harness, obj):
    """REASON_FIELD_V1: reasoning text from provider payloads/deltas.
    DeepSeek direct uses reasoning_content; OpenRouter/DeepSeek V4.1 and others stream
    `reasoning` (+ reasoning_details). Accept all, prefer reasoning_content to avoid dupes."""
    h = harness
    try:
        if not isinstance(obj, dict):
            return None
        v = obj.get("reasoning_content")
        if isinstance(v, str) and v:
            return v
        v = obj.get("reasoning")
        if isinstance(v, str) and v:
            return v
        rd = obj.get("reasoning_details")
        if isinstance(rd, list):
            parts = []
            for x in rd:
                if isinstance(x, dict):
                    t = x.get("text")
                    if isinstance(t, str) and t:
                        parts.append(t)
            if parts:
                return "".join(parts)
    except Exception:
        pass
    return None

