"""Extracted from gama_harness (gama_ui_tool_result); live harness context resolved at call time."""


def ui_tool_result(harness, name, ok, ms, result, sid=None):
    h = harness
    _UI_EVT_LOCK = h._UI_EVT_LOCK
    _UI_EVT_META = h._UI_EVT_META
    _live_track_tool_result = h._live_track_tool_result
    _secret_scrub = h._secret_scrub
    _ui_human_result = h._ui_human_result
    _ui_state = h._ui_state
    _ui_status = h._ui_status
    emit_event = h.emit_event
    time = h.time
    try:
        _n = str(name or "")
        if not _n or _n in _UI_EVT_META:
            return
        _txt = _ui_human_result(result)
        if len(_txt) > 4000:
            _txt = _txt[:4000]
        _sid, _st = _ui_state(sid)
        _tidr = None
        try:
            with _UI_EVT_LOCK:
                _qids = (_st.get("tool_ids") or {}).get(_n) or []
                if _qids:
                    _tidr = _qids.pop(0)
        except Exception:
            _tidr = None
        _live_track_tool_result(_sid, _n, bool(ok), ms, _secret_scrub(_txt)[:2000], _tidr)
        _d = {"type": "tool_result", "name": _n, "ok": bool(ok),
              "ms": int(ms or 0), "text": _secret_scrub(_txt)[:4000],
              "ts": int(time.time())}
        if _tidr:
            _d["id"] = _tidr
        try:
            _raw = result if isinstance(result, dict) else {}
            _diff = _raw.get("diff") or _raw.get("patch") or ""
            if isinstance(_diff, dict):
                _diff = _diff.get("text") or ""
            _diff = str(_diff or "")
            if _diff:
                _d["diff"] = _diff[:4000]
                _lines = _diff.split("\n")
                _new = [l for l in _lines if l.startswith("+++ ")]
                _old = [l for l in _lines if l.startswith("--- ")]
                _heads = _new if _new else _old
                _tag = "+++ " if _new else "--- "
                _files = []
                _seen = {}
                _cur = None
                for _ln in _lines:
                    if _ln.startswith(_tag) and _heads:
                        _p = _ln[4:].strip()
                        if _p.startswith("b/") or _p.startswith("a/"):
                            _p = _p[2:]
                        if _p and _p != "/dev/null":
                            if _p not in _seen:
                                _seen[_p] = {"path": _p, "add": 0, "del": 0}
                                _files.append(_seen[_p])
                            _cur = _seen[_p]
                        continue
                    if _ln.startswith("+++ ") or _ln.startswith("--- "):
                        continue
                    if _cur is None:
                        continue
                    if _ln.startswith("+"):
                        _cur["add"] += 1
                    elif _ln.startswith("-"):
                        _cur["del"] += 1
                if not _files:
                    _fp = _raw.get("path") or _raw.get("file") or _raw.get("filepath")
                    if _fp:
                        _a = sum(1 for _l in _lines if _l.startswith("+") and not _l.startswith("+++"))
                        _r = sum(1 for _l in _lines if _l.startswith("-") and not _l.startswith("---"))
                        _files = [{"path": str(_fp), "add": _a, "del": _r}]
                if _files:
                    _d["diff_files"] = _files[:20]
        except Exception:
            pass
        if _sid:
            _d["sid"] = _sid
        emit_event(_d)
        _ui_status("%s: %s" % (_n[:60], "ok" if ok else "greska"), sid=sid)
    except Exception:
        pass


