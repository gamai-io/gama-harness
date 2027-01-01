"""Extracted from gama_harness (_sc_try_fleet) into gama_core.sessions.sc_try_fleet; live harness context resolved at call time."""


def _sc_try_fleet(harness, text):
    h = harness
    _re = h._re
    _sc_hit = h._sc_hit
    fleet_status = h.fleet_status
    _t = str(text or "").strip()
    _p = (r"^\s*(?:status\s+remote|remote\s+status|stanje\s+remote|fleet\s+status"
          r"|koji\s+(?:cvorovi|čvorovi)\s+(?:rade|su\s+online|su\s+gore)"
          r"|koji\s+su\s+(?:cvorovi|čvorovi)\s+online)\s*[?!.]*\s*$")
    if not _re.match(_p, _t, _re.I):
        return None
    _fs = fleet_status() or {}
    _res = _fs.get("cvorovi") or _fs.get("results") or _fs.get("nodes") or {}
    _on = [_k for _k, _v in _res.items() if isinstance(_v, dict) and _v.get("ok")]
    _fl = [_k for _k, _v in _res.items() if not (isinstance(_v, dict) and _v.get("ok"))]
    if not _res and not _fs.get("online"):
        return None
    _online = _fs.get("online", len(_on))
    _total = _fs.get("ukupno", len(_res))
    _say = "remote: %s/%s online: %s%s" % (
        _online, _total, ", ".join(_on), ("  |  offline: " + ", ".join(_fl)) if _fl else "")
    return _sc_hit("fleet_status", {"say": _say, "online": _online, "total": _total,
                                    "on": _on, "off": _fl})

