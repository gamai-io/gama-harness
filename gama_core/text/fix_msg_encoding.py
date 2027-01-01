"""Extracted from gama_harness (_fix_msg_encoding) into gama_core.text.fix_msg_encoding; live harness context resolved at call time."""


def _fix_msg_encoding(harness, msg):
    """Popravi content/reasoning_content u LLM poruci (free/OpenRouter mojibake).
    REASON_FIELD_V1: also normalize provider `reasoning` -> `reasoning_content`."""
    h = harness
    _decode_llm_text = h._decode_llm_text
    _reason_from_payload = h._reason_from_payload
    if not isinstance(msg, dict):
        return msg
    for _k in ("content", "reasoning_content", "reasoning"):
        if _k in msg:
            try:
                msg[_k] = _decode_llm_text(msg[_k])
            except Exception:
                pass
    try:
        if not msg.get("reasoning_content"):
            _ry = _reason_from_payload(msg)
            if _ry:
                msg["reasoning_content"] = _decode_llm_text(_ry)
    except Exception:
        pass
    return msg

