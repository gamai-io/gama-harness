"""Extracted from gama_harness (_ui_brief_args) into gama_core.runtime.ui_brief_args; live harness context resolved at call time."""


def _ui_brief_args(harness, args, limit=1200):
    h = harness
    _secret_scrub = h._secret_scrub
    json = h.json
    try:
        if not isinstance(args, dict):
            return {"_": _secret_scrub(str(args or ""))[:limit]}
        _out = {}
        for _k, _v in list(args.items())[:12]:
            _kn = str(_k)[:40]
            if isinstance(_v, str):
                _out[_kn] = _secret_scrub(_v)[:limit]
            elif isinstance(_v, (int, float, bool)) or _v is None:
                _out[_kn] = _v
            elif isinstance(_v, (dict, list)):
                _out[_kn] = _secret_scrub(json.dumps(_v, ensure_ascii=False, default=str))[:limit]
            else:
                _out[_kn] = _secret_scrub(str(_v))[:limit]
        _s = json.dumps(_out, ensure_ascii=False, default=str)
        return _out if len(_s) <= limit else {"_": _s[:limit]}
    except Exception:
        return {}

