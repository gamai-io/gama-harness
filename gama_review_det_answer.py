"""Extracted from gama_harness (gama_review_det_answer); live harness context resolved at call time."""


def review_det_answer(harness, text, rd, sid=None):
    h = harness
    _review_answer_guard = h._review_answer_guard
    _sess_deque = h._sess_deque
    _sys_prompt = h._sys_prompt
    claude_ask = h.claude_ask
    emit_gama = h.emit_gama
    llm_chat = h.llm_chat
    log = h.log
    _sysr = (_sys_prompt() + "\nREVIEW_DETERMINISTIC_V1: ti si strog code reviewer. "
             "Brojeve testova/nalaza smijes navesti SAMO iz prilozhenog bloka DETERMINISTICKI NALAZI. "
             "Ne izmisljaj brojeve. Ako pishe 'nije provjereno', eksplicitno reci da nije provjereno.")
    _ask = (str(text) + "\n\n" + rd["block"] +
            "\n\nZadatak: napravi code review. Koristi iskljucivo gore navedene nalaze i brojeve. "
            "Navedi konkretne fajl:linija probleme iz nalaza; ne izmisljaj.")
    _r = None
    try:
        _r = llm_chat([{"role": "system", "content": _sysr},
                       {"role": "user", "content": _ask}], timeout=60)
    except Exception as _e:
        _r = {"ok": False, "err": str(_e)}
    _via = "review_det:local"
    _o = str(((_r or {}).get("message") or {}).get("content") or "").strip() if (_r or {}).get("ok") else ""
    _ref = bool(_o) and any(_x in _o.lower() for _x in (
        "can't review", "cannot review", "don't have access", "do not have access",
        "paste the code", "ne mogu pregledati", "nemam pristup"))
    if _o and not _review_answer_guard(_o, rd.get("block")):
        _o = ""
        _via = "review_det:evidence_only"
        _ref = True
    if _ref:
        _o = ""
        _via = "review_det:evidence_only"
    _fb = None
    if not _o and not _ref:
        try:
            _cr = claude_ask(_ask, timeout=60)
            if _cr.get("ok") and str(_cr.get("answer") or "").strip():
                _o = str(_cr.get("answer") or "").strip()
                _via = "review_det:claude"
                _fb = "local_failed"
        except Exception as _ce:
            _fb = "claude_err:%s" % str(_ce)[:120]
    if not _o:
        _o = rd["block"]
        _via = "review_det:evidence_only"
    try:
        emit_gama("review_det %s" % " ".join(str(_o).split())[:120])
    except Exception:
        pass
    try:
        _hq = _sess_deque(sid)
        _hq.append({"role": "user", "content": str(text)})
        _hq.append({"role": "assistant", "content": _o})
    except Exception:
        pass
    log("REVIEW_DETERMINISTIC_V1 via=%s target=%s tests=%s" % (_via, rd.get("target"), rd.get("tests")))
    _ret = {"ok": True, "say": _o, "steps": 1, "engine": "review_det", "model": _via,
            "review_det": {"target": rd.get("target"), "tests": rd.get("tests"), "degraded": rd.get("degraded")},
            "evidence_sources": [str(rd.get("block") or "")],
            "trajectory": rd.get("trajectory") or [{"tool": "review_det", "args": {}, "ok": True}]}
    if _fb:
        _ret["review_fallback"] = _fb
    return _ret


