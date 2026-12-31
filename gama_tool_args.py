"""Extracted from gama_harness (gama_tool_args); live harness context resolved at call time."""


def tool_args_schema(harness, name):
    """Return the parameters dict only for tools that have non-empty 'properties'; otherwise None."""
    h = harness
    all_tools = h.all_tools
    try:
        for t in all_tools():
            fn = t.get("function") or {}
            if fn.get("name") == name:
                params = fn.get("parameters") or {}
                if isinstance(params, dict) and isinstance(params.get("properties"), dict) and params.get("properties"):
                    return params
                return None
    except Exception:
        return None
    return None


def json_type(harness, v):
    h = harness
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    if isinstance(v, dict):
        return "object"
    return type(v).__name__


def tool_args_validate_manual(harness, schema, args):
    """Fallback without jsonschema: required + type + enum, manually."""
    h = harness
    _TYPE_MAP = h._TYPE_MAP
    _json_type = h._json_type
    out = []
    props = schema.get("properties") or {}
    for r in (schema.get("required") or []):
        if r not in (args or {}):
            out.append({"path": str(r), "message": "required property missing"})
    for k, spec in props.items():
        if k not in (args or {}):
            continue
        v = args.get(k)
        if v is None:
            continue
        if not isinstance(spec, dict):
            continue
        tp = spec.get("type")
        if tp:
            tps = tp if isinstance(tp, list) else [tp]
            types = tuple(_TYPE_MAP[t] for t in tps if t in _TYPE_MAP)
            if types:
                ok = isinstance(v, types)
                if ok and isinstance(v, bool) and ("integer" in tps or "number" in tps):
                    ok = False
                if not ok:
                    out.append({"path": str(k), "message": "%s is not of type %s" % (_json_type(v), tp)})
                    continue
        enum = spec.get("enum")
        if isinstance(enum, list) and v not in enum:
            out.append({"path": str(k), "message": "%r is not one of %r" % (v, enum)})
    return out or None


def tool_args_validate(harness, name, args):
    """Return None if OK or the tool has no schema/properties; a list of {path,message} if invalid."""
    h = harness
    _SCHEMA_ALIASES = h._SCHEMA_ALIASES
    _re = h._re
    _tool_args_schema = h._tool_args_schema
    _tool_args_validate_manual = h._tool_args_validate_manual
    schema = _tool_args_schema(name)
    if not schema:
        return None
    obj = dict(args) if isinstance(args, dict) else {}
    try:  # SCHEMA_ALIAS_FILL_V1: handler-supported aliases satisfy schema required fields
        for _rk in (schema.get("required") or []):
            _alts = _SCHEMA_ALIASES.get(str(_rk), (str(_rk),))
            if obj.get(_rk) in (None, ""):
                for _ax in _alts:
                    if obj.get(_ax) not in (None, ""):
                        obj[_rk] = obj[_ax]
                        break
    except Exception:
        pass
    try:
        import jsonschema as _js
    except Exception:
        return _tool_args_validate_manual(schema, obj)
    try:
        _errors = sorted(_js.Draft7Validator(schema).iter_errors(obj),
                         key=lambda e: [str(x) for x in e.path])
        if not _errors:
            return None
        out = []
        for e in _errors[:20]:
            parts = [str(x) for x in e.path]
            if not parts and getattr(e, "validator", "") == "required":
                _rm = _re.search(r"'([^']+)' is a required property", str(e.message))
                if _rm:
                    parts = [_rm.group(1)]
            path = "/".join(parts) or "(root)"
            out.append({"path": path, "message": str(e.message)[:300]})
        return out
    except Exception:
        return _tool_args_validate_manual(schema, obj)


def tool_args_gate(harness, name, args, retry_state=None):
    """TOOL_ARGS_SCHEMA_V1: (status, details); status = ok|retry|fail.

    retry_state is a per-tool dict for ONE agent-loop request. First invalid -> retry,
    second invalid for the same tool -> fail (no loop). No schema/properties -> ok.
    """
    h = harness
    _tool_args_validate = h._tool_args_validate
    bad = _tool_args_validate(name, args)
    if not bad:
        return ("ok", None)
    if not isinstance(retry_state, dict):
        return ("fail", bad)
    used = int(retry_state.get(name) or 0)
    if used <= 0:
        retry_state[name] = 1
        return ("retry", bad)
    return ("fail", bad)


