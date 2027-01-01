"""Extracted from gama_harness (_coerce_tool_args) into gama_core.tools.coerce_tool_args; live harness context resolved at call time."""


def _coerce_tool_args(harness, name, args):
    """TOOL_SCHEMA_COERCE_V1: string->int/float/bool/array per tool schema (web_search n:'5')."""
    h = harness
    all_tools = h.all_tools
    json = h.json
    re = h.re
    try:
        if not isinstance(args, dict):
            return args
        _sch = None
        for _t in all_tools():
            _fn = (_t.get("function") or {}) if isinstance(_t, dict) else {}
            if str(_fn.get("name") or "") == str(name):
                _sch = _fn.get("parameters") or {}
                break
        if not isinstance(_sch, dict):
            return args
        _props = _sch.get("properties") or {}
        _out = dict(args)
        for _k, _v in list(_out.items()):
            if not isinstance(_v, str):
                continue
            _p = _props.get(_k) or {}
            _typ = str(_p.get("type") or "").lower()
            if _typ in ("integer", "number"):
                _sv = _v.strip()
                if re.fullmatch(r"-?\d+(?:\.\d+)?", _sv):
                    _out[_k] = int(float(_sv)) if _typ == "integer" else float(_sv)
            elif _typ == "boolean" and _v.strip().lower() in ("true", "false", "1", "0", "yes", "no"):
                _out[_k] = _v.strip().lower() in ("true", "1", "yes")
            elif _typ == "array" and _v.strip().startswith("["):
                try:
                    _pv = json.loads(_v)
                    if isinstance(_pv, list):
                        _out[_k] = _pv
                except Exception:
                    pass
        return _out
    except Exception:
        return args

