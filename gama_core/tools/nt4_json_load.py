"""Extracted from gama_harness (_nt4_json_load) into gama_core.tools.nt4_json_load; live harness context resolved at call time."""


def _nt4_json_load(harness, path, default):
    h = harness
    json = h.json
    os = h.os
    try:
        if os.path.exists(path):
            _d = json.load(open(path, encoding="utf-8"))
            return _d if _d is not None else default
    except Exception:
        pass
    return default

