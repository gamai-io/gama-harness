"""Extracted from gama_harness (_model_aliases_load) into gama_core.llm.model_aliases_load; live harness context resolved at call time."""


def _model_aliases_load(harness):
    h = harness
    _DEFAULT_MODEL_ALIASES = h._DEFAULT_MODEL_ALIASES
    os = h.os
    _m = dict(_DEFAULT_MODEL_ALIASES)
    try:
        _raw = str(os.environ.get("GAMA_MODEL_ALIASES") or "").strip()
        for _pair in _raw.split(","):
            if "=" in _pair:
                _a, _c = _pair.split("=", 1)
                _a, _c = _a.strip(), _c.strip()
                if _a and _c:
                    _m[_a] = _c
    except Exception:
        pass
    return _m

