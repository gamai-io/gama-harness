"""Extracted from gama_harness (_loop_guard_check) into gama_core.runtime.loop_guard_check; live harness context resolved at call time."""


def _loop_guard_check(harness, name, args):
    """LOOP_GUARD_V1: canonical (tool,args) hash; 5x nudge, 10x block. Returns None (pass) or dict.

    Evidence where needed: Gemini/OpenHands/Roo/Crush/goose (Pydantic spec). Our _LOOP_CAP counts ONLY
    by tool name (40x run), so `fs_edit` with the same args 12x is not caught.
    """
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _LOOP_GUARD = h._LOOP_GUARD
    json = h.json
    log = h.log
    os = h.os
    try:
        if str(os.environ.get("GAMA_LOOP_GUARD", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        _sid = str(_CUR_SID_V.get() or "default")
        _st = _LOOP_GUARD.get(_sid)
        if _st is None:
            _st = {"canon": {}, "write_sig": "", "write_same": 0}
            _LOOP_GUARD[_sid] = _st
            if len(_LOOP_GUARD) > 200:
                _LOOP_GUARD.pop(next(iter(_LOOP_GUARD)), None)
        import hashlib as _hl
        _canon = str(name) + "|" + json.dumps(args, ensure_ascii=False, sort_keys=True, default=str)[:400]
        _h = _hl.sha256(_canon.encode("utf-8", "replace")).hexdigest()[:16]
        _c = int(_st["canon"].get(_h, 0)) + 1
        _st["canon"][_h] = _c
        if _c >= 10:
            log("LOOP_GUARD_CORE_V1: %s isti args %dx -> blok" % (str(name)[:24], _c))
            return {"ok": False, "gate": "loop_guard", "tool": str(name),
                    "err": "LOOP_GUARD_V1: same (tool,args) %dx in this task — no progress."
                           "Promijeni PRISTUP (drugi fajl/simbol/drugi test) ili reci TACNO gdje si blokiran." % _c}
        if _c == 5:
            log("LOOP_GUARD_CORE_V1: %s isti args 5x (nudge)" % str(name)[:24])
        return None
    except Exception:
        return None

