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
            _store_on = False
            if _ss is not None:
                try:
                    _store_on = bool(_ss.store_enabled() if hasattr(_ss, "store_enabled") else _ss.dir_enabled())
                except Exception:
                    _store_on = False
            _dir_mode = _store_on
            if _dir_mode:
                _cur_map = {t[0]: t for t in _sig}
                _deleted = [x for x in list(_SESS_DELETED) if x and x not in _cur_map]
                _changed = {k: list(SESSIONS.get(k) or []) for k, _t in _cur_map.items()
                            if _SESS_DIR_LAST_SIG.get(k) != _t}
                if not _changed and not _deleted and _sig == h._SESS_LAST_SIG:
                    return
            else:
                if _sig == h._SESS_LAST_SIG:
                    return
                data = {k: list(v) for k, v in SESSIONS.items()}
        if _dir_mode:
            _res = {}
            _save_exc = False
            try:
                _res = _ss.save_many(_changed, deleted=_deleted)
                if not isinstance(_res, dict):
                    _res = {}
                if _res.get("failed"):
                    log("SESSION_DIR_STORE_V1 save failed=%s" % _res.get("failed"), "warn")
            except Exception as _wse:
                _save_exc = True
                log("SESSION_DIR_STORE_V1 save greska: %s" % str(_wse)[:120], "warn")
            try:
                _failed_sids = set()
                _raw_failed = _res.get("failed")
                if isinstance(_raw_failed, (list, tuple, set)):
                    _failed_n = len(_raw_failed)
                    for _fs in _raw_failed:
                        if _fs is not None:
                            _failed_sids.add(str(_fs))
                else:
                    try:
                        _failed_n = int(_raw_failed or 0)
                    except Exception:
                        _failed_n = 1 if _raw_failed else 0
                for _er in (_res.get("errors") or []):
                    if isinstance(_er, dict) and _er.get("sid") is not None:
                        _failed_sids.add(str(_er.get("sid")))
                _all_failed = bool(_save_exc) or (_failed_n > 0 and not _failed_sids)
                if not _all_failed:
                    for _ds in _deleted:
                        if str(_ds) not in _failed_sids:
                            _SESS_DELETED.discard(_ds)
                    _new_last = {}
                    for _k, _t in _cur_map.items():
                        if _k not in SESSIONS:
                            continue
                        if str(_k) in _failed_sids:
                            if _k in _SESS_DIR_LAST_SIG:
                                _new_last[_k] = _SESS_DIR_LAST_SIG[_k]
                        else:
                            _new_last[_k] = _t
                    _SESS_DIR_LAST_SIG.clear()
                    _SESS_DIR_LAST_SIG.update(_new_last)
                    if _failed_n == 0 and not _save_exc:
                        _sess_meta_save()
                        h._SESS_LAST_SIG = _sig
                        try:  # SESSION_TOMBSTONES_V1 (batch193)
                            from gama_core.sessions.sess_tombstones import save_tombstones as _save_tombstones
                            _save_tombstones(h)
                        except Exception:
                            pass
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
        try:  # SESSION_TOMBSTONES_V1 (batch193)
            from gama_core.sessions.sess_tombstones import save_tombstones as _save_tombstones
            _save_tombstones(h)
        except Exception:
            pass
    except Exception:
        pass


