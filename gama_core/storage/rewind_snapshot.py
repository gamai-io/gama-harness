"""Extracted from gama_harness (_rewind_snapshot) into gama_core.storage.rewind_snapshot; live harness context resolved at call time."""


def _rewind_snapshot(harness, sid, model=None):
    """Save state BEFORE user prompt: {ts, turn_index, messages_len, model, cwd, files, fsundo_id}. Max 50."""
    h = harness
    CONFIG = h.CONFIG
    _rewind_fs_create = h._rewind_fs_create
    _rewind_load = h._rewind_load
    _rewind_save = h._rewind_save
    _rewind_sid_lock = h._rewind_sid_lock
    _sess_deque = h._sess_deque
    _sess_model_get = h._sess_model_get
    log = h.log
    os = h.os
    time = h.time
    _sid = str(sid or "default")
    try:
        _fs = _rewind_fs_create(_sid)
        with _rewind_sid_lock(_sid):  # REWIND_SID_LOCK_V1
            _recs = _rewind_load(_sid)
            try:
                _idx = int(_recs[-1].get("turn_index") or 0) + 1 if _recs else 0
            except Exception:
                _idx = len(_recs)
            _rec = {"ts": round(time.time(), 3), "turn_index": _idx,  # RW_TS_FLOAT_V1: sekunde nisu dovoljne za granice turna
                    "user_ts": round(time.time(), 3),  # UNDO_TURN_V1: pocetak ture = dolazak user prompta
                    "messages_len": len(_sess_deque(_sid)),
                    "model": str(model or _sess_model_get(_sid) or CONFIG.get("model") or ""),
                    "cwd": os.getcwd(), "files": (_fs.get("files") if _fs else [])}
            if _fs and _fs.get("id"):
                _rec["fsundo_id"] = _fs["id"]
            _recs.append(_rec)
            _rewind_save(_sid, _recs)
            # BATCH179_REDO: new user-turn snapshot invalidates the redo branch.
            try:
                from gama_core.storage.rewind_redo import clear_redo as _clear_redo
                _clear_redo(h, _sid)
            except Exception:
                pass
            return _rec
    except Exception as _e:
        try:
            log("REWIND_TURNS_V1 snapshot greska: %s" % str(_e)[:140], "warn")
        except Exception:
            pass
        return {"ok": False, "err": str(_e)[:160]}

