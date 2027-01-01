"""Extracted from gama_harness (_jr_tail) into gama_core.storage.jr_tail; live harness context resolved at call time."""


def _jr_tail(harness, sid, n=8):
    h = harness
    _jr_path = h._jr_path
    json = h.json
    os = h.os
    try:
        _p = _jr_path(sid)
        if not os.path.isfile(_p):
            return ""
        _ls = open(_p, encoding="utf-8").read().splitlines()[-int(n):]
        _o = []
        for _ln in _ls:
            try:
                _d = json.loads(_ln)
                _o.append("- %s %s ok=%s | %s" % (_d.get("tool"), str(_d.get("args"))[:100],
                                                   _d.get("ok"), str(_d.get("out"))[:140]))
            except Exception:
                pass
        return "\n".join(_o)
    except Exception:
        return ""

