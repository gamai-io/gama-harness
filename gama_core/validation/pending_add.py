"""Extracted from gama_harness (gama_pending_add); live harness context resolved at call time."""


def pending_add(harness, path, before, after, label="edit"):
    """APPROVE_GATE_V1: propose edit without writing; waits for /approve_edit."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _PENDING_EDITS = h._PENDING_EDITS
    _PENDING_LOCK = h._PENDING_LOCK
    _push_notify_async = h._push_notify_async
    emit_event = h.emit_event
    time = h.time
    try:
        _id = "ed_%d_%s" % (int(time.time() * 1000), __import__("uuid").uuid4().hex[:8])
        _diff = ""
        try:
            import difflib as _dl
            _diff = "".join(_dl.unified_diff(str(before or "").splitlines(True),
                                            str(after or "").splitlines(True),
                                            fromfile="a/" + str(path), tofile="b/" + str(path), n=2))[:8000]
        except Exception:
            _diff = ""
        _sid0 = str(_CUR_SID_V.get() or "")
        _tgt0 = str(path)
        with _PENDING_LOCK:
            _existing = None
            for _k, _v in list(_PENDING_EDITS.items()):
                if _v.get("sid", "") != _sid0:
                    continue
                if _v.get("target") == _tgt0 or _v.get("path") == _tgt0:
                    _existing = _k
                    break
            if _existing:
                _id = _existing
                _PENDING_EDITS[_id].update({"kind": "edit", "path": _tgt0, "target": _tgt0,
                                            "before": str(before or ""), "after": str(after or ""),
                                            "ts": time.time(), "label": str(label)[:80]})
            else:
                _PENDING_EDITS[_id] = {"kind": "edit", "path": _tgt0, "target": _tgt0,
                                       "before": str(before or ""), "after": str(after or ""),
                                       "ts": time.time(), "label": str(label)[:80], "sid": _sid0}
            if len(_PENDING_EDITS) > 50:
                _old = sorted(_PENDING_EDITS, key=lambda k: _PENDING_EDITS[k]["ts"])[:len(_PENDING_EDITS) - 50]
                for _k in _old:
                    _PENDING_EDITS.pop(_k, None)
        try:
            emit_event({"type": "edit_pending", "id": _id, "path": str(path), "diff": _diff,
                        "sid": str(_CUR_SID_V.get() or "")})
        except Exception:
            pass
        try:  # WEBPUSH_APPROVAL_V1
            _push_notify_async("GAMACODE needs your input", str(path)[:140], tag="appr-" + str(_id),
                               url="/ui?sid=" + str(_CUR_SID_V.get() or ""))
        except Exception:
            pass
        return {"ok": False, "pending": "edit", "id": _id, "path": str(path), "diff": _diff,
                "hint": "The edit was NOT saved. Awaiting approval: POST /approve_edit with id=%s and allow=true" % _id}
    except Exception as e:
        return {"ok": False, "err": "pending: %s" % str(e)[:150]}


