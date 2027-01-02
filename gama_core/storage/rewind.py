"""Extracted from gama_harness (gama_rewind); live harness context resolved at call time."""

import copy as _copy
from gama_core.storage.rewind_redo import rewind_redo  # noqa: F401 (batch 179 re-export)


def rewind_apply_unlocked(harness, sid, n=1, turn_index=None, restore_files=True, truncate_history=True):
    h = harness
    HIST_MAX = h.HIST_MAX
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    _ct_index_flush = h._ct_index_flush
    _ct_index_load = h._ct_index_load
    _ct_max_bytes = h._ct_max_bytes
    _ct_shutil = h._ct_shutil
    _rewind_load = h._rewind_load
    _sess_deque = h._sess_deque
    _sess_meta_save = h._sess_meta_save
    _sess_meta_touch = h._sess_meta_touch
    _sess_persist = h._sess_persist
    _sha256_file = h._sha256_file
    deque = h.deque
    log = h.log
    os = h.os
    time = h.time
    try:
        _ct_index_flush()
    except Exception:
        pass
    _sid = str(sid or "default")
    _recs = _rewind_load(_sid)
    if not _recs:
        return {"ok": False, "err": "no turn snapshots for this session", "sid": _sid,
                "rewound": 0, "remaining": len(_sess_deque(_sid)), "files_restored": 0}
    _target = None
    if turn_index is not None:
        try:
            _ti = int(turn_index)
        except Exception:
            return {"ok": False, "err": "turn_index must be an integer", "files_restored": 0}
        for _r in _recs:
            _ri = _r.get("turn_index")
            _ri = -1 if _ri is None else int(_ri)
            if _ri == _ti:
                _target = _r
                break
        if _target is None:
            for _r in _recs:
                _ri = _r.get("turn_index")
                _ri = -1 if _ri is None else int(_ri)
                if _ri >= _ti:
                    _target = _r
                    break
        if _target is None:
            return {"ok": False, "err": "turn_index %s does not exist" % str(turn_index)[:20],
                    "sid": _sid, "rewound": 0, "remaining": len(_sess_deque(_sid)),
                    "files_restored": 0}
    else:
        try:
            _steps = max(1, int(n))
        except Exception:
            _steps = 1
        _target = _recs[-_steps] if len(_recs) >= _steps else _recs[0]
    try:
        _ml = max(0, int(_target.get("messages_len") or 0))
    except Exception:
        _ml = 0
    with SESSIONS_LOCK:
        _cur = list(SESSIONS.get(_sid) or [])
        _newmsgs = _cur[:_ml] if truncate_history else _cur
        # BATCH179_REDO: capture what this rewind removes (messages + current file state)
        # BEFORE mutating session history / disk, then push redo entry fail-open.
        try:
            _removed_msgs = []
            if truncate_history:
                try:
                    _removed_msgs = _copy.deepcopy(list(_cur[_ml:]))
                except Exception:
                    try:
                        _removed_msgs = [dict(_m) if isinstance(_m, dict) else _m
                                         for _m in list(_cur[_ml:])]
                    except Exception:
                        _removed_msgs = []
            _redo_fsid = ""
            _rfs_fn = getattr(h, "_rewind_fs_create", None)
            if restore_files and callable(_rfs_fn):
                try:
                    _rfs_res = _rfs_fn(_sid)
                    if isinstance(_rfs_res, dict) and _rfs_res.get("id"):
                        _redo_fsid = str(_rfs_res.get("id") or "")
                except Exception:
                    _redo_fsid = ""
            if (truncate_history or restore_files) and (_removed_msgs or _redo_fsid):
                _rtidx = 0
                try:
                    _rtidx = int(_target.get("turn_index") or 0)
                except Exception:
                    _rtidx = 0
                try:
                    _rts = round(float(time.time()), 3)
                except Exception:
                    _rts = 0
                try:
                    from gama_core.storage.rewind_redo import push_redo as _push_redo
                    _push_redo(h, _sid, {
                        "ts": _rts, "turn_index": _rtidx,
                        "model": str(_target.get("model") or ""),
                        "removed_messages": _removed_msgs,
                        "redo_fsundo_id": _redo_fsid,
                        "restore_files": bool(restore_files),
                    })
                except Exception:
                    pass
        except Exception:
            pass
        SESSIONS[_sid] = deque(_newmsgs, maxlen=HIST_MAX)
    if truncate_history:
        try:
            with SESSIONS_LOCK:
                _sess_meta_touch(_sid, ts=int(time.time()), n=len(_newmsgs))
            _sess_meta_save()
        except Exception:
            pass
        try:
            _sess_persist()
        except Exception:
            pass
    _files_restored = 0
    _files_ok = True
    _warn = ""
    _fsid = str(_target.get("fsundo_id") or "")
    if restore_files:
        if not _fsid:
            _files_ok = False
            _warn = "nema fsundo checkpointa za ovaj turn; poruke vracene, fajlovi nisu"
        else:
            try:
                import gama_fsundo as _fu
                _fr = _fu.restore(_sid, cid=_fsid)
            except Exception as _fe:
                _fr = {"ok": False, "error": str(_fe)[:160], "restored": []}
            if isinstance(_fr, dict) and _fr.get("ok"):
                _files_restored = len(_fr.get("restored") or [])
            else:
                _files_ok = False
                _warn = "restore fajlova nije uspio: %s (poruke su vracene)" % str(
                    (_fr or {}).get("error") or "nepoznata greska")[:160]
    _files_deleted = 0
    _files_partial = False
    _del_kept = []
    if restore_files:
        try:
            _win0 = float(_target.get("ts") or 0)
            _win1 = None
            for _r2 in _recs:
                try:
                    _ts2 = float(_r2.get("ts") or 0)
                except Exception:
                    continue
                if _ts2 > _win0:
                    _win1 = _ts2
                    break
            _seen_del = set()
            for _it in _ct_index_load():
                if str(_it.get("sid") or "") != _sid:
                    continue
                try:
                    _its = float(_it.get("ts") or 0)
                except Exception:
                    continue
                if _its < _win0 - 0.001 or (_win1 is not None and _its >= _win1):
                    continue
                for _f in (_it.get("files") or []):
                    if not isinstance(_f, dict) or _f.get("existed"):
                        continue
                    _p = str(_f.get("path") or "")
                    if not _p or _p in _seen_del:
                        continue
                    _seen_del.add(_p)
                    if not os.path.isfile(_p):
                        continue
                    _cur_sha = _sha256_file(_p)
                    _aft_sha = str(_f.get("after_sha") or "")
                    if not _aft_sha:
                        _del_kept.append(os.path.basename(_p))
                        continue
                    if _cur_sha and _cur_sha != _aft_sha:
                        _del_kept.append(os.path.basename(_p))
                        continue
                    try:
                        os.remove(_p)
                        _files_deleted += 1
                    except Exception as _de:
                        _del_kept.append(os.path.basename(_p))
                        try:
                            log("REWIND_FILES_NEW_V1: ne mogu obrisati %s: %s" % (_p, str(_de)[:80]), "warn")
                        except Exception:
                            pass
            if (not _fsid) and _files_deleted:
                _warn = ("nema fsundo checkpointa za izmijenjene fajlove; obrisano %d fajlova kreiranih u turnu"
                         % _files_deleted)
                _files_partial = True
            if _del_kept:
                _warn = ((_warn + "; ") if _warn else "") + "zadrzani (promijenjeni poslije turna): %s" % ",".join(_del_kept[:5])
        except Exception as _dwe:
            try:
                log("REWIND_FILES_NEW_V1 greska: %s" % str(_dwe)[:120], "warn")
            except Exception:
                pass
    _files_restored_ch = 0
    _big_skipped = []
    if restore_files:
        try:
            _cwin0 = float(_target.get("ts") or 0)
            _cwin1 = None
            for _r2 in _recs:
                try:
                    _ts2 = float(_r2.get("ts") or 0)
                except Exception:
                    continue
                if _ts2 > _cwin0:
                    _cwin1 = _ts2
                    break
            for _it in _ct_index_load():
                if str(_it.get("sid") or "") != _sid:
                    continue
                try:
                    _its = float(_it.get("ts") or 0)
                except Exception:
                    continue
                if _its < _cwin0 - 0.001 or (_cwin1 is not None and _its >= _cwin1):
                    continue
                for _f in (_it.get("files") or []):
                    if not isinstance(_f, dict) or not _f.get("existed"):
                        continue
                    _p = str(_f.get("path") or "")
                    if _f.get("too_big"):
                        if _p and os.path.basename(_p) not in _big_skipped:
                            _big_skipped.append(os.path.basename(_p))
                        continue
                    _bp = str(_f.get("before_path") or "")
                    if not _bp or not _p or not os.path.isfile(_bp):
                        continue
                    if os.path.isfile(_p):
                        _cur = _sha256_file(_p)
                        _aft = str(_f.get("after_sha") or "")
                        if _aft and _cur and _cur != _aft:
                            if os.path.basename(_p) not in _del_kept:
                                _del_kept.append(os.path.basename(_p))
                            continue
                    try:
                        os.makedirs(os.path.dirname(_p) or ".", exist_ok=True)
                        _ct_shutil.copyfile(_bp, _p)
                        _files_restored_ch += 1
                    except Exception as _cre:
                        log("REWIND_CHANGES_RESTORE_V1: %s: %s" % (_p, str(_cre)[:80]), "warn")
            if _files_restored_ch:
                _files_ok = True
                if not _fsid:
                    _warn = "fsundo nema checkpoint za turn; vraceno %d fajlova iz CHANGES" % _files_restored_ch
            if _big_skipped:
                _warn = ((_warn + "; ") if _warn else "") + "preskoceni preveliki (>%d MB): %s" % (
                    int(_ct_max_bytes() // (1024 * 1024)), ",".join(_big_skipped[:5]))
        except Exception as _cre2:
            log("REWIND_CHANGES_RESTORE_V1 greska: %s" % str(_cre2)[:120], "warn")
    _tidx = int(_target.get("turn_index") or 0)
    try:
        log("REWIND_TURNS_V1 sid=%s turn=%d %d -> %d files=%d" % (
            _sid[:40], _tidx, len(_cur), len(_newmsgs), _files_restored))
    except Exception:
        pass
    _out = {"ok": True, "sid": _sid, "rewound": (_tidx if turn_index is not None else int(n or 1)),
            "turn_index": _tidx, "messages_len": _ml, "remaining": len(_newmsgs),
            "history_rewound": bool(truncate_history),
            "model": _target.get("model") or "", "files_restored": _files_restored,
            "files_deleted": _files_deleted, "files_restored_changes": _files_restored_ch,
            "files_skipped_big": _big_skipped[:5], "files_ok": _files_ok}
    if _files_partial:
        _out["files_partial"] = True
    if _warn:
        _out["warning"] = _warn
    return _out


