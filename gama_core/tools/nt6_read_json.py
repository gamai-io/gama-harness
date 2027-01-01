"""Extracted from gama_harness (_nt6_read_json) into gama_core.tools.nt6_read_json; live harness context resolved at call time."""


def _nt6_read_json(harness, path, default):
    h = harness
    json = h.json
    try:
        with open(path, "r", encoding="utf-8") as _f:
            _v = json.load(_f)
        return _v if isinstance(_v, type(default)) else default
    except Exception:
        return default

