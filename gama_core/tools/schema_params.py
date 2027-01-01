"""Extracted from gama_harness (_schema_params) into gama_core.tools.schema_params; live harness context resolved at call time."""


def _schema_params(harness, name):
    h = harness
    TOOLS = h.TOOLS
    try:
        if h._SCHEMA_MAP is None:
            _m = {}
            for _t in TOOLS or []:
                try:
                    _fn = _t.get('function') or {}
                    _nm = str(_fn.get('name') or '')
                    if _nm:
                        _m[_nm] = _fn.get('parameters') or {}
                except Exception:
                    continue
            h._SCHEMA_MAP = _m
        return h._SCHEMA_MAP.get(str(name or ''))
    except Exception:
        return None
