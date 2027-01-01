"""Extracted from gama_harness (gama_pending_apply); live harness context resolved at call time."""


def pending_apply(harness, eid, allow, sid=None):
    h = harness
    _CUR_SID = h._CUR_SID
    _PENDING_EDITS = h._PENDING_EDITS
    _PENDING_LOCK = h._PENDING_LOCK
    _emit_diff_event = h._emit_diff_event
    _fs_atomic_write = h._fs_atomic_write
    _journal_add = h._journal_add
    _set_cur_sid = h._set_cur_sid
    exec_tool = h.exec_tool
    os = h.os
    try:
        with _PENDING_LOCK:
            _it0 = _PENDING_EDITS.get(str(eid))
            if _it0 is not None and sid and str(_it0.get("sid") or "") not in ("", str(sid)):
                return {"ok": False, "err": "ta izmjena pripada drugoj sesiji"}
            _it = _PENDING_EDITS.pop(str(eid), None)
        if not _it:
            return {"ok": False, "err": "no pending changes: %s" % str(eid)[:80]}
        if not allow:
            return {"ok": True, "denied": True, "id": str(eid), "path": _it.get("path") or ""}
        if _it.get("kind") == "cmd":
            _sid_ctx_c = str(_it.get("sid") or sid or "")
            _prev_sid_c = None
            try:
                _prev_sid_c = getattr(_CUR_SID, "v", None)
                if _sid_ctx_c:
                    _set_cur_sid(_sid_ctx_c)
            except Exception:
                _prev_sid_c = None
            try:
                _cr = exec_tool("run", {"cmd": str(_it.get("cmd") or ""), "timeout": 180})
                if not isinstance(_cr, dict):
                    _cr = {"ok": False, "err": str(_cr)[:200]}
                _out_c = str(_cr.get("out") or "")
                if _cr.get("err"):
                    _out_c += ("\n" + str(_cr.get("err"))) if _out_c else str(_cr.get("err"))
                return {"ok": bool(_cr.get("ok")), "id": str(eid), "cmd": str(_it.get("cmd") or "")[:300],
                        "rc": _cr.get("rc"), "out": _out_c[-4000:],
                        "blocked": _cr.get("blocked"), "denied": _cr.get("denied"),
                        "gated": _cr.get("gated"), "err": _cr.get("err")}
            except Exception as e:
                return {"ok": False, "err": "cmd approve: %s" % str(e)[:180]}
            finally:
                try:
                    if _prev_sid_c is not None:
                        _set_cur_sid(_prev_sid_c)
                except Exception:
                    pass
        _p = _it["path"]
        try:
            _cur_txt = open(_p, "r", encoding="utf-8", errors="surrogateescape").read() if os.path.isfile(_p) else ""
        except Exception:
            _cur_txt = ""
        _before = str(_it.get("before") or "")
        if _cur_txt != _before:
            with _PENDING_LOCK:  # PENDING_APPLY_RESTORE_V1
                _PENDING_EDITS.setdefault(str(eid), _it)
            return {"ok": False, "code": 409, "conflict": True, "id": str(eid), "path": _p,
                    "err": "file changed after proposal (CAS); reject or submit a new proposal"}
        _sid_ctx = str(_it.get("sid") or sid or "")
        _prev_sid = None
        try:
            _prev_sid = getattr(_CUR_SID, "v", None)
            if _sid_ctx:
                _set_cur_sid(_sid_ctx)  # APPROVE_SID_CTX_V1: undo/diff moraju pripasti sesiji
        except Exception:
            _prev_sid = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(_p)) or ".", exist_ok=True)
            _fs_atomic_write(_p, str(_it["after"]).encode("utf-8", "surrogateescape"))
        except Exception as e:
            return {"ok": False, "err": "write failed: %s" % str(e)[:180]}
        finally:
            try:
                if _prev_sid is not None:
                    _set_cur_sid(_prev_sid)
            except Exception:
                pass
        try:
            _emit_diff_event(_p, _it.get("before"), _it["after"])
        except Exception:
            pass
        try:
            _journal_add(_p, _it.get("before"), _it["after"])  # UNDO za approve put
        except Exception:
            pass
        return {"ok": True, "id": str(eid), "path": _p, "bytes": len(_it["after"].encode("utf-8"))}
    except Exception as e:
        return {"ok": False, "err": "approve: %s" % str(e)[:150]}


