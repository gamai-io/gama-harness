"""Extracted from gama_harness (_parse_args) into gama_core.text.parse_args; live harness context resolved at call time."""


def _parse_args(harness, raw):
    h = harness
    json = h.json
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        pass
    try:
        i, j = raw.find("{"), raw.rfind("}")
        if i >= 0 and j > i:
            return json.loads(raw[i:j + 1])
    except Exception:
        pass
    return {}

