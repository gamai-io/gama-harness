"""Extracted from gama_harness (gama_hard_facts); live harness context resolved at call time."""


def hard_facts(harness, sid):
    """CTX_HARD_FACTS_V1: cinjenice koje sazetak NIKAD ne smije izgubiti (deterministicki)."""
    h = harness
    _ck_load = h._ck_load
    _compact_active_work = h._compact_active_work
    _contract_get = h._contract_get
    _todo_read = h._todo_read
    _working_set = h._working_set
    log = h.log
    os = h.os
    _l = []
    try:
        _c = _contract_get(sid) or {}
        for _lim in (_c.get("limits") or [])[:8]:
            _l.append("limit: %s <= %s %s" % (str(_lim.get("what") or "vrijednost")[:40],
                                             _lim.get("max"), _lim.get("unit") or ""))
        for _r in (_c.get("required") or [])[:8]:
            _l.append("obavezno: %s" % str(_r)[:90])
    except Exception:
        pass
    try:
        for _t in (_todo_read(sid).get("items") or [])[:6]:
            _l.append("todo[%s] %s" % ("x" if _t.get("done") else " ", str(_t.get("text") or "")[:70]))
    except Exception:
        pass
    try:
        _ck = _ck_load(sid)
        if _ck and int(_ck.get("step") or 0) > 0:
            _l.append("checkpoint: korak=%s fajlovi=%s" % (
                _ck.get("step"),
                ", ".join(os.path.basename(str(x.get("path") or "")) for x in (_ck.get("written") or [])[:6])))
    except Exception:
        pass
    try:
        _actw = _compact_active_work(sid)
        for _s in (_actw.get("subagents") or [])[:6]:
            _l.append("aktivan subagent: %s (%s)" % (
                str(_s.get("id") or _s.get("sub_sid") or "")[:40],
                str(_s.get("role") or _s.get("description") or "running")[:60]))
        for _j in (_actw.get("jobs") or [])[:6]:
            _l.append("aktivan background job: %s (%s)" % (
                str(_j.get("id") or "")[:40], str(_j.get("kind") or _j.get("state") or "job")[:20]))
        for _p in (_actw.get("processes") or [])[:6]:
            _l.append("aktivan proces: pid=%s %s%s" % (
                _p.get("pid"), str(_p.get("cmd") or "")[:50],
                " (persistent)" if _p.get("persistent") else ""))
    except Exception:
        pass
    try:
        _ws = _working_set(sid)
        if _ws:
            _l.append(_ws[:1200])
    except Exception as _wse:
        log("HARD_FACTS working_set skip: %s" % str(_wse)[:80], "warn")
    return "\n".join(_x for _x in _l if _x)[:4000]


