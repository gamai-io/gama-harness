"""Extracted from gama_harness (gama_session_delete); live harness context resolved at call time."""


def session_delete(harness, sid):  # SESSION_DELETE_V1: real server-side delete (sessions, meta, tabs, archive, shares, runtime)
    h = harness
    DATA_DIR = h.DATA_DIR
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_META = h.SESS_META
    SESS_OWNERS = h.SESS_OWNERS
    SESS_OWNERS_LOCK = h.SESS_OWNERS_LOCK
    _AGENTS = h._AGENTS
    _AGENTS_LOCK = h._AGENTS_LOCK
    _PENDING_EDITS = h._PENDING_EDITS
    _PUBMEM = h._PUBMEM
    _SESS_DELETED = h._SESS_DELETED
    _SESS_DIR_LAST_SIG = h._SESS_DIR_LAST_SIG
    _SESS_LAST_WRITE = h._SESS_LAST_WRITE
    _SESS_MODEL = h._SESS_MODEL
    _SESS_MODEL_LOCK = h._SESS_MODEL_LOCK
    _SESS_PERSIST_LOCK = h._SESS_PERSIST_LOCK
    _SHARES = h._SHARES
    _SHARES_LOCK = h._SHARES_LOCK
    _STEER_LOCK = h._STEER_LOCK
    _conv_mem_forget_sid = h._conv_mem_forget_sid
    _queue_set = h._queue_set
    _sess_meta_save = h._sess_meta_save
    _sess_owners_save = h._sess_owners_save
    _sess_persist = h._sess_persist
    _sess_persist_locked = h._sess_persist_locked
    _sess_store_mod = h._sess_store_mod
    _shares_save = h._shares_save
    _steer_save_items = h._steer_save_items
    _stop_file = h._stop_file
    _ui_tabs_purge_sid = h._ui_tabs_purge_sid
    log = h.log
    time = h.time
    try:
        _sid = str(sid or "").strip()
        if not _sid:
            return {"ok": False, "err": "sid is required"}
        _n = 0
        try:
            open(_stop_file(_sid), "w", encoding="utf-8").write(str(int(time.time())))
        except Exception:
            pass
        try:
            with SESSIONS_LOCK:
                _d = SESSIONS.pop(_sid, None)
                _n = len(_d) if _d is not None else 0
                SESS_META.pop(_sid, None)
            _SESS_DELETED.add(_sid)
            try:
                _ssd = _sess_store_mod()
                _store_on = False
                if _ssd is not None:
                    try:
                        _store_on = bool(_ssd.store_enabled() if hasattr(_ssd, "store_enabled") else _ssd.dir_enabled())
                    except Exception:
                        _store_on = False
                if _store_on:
                    try:
                        _ssd.delete_session(_sid)
                        _SESS_DIR_LAST_SIG.pop(_sid, None)
                    except Exception:
                        pass
                # MONOLITH_ARTIFACT_CLEANUP_V1 (batch193): artifacts are cleaned even without store mode
                try:
                    _cl = getattr(_ssd, "cleanup_session_artifacts", None) if _ssd is not None else None
                    if callable(_cl):
                        _cl(_sid, data_root=DATA_DIR)
                    elif _ssd is None:
                        pass
                except Exception:
                    pass
            except Exception:
                pass
        except Exception:
            pass
        try:
            with SESSIONS_LOCK:
                SESSIONS.pop(_sid, None)
        except Exception:
            pass
        try:
            with SESS_OWNERS_LOCK:
                SESS_OWNERS.pop(_sid, None)
            try:
                _sess_owners_save()
            except Exception:
                pass
        except Exception:
            pass
        try:  # cross-session memory archive
            _conv_mem_forget_sid(_sid)
        except Exception:
            pass
        try:
            if _PUBMEM is not None:
                _PUBMEM.clear_session(_sid)
        except Exception:
            pass
        try:
            _queue_set(_sid, [])
        except Exception:
            pass
        try:
            with _STEER_LOCK:
                _steer_save_items(_sid, [])
        except Exception:
            pass
        try:
            for _k in list(_PENDING_EDITS.keys()):
                try:
                    if str((_PENDING_EDITS.get(_k) or {}).get("sid") or "") == _sid:
                        _PENDING_EDITS.pop(_k, None)
                except Exception:
                    pass
        except Exception:
            pass
        try:
            with _SESS_MODEL_LOCK:
                _SESS_MODEL.pop(_sid, None)
        except Exception:
            pass
        try:
            with _AGENTS_LOCK:
                _AGENTS.pop(_sid, None)
        except Exception:
            pass
        try:  # public shares pointing at deleted session
            with _SHARES_LOCK:
                _dead = [k for k, v in _SHARES.items() if str((v or {}).get("sid") or "") == _sid]
                for _k in _dead:
                    _SHARES.pop(_k, None)
            if _dead:
                try:
                    _shares_save()
                except Exception:
                    pass
        except Exception:
            pass
        try:
            _ui_tabs_purge_sid(_sid)
        except Exception:
            pass
        try:  # force persist, bypass debounce so the deleted sid is gone from disk immediately
            with _SESS_PERSIST_LOCK:
                _sess_persist_locked()
                _SESS_LAST_WRITE[0] = time.time()
        except Exception:
            try:
                _sess_persist()
            except Exception:
                pass
        try:
            _sess_meta_save()
        except Exception:
            pass
        try:  # SESSION_TOMBSTONES_V1 (batch193)
            from gama_core.sessions.sess_tombstones import save_tombstones as _save_tombstones
            _save_tombstones(h)
        except Exception:
            pass
        try:
            log("SESSION_DELETE_V1: sid=%s msgs=%d" % (_sid[:60], _n))
        except Exception:
            pass
        return {"ok": True, "sid": _sid, "deleted_msgs": _n}
    except Exception as _e:
        return {"ok": False, "err": str(_e)[:160]}


