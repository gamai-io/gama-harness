"""Extracted from gama_harness (_nt4_focus_title) into gama_core.integrations.nt4_focus_title; live harness context resolved at call time."""


def _nt4_focus_title(harness, res):
    h = harness
    json = h.json
    try:
        _o = res
        if isinstance(res, dict) and isinstance(res.get("out"), dict) and ("node" in res or "via" in res):
            _o = res.get("out")
        if isinstance(_o, dict):
            for _k in ("title", "focus", "window", "name", "active", "app", "title"):
                _v = _o.get(_k)
                if isinstance(_v, (list, tuple)):
                    _v = " | ".join(str(x) for x in _v if str(x).strip())
                if _v:
                    return str(_v)[:200]
            if _o.get("out"):
                return str(_o.get("out"))[:200]
            return json.dumps(_o, ensure_ascii=False)[:200]
        return str(_o or "")[:200]
    except Exception:
        return ""

