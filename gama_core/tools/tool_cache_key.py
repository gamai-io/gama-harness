"""Extracted from gama_harness (_tool_cache_key) into gama_core.tools.tool_cache_key; live harness context resolved at call time."""


def _tool_cache_key(harness, name, args):
    h = harness
    _cur_sid_now = h._cur_sid_now
    _profile = h._profile
    json = h.json
    try:
        import hashlib
        _sid = ""
        _pk = ""
        try:
            _sid = str(_cur_sid_now() or "")
        except Exception:
            pass
        try:
            _pk = str(_profile() or "")
        except Exception:
            pass
        return "%s|%s|sid:%s|p:%s" % (name, hashlib.md5(json.dumps(args or {}, sort_keys=True, default=str).encode()).hexdigest(), _sid, _pk)
    except Exception:
        return None

