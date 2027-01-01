"""Extracted from gama_harness (_conv_mem_tokens) into gama_core.memory.conv_mem_tokens; live harness context resolved at call time."""


def _conv_mem_tokens(harness, text):
    h = harness
    _CONV_MEM_STOP = h._CONV_MEM_STOP
    _re = h._re
    try:
        return [t for t in _re.findall(r"[0-9A-Za-z\u00C0-\u024F]{3,}", str(text or "").lower())
                if t not in _CONV_MEM_STOP]
    except Exception:
        return []

