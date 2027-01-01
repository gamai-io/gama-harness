"""Extracted from gama_harness (_pending_add_cmd) into gama_core.sessions.pending_add_cmd; live harness context resolved at call time."""


def _pending_add_cmd(harness, cmd):
    """APPROVE_GATE_CMD_V1: shell command that writes -> waits for approval."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _PENDING_EDITS = h._PENDING_EDITS
    _PENDING_LOCK = h._PENDING_LOCK
    _cmd_target = h._cmd_target
    _push_notify_async = h._push_notify_async
    emit_event = h.emit_event
    time = h.time
    try:
        _id = "edc_%d_%s" % (int(time.time() * 1000), __import__("uuid").uuid4().hex[:8])
        _cmd = str(cmd or "")
        _sid1 = str(_CUR_SID_V.get() or "")
        _tgt = _cmd_target(_cmd)
        with _PENDING_LOCK:
            _ex2 = None
            for _k2, _v2 in list(_PENDING_EDITS.items()):
                if _v2.get("sid", "") != _sid1:
                    continue
                if _tgt and (_v2.get("target") == _tgt or _v2.get("path") == _tgt):
                    _ex2 = _k2
                    break
                if _v2.get("kind") == "cmd" and _v2.get("cmd") == _cmd:
                    _ex2 = _k2
                    break
            if _ex2:
                _id = _ex2
                _PENDING_EDITS[_id].update({"kind": "cmd", "cmd": _cmd, "target": _tgt, "ts": time.time()})
            else:
                _PENDING_EDITS[_id] = {"kind": "cmd", "cmd": _cmd, "path": _cmd[:120], "target": _tgt,
                                       "before": "", "after": "", "ts": time.time(), "label": "shell", "sid": _sid1}
        try:
            emit_event({"type": "edit_pending", "id": _id, "path": "shell: " + _cmd[:160], "cmd": _cmd,
                        "diff": "", "sid": str(_CUR_SID_V.get() or "")})
        except Exception:
            pass
        try:  # WEBPUSH_APPROVAL_CMD_V1
            _push_notify_async("GAMACODE needs your input", ("shell: " + _cmd)[:140], tag="appr-" + str(_id),
                               url="/ui?sid=" + str(_CUR_SID_V.get() or ""))
        except Exception:
            pass
        return {"ok": False, "pending": "command", "id": _id, "cmd": _cmd,
                "hint": "The command was NOT executed. Awaiting approval: POST /approve_edit with id=%s and allow=true" % _id}
    except Exception as e:
        return {"ok": False, "err": "pending cmd: %s" % str(e)[:150]}

