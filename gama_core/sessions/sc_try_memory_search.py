"""Extracted from gama_harness (_sc_try_memory_search) into gama_core.sessions.sc_try_memory_search; live harness context resolved at call time."""


def _sc_try_memory_search(harness, text):
    h = harness
    _re = h._re
    _sc_call = h._sc_call
    _sc_hit = h._sc_hit
    _m = _re.match(r"^\s*(?:brain[ _]?search|brain\s+search|pretrazi\s+memoriju|pretraži\s+memoriju)"
                   r"\s*[:\-]?\s+(.+?)\s*[?!.]*\s*$", str(text or ""), _re.I)
    if not _m:
        return None
    _q = _m.group(1).strip().strip('"\'`')
    if len(_q) < 2 or len(_q) > 300:
        return None
    _r = _sc_call("memory_search", {"query": _q, "k": 5})
    if not isinstance(_r, dict) or _r.get("ok") is False:
        return None
    _hits = _r.get("hits") or _r.get("results") or []
    _say = _r.get("say") or ("Našao sam %d pogodaka u memoriji." % len(_hits))
    return _sc_hit("memory_search", {"say": _say, "query": _q, "hits": _hits[:5]})

