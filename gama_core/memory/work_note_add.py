"""Extracted from gama_harness (_work_note_add) into gama_core.memory.work_note_add; live harness context resolved at call time."""


def _work_note_add(harness, sid, text):
    h = harness
    _LIVE_LOCK = h._LIVE_LOCK
    _LIVE_TURNS = h._LIVE_TURNS
    _WORK_NOTES_BY_SID = h._WORK_NOTES_BY_SID
    _WORK_NOTES_LOCK = h._WORK_NOTES_LOCK
    _re = h._re
    _secret_scrub = h._secret_scrub
    time = h.time
    try:
        _t = _re.sub(r"\s+", " ", str(text or "")).strip()
        if not _t:
            return
        try:
            _t = _secret_scrub(_t)
        except Exception:
            pass
        _t = _t[:2000]
        with _WORK_NOTES_LOCK:
            _arr = _WORK_NOTES_BY_SID.setdefault(str(sid or ""), [])
            if _arr and _arr[-1] == _t:
                return
            _arr.append(_t)
            if len(_arr) > 24:
                del _arr[:-24]
        try:  # LIVE_NOTES_V1: work notes survive mid-turn reload via live snapshot
            with _LIVE_LOCK:
                _lr = _LIVE_TURNS.get(str(sid or "").strip())
                if isinstance(_lr, dict):
                    _ln = _lr.get("notes")
                    if not isinstance(_ln, list):
                        _ln = []
                        _lr["notes"] = _ln
                    if not _ln or _ln[-1] != _t:
                        _ln.append(_t)
                        if len(_ln) > 24:
                            del _ln[:-24]
                    _lr["updated"] = time.time()
        except Exception:
            pass
    except Exception:
        pass

