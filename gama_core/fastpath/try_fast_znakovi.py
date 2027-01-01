"""Extracted from gama_harness (try_fast_znakovi) into gama_core.fastpath.try_fast_znakovi; live harness context resolved at call time."""


def try_fast_znakovi(harness, text):
    """ZNAKOVI_FP_V1: 'znakovi zivota'/'stanje sistema'/'stanje remote' -> fleet_summary (deterministicki)."""
    h = harness
    _folda = h._folda
    _re = h._re
    fleet_status = h.fleet_status
    fleet_summary = h.fleet_summary
    t = _folda(str(text or "").lower())
    if not _re.search(r'(znak\w*\s+zivota|znak\w*\s+ziv|stanje sistema|stanje remote|stanje mreze|status sistema|sistem status|kako stoji)', t):
        return None
    try:
        _s = fleet_summary() or ""
    except Exception:
        _s = ""
    if not _s:
        try:
            try:
                _sum = fleet_summary()
                if _sum:
                    return {"ok": True, "say": _sum[:2500], "steps": 1, "fastpath": "remote",
                            "trajectory": [{"tool": "fleet_summary", "ok": True}]}
            except Exception:
                pass
            _fs = fleet_status() or {}
            _s = "remote: %s/%s online." % (_fs.get("online"), _fs.get("total"))
        except Exception:
            _s = ""
    if not _s:
        _s = "GAMA online — tu sam i radim. (fleet status trenutno nedostupan)"
    return {"ok": True, "say": "**Znakovi zivota:**\n" + str(_s)[:3000], "steps": 1, "engine": "fleet", "fastpath": "znakovi"}

