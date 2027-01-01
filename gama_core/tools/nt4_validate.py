"""Extracted from gama_harness (_nt4_validate) into gama_core.tools.nt4_validate; live harness context resolved at call time."""


def _nt4_validate(harness, obj, schema):
    """Osnovna validacija: required polja + tipovi (string/number/integer/boolean/array/object)."""
    h = harness
    _nt4_type_ok = h._nt4_type_ok
    _errs = []
    if not isinstance(schema, dict):
        return _errs
    if obj is None:
        return ["nije JSON"]
    if not isinstance(obj, dict):
        return ["korijen nije objekat"]
    _req = schema.get("required") or []
    if isinstance(_req, list):
        for _k in _req:
            if str(_k) not in obj:
                _errs.append("nedostaje required: %s" % _k)
    _props = schema.get("properties") or {}
    if isinstance(_props, dict):
        for _k, _spec in _props.items():
            if _k not in obj or not isinstance(_spec, dict):
                continue
            _t = str(_spec.get("type") or "").strip()
            if _t and not _nt4_type_ok(obj.get(_k), _t):
                _errs.append("tip %s: ocekivan %s" % (_k, _t))
            if _t == "array" and isinstance(obj.get(_k), list):
                _it = str((_spec.get("items") or {}).get("type") or "").strip()
                if _it:
                    for _x in obj.get(_k)[:50]:
                        if not _nt4_type_ok(_x, _it):
                            _errs.append("tip %s[]: ocekivan %s" % (_k, _it))
                            break
    return _errs

