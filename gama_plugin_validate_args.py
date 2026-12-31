"""Extracted from gama_harness (gama_plugin_validate_args); live harness context resolved at call time."""


def plugin_validate_args(harness, schema, args):
    """Minimalna JSON-schema validacija: required + tipovi + additionalProperties:false."""
    h = harness
    try:
        if not isinstance(schema, dict):
            return ""
        props = schema.get("properties") or {}
        req = schema.get("required") or []
        for k in req:
            if k not in args:
                return "nedostaje obavezno polje '%s'" % k
        if schema.get("additionalProperties") is False:
            extra = [k for k in args if k not in props]
            if extra:
                return "nedozvoljena polja: %s" % ", ".join(sorted(extra)[:6])
        _tm = {"string": str, "integer": int, "number": (int, float), "boolean": bool,
               "array": list, "object": dict}
        for k, v in args.items():
            sch = props.get(k) or {}
            tp = sch.get("type")
            exp = _tm.get(str(tp))
            if exp is None:
                continue
            if tp == "integer" and isinstance(v, bool):
                return "'%s' mora biti integer" % k
            if tp == "number" and isinstance(v, bool):
                return "'%s' mora biti number" % k
            if tp == "boolean" and not isinstance(v, bool):
                return "'%s' mora biti boolean" % k
            if not isinstance(v, exp):
                return "'%s' mora biti %s" % (k, tp)
        return ""
    except Exception as e:
        return "validacija: %s" % str(e)[:100]


