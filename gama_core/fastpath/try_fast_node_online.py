"""Extracted from gama_harness (try_fast_node_online) into gama_core.fastpath.try_fast_node_online; live harness context resolved at call time."""


def try_fast_node_online(harness, text):
    """NODE_ONLINE_FP_V1 (2026-11-23): 'je li <node> online' -> real HC who (no LLM guessing)."""
    h = harness
    _re = h._re
    fleet_hc = h.fleet_hc
    node_hits = h.node_hits
    time = h.time
    try:
        t = str(text or "")
        if len(t) > 160:
            return None
        tl = t.lower()
        if not _re.search(r"(?i)\b(je\s+li|da\s+li|dali)\b", tl) and "online" not in tl:
            return None
        if not _re.search(r"(?i)\b(online|dostupan|dostupna|tu\b|radi\b|ziv\b|živ\b)", tl):
            return None
        hits = node_hits(t)
        if not hits:
            return None
        _n = hits[0]
        try:
            _t0 = time.time()
            _r = fleet_hc(_n, "who", timeout=12)
            _ms = int((time.time() - _t0) * 1000)
        except Exception as _e:
            return {"ok": True, "say": "%s: cannot verify (%s)." % (_n, str(_e)[:80]), "verified": True,
                    "engine": "hc", "fastpath": "node_online",
                    "trajectory": [{"tool": "hc", "args": {"host": _n, "cmd": "who"}, "ok": False}]}
        _o = (_r or {}).get("out") if isinstance(_r, dict) else None
        _ok = bool((_r or {}).get("ok")) and (not isinstance(_o, dict) or _o.get("ok") is not False)
        if _ok and isinstance(_o, dict):
            _host = _o.get("host") or "?"
            _os = _o.get("os") or "?"
            _via = _o.get("via") or ""
            _say = "%s je **online** ✅ — host `%s`, OS %s%s (%d ms)." % (_n, _host, _os, (", veza: " + _via) if _via else "", _ms)
            return {"ok": True, "say": _say, "verified": True, "engine": "hc", "fastpath": "node_online",
                    "trajectory": [{"tool": "hc", "args": {"host": _n, "cmd": "who"}, "ok": True}]}
        _err = ""
        if isinstance(_r, dict):
            _err = str(_r.get("err") or (_o.get("err") if isinstance(_o, dict) else "") or "")[:120]
        return {"ok": True, "say": "%s **is not available** — %s (%d ms)." % (_n, _err or "bez odgovora", _ms),
                "verified": True, "engine": "hc", "fastpath": "node_online",
                "trajectory": [{"tool": "hc", "args": {"host": _n, "cmd": "who"}, "ok": False}]}
    except Exception:
        return None

