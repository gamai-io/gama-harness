"""Extracted from gama_harness (gama_schema_check); live harness context resolved at call time."""


def schema_check(harness, name, args):
    """SCHEMA_ARGS_V1: check REQUIRED arguments and basic types before execution.

    Returns None (ok) or an error dict with the schema, so the model can fix it in one attempt.
    Skipped when there is no schema or when GAMA_SCHEMA_ARGS=0.
    """
    h = harness
    _SCHEMA_ALIASES = h._SCHEMA_ALIASES
    _schema_params = h._schema_params
    json = h.json
    os = h.os
    try:
        if str(os.environ.get("GAMA_SCHEMA_ARGS", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        _p = _schema_params(name)
        if not _p or not isinstance(_p, dict):
            return None
        _a = args if isinstance(args, dict) else {}
        _miss = []
        for _k in (_p.get("required") or []):
            _alts = _SCHEMA_ALIASES.get(str(_k), (str(_k),))
            _found_val = None
            for _x in _alts:
                if _x in _a and _a.get(_x) not in (None, ""):
                    _found_val = _a.get(_x)
                    break
            if _found_val is None:
                _miss.append(str(_k))
            elif _k not in _a and isinstance(_a, dict):
                _a[_k] = _found_val
        if _miss:
            return {"ok": False, "gate": "args_schema", "tool": str(name),
                    "err": "Missing required arguments: %s. Schema: %s" % (
                        ", ".join(_miss[:4]), json.dumps(_p, ensure_ascii=False)[:400]),
                    "missing": _miss[:4]}
        _props = _p.get("properties") or {}
        for _k, _v in list(_a.items())[:25]:
            _sp = _props.get(_k)
            if not isinstance(_sp, dict):
                continue
            _t = str(_sp.get("type") or "")
            _bad = False
            if _t == "string" and isinstance(_v, (dict, list)):
                _bad = True
            elif _t == "object" and not isinstance(_v, dict):
                _bad = True
            elif _t == "array" and not isinstance(_v, list):
                _bad = True
            elif _t == "boolean" and not isinstance(_v, bool):
                _bad = True
            elif _t == "integer" and (isinstance(_v, bool) or not isinstance(_v, int)):
                _bad = True
            elif _t == "number" and (isinstance(_v, bool) or not isinstance(_v, (int, float))):
                _bad = True
            if _bad:
                return {"ok": False, "gate": "args_schema", "tool": str(name),
                        "err": "Argument '%s' must be of type %s (got: %s)." % (
                            _k, _t, type(_v).__name__),
                        "bad_arg": _k, "expected_type": _t}
        return None
    except Exception:
        return None


