"""Extracted from gama_harness (gama_sess_persist_locked); live harness context resolved at call time."""


def sess_persist_locked(harness):
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESSION_FILE = h.SESSION_FILE
    SESS_META = h.SESS_META
    _SESS_DELETED = h._SESS_DELETED
    _SESS_DIR_LAST_SIG = h._SESS_DIR_LAST_SIG
    _SESS_IO_LOCK = h._SESS_IO_LOCK
    _sess_meta_save = h._sess_meta_save
    _sess_meta_touch = h._sess_meta_touch
    _sess_prune = h._sess_prune
    _sess_store_mod = h._sess_store_mod
    json = h.json
    log = h.log
    os = h.os
    threading = h.threading
    time = h.time
    try:
        _sess_prune()
        with SESSIONS_LOCK:
            _sig = []
            for _k, _v in SESSIONS.items():
                _n = len(_v)
                _ln = 0
                _last = ""
                _meta_sig = 0
                if _n:
                    try:
                        _ln = sum(len(str(_m.get("content") or "")) for _m in _v)
                        _last = str(_v[-1].get("content") or "")[:64]
                        for _m in _v:
                            for _fk in ("reasoning", "steps", "receipts", "model", "notes", "attachments", "compact", "compact_info", "steer", "steer_id", "ts"):
                                if _fk in _m:
                                    _meta_sig += len(str(_m.get(_fk) or ""))
                    except Exception:
                        pass
                _sig.append((str(_k), _n, _ln, _last, _meta_sig))
            _sig = tuple(sorted(_sig))
            _now = int(time.time())
            for _t in _sig:
                _k = _t[0]
                _n = _t[1]
                _m = SESS_META.get(_k)
                if _m is None:
                    SESS_META[_k] = {"ts": 0, "n": _n}
                elif _m.get("n") != _n:
                    _sess_meta_touch(_k, ts=_now, n=_n)
            _ss = _sess_store_mod()
            _dir_mode = bool(_ss is not None and _ss.dir_enabled())
            if _dir_mode:
                _cur_map = {t[0]: t for t in _sig}
                _deleted = [x for x in list(_SESS_DELETED) if x]
                _changed = {k: list(SESSIONS.get(k) or []) for k, _t in _cur_map.items()
                            if _SESS_DIR_LAST_SIG.get(k) != _t}
                if not _changed and not _deleted and _sig == h._SESS_LAST_SIG:
                    return
            else:
                if _sig == h._SESS_LAST_SIG:
                    return
                data = {k: list(v) for k, v in SESSIONS.items()}
        if _dir_mode:
            try:
                _res = _ss.save_many(_changed, deleted=_deleted)
                if _res.get("failed"):
                    log("SESSION_DIR_STORE_V1 save failed=%s" % _res.get("failed"), "warn")
            except Exception as _wse:
                log("SESSION_DIR_STORE_V1 save greska: %s" % str(_wse)[:120], "warn")
            try:
                for _ds in _deleted:
                    _SESS_DELETED.discard(_ds)
                _SESS_DIR_LAST_SIG.clear()
                _SESS_DIR_LAST_SIG.update({k: _t for k, _t in _cur_map.items() if k in SESSIONS})
                _sess_meta_save()
                h._SESS_LAST_SIG = _sig
            except Exception:
                pass
            return
        with _SESS_IO_LOCK:
            # SESS_PERSIST_MERGE_V1 (2026-12-15, root-cause audit): nikad ne pregazi tudje
            try:
                if os.path.isfile(SESSION_FILE):
                    _disk = json.load(open(SESSION_FILE, encoding="utf-8"))
                    if isinstance(_disk, dict):
                        for _dsid, _dmsgs in _disk.items():
                            if _dsid in data or _dsid in _SESS_DELETED:
                                continue
                            if isinstance(_dmsgs, list) and _dmsgs:
                                data[_dsid] = _dmsgs
            except Exception:
                pass
            tmp = "%s.tmp.%d.%d" % (SESSION_FILE, os.getpid(), threading.get_ident())
            with open(tmp, "w", encoding="utf-8") as _f:
                json.dump(data, _f, ensure_ascii=False)
            try:
                os.chmod(tmp, 0o600)
            except Exception:
                pass
            os.replace(tmp, SESSION_FILE)
        _sess_meta_save()
        h._SESS_LAST_SIG = _sig
    except Exception:
        pass


