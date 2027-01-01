"""Extracted from gama_harness (_ck_resume_text) into gama_core.storage.ck_resume_text; live harness context resolved at call time."""


def _ck_resume_text(harness, ck):
    """CHECKPOINT_RESUME_TEXT_V2: clear RESUME of the same task (not a new task / not code review).

    Evidence why: after restart the model read the state as "code review" instead of a resume;
    now it is explicit: original task, what exists, what is missing, what exactly next.
    """
    h = harness
    _LAST_TEST = h._LAST_TEST
    _LAST_TEST_LOCK = h._LAST_TEST_LOCK
    os = h.os
    time = h.time
    try:
        _c = ck or {}
        _age = max(0, int(time.time() - float(_c.get("ts") or time.time())))
        _lines = [
            "NASTAVAK ISTOG ZADATKA (checkpoint, star %d min). Zadatak JOS NIJE gotov — dovrsi ga." % (_age // 60),
            "ORIGINALNI ZADATAK: " + (str(_c.get("task") or "(nepoznat)")[:800].replace("\n", " ")),
            "STANJE: korak %s od prethodnog toka." % _c.get("step"),
        ]
        _w = _c.get("written") or []
        if _w:
            _lines.append("VEC URADJENO (fajlovi):")
            for _x in _w[:8]:
                _p = str(_x.get("path") or "")
                _ok = os.path.isfile(_p)
                _lines.append("  * %s (%s B)%s" % (
                    _p, _x.get("size"),
                    "" if _ok else " — NEDOSTAJE: napravi ga ponovo"))
        else:
            _lines.append("VEC URADJENO: nijedan fajl jos nije upisan.")
        _lt = _c.get("last_tools") or []
        if _lt:
            _lines.append("ZADNJI ALATI: " + "; ".join(
                "%s(%s)%s" % (t.get("tool"), t.get("arg"), "" if t.get("ok") else " FAILED") for t in _lt[-4:]))
        try:
            with _LAST_TEST_LOCK:
                _ltst = _LAST_TEST.get(str(_c.get("sid") or ""))
            if _ltst:
                _lines.append("ZADNJI TEST: %s -> %s" % (str(_ltst.get("cmd"))[:80],
                                                          "PASS" if _ltst.get("ok") else "FAIL"))
        except Exception:
            pass
        _lines.append("SLJEDECE: nastavi od mjesta gdje si stao, dovrsi preostale korake bez ponavljanja vec uradjenog i odgovori sa dokazom.")
        return "\n".join(_lines)[:3000]
    except Exception:
        return ""

