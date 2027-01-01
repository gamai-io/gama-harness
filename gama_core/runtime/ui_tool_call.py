"""Extracted from gama_harness (_ui_tool_call) into gama_core.runtime.ui_tool_call; live harness context resolved at call time."""


def _ui_tool_call(harness, name, args, sid=None):
    h = harness
    _UI_EVT_LOCK = h._UI_EVT_LOCK
    _UI_EVT_META = h._UI_EVT_META
    _brain_beat = h._brain_beat
    _live_track_tool_call = h._live_track_tool_call
    _re = h._re
    _subagent_active_update = h._subagent_active_update
    _ui_brief_args = h._ui_brief_args
    _ui_phase = h._ui_phase
    _ui_state = h._ui_state
    _ui_status = h._ui_status
    emit_event = h.emit_event
    time = h.time
    try:
        _n = str(name or "")
        if not _n or _n in _UI_EVT_META:
            return
        _brain_beat("harness", sid or "main", "tool: " + _n[:60])  # BRAIN_BEAT_V1
        _sid, st = _ui_state(sid)
        _first = not bool(st.get("tools"))
        with _UI_EVT_LOCK:
            st["tools"] = True
            _tid = "u%d" % int(st.get("tid_seq") or 0)
            st["tid_seq"] = int(st.get("tid_seq") or 0) + 1
            st.setdefault("tool_ids", {}).setdefault(_n, []).append(_tid)
        if _first:
            _ui_phase("tools", sid=sid)
        _brief = _ui_brief_args(args)
        _pv = ""
        try:
            if isinstance(_brief, dict):
                for _pk in ("command", "cmd", "path", "file", "filename", "text", "query", "pattern", "url", "q", "action"):
                    if isinstance(_brief.get(_pk), str) and _brief.get(_pk):
                        _pv = _brief[_pk]
                        break
                if not _pv:
                    _pv = " ".join("%s=%s" % (k, v) for k, v in list(_brief.items())[:3])
            _pv = _re.sub(r"\s+", " ", str(_pv)).strip()[:200]
        except Exception:
            _pv = ""
        _live_track_tool_call(_sid, _n, _brief, _pv, _tid)
        try:  # SUBAGENT_PROGRESS_ACTIVE_V1
            if _sid and str(_sid).startswith("sub-"):
                _subagent_active_update(str(_sid), status="running", tool=str(_n)[:80],
                                        status_text=("tool: " + str(_n)[:80]),
                                        step=int(st.get("step") or 0))
        except Exception:
            pass
        _d = {"type": "tool_call", "id": _tid, "name": _n, "args": _brief, "preview": _pv,
              "step": int(st.get("step") or 0), "ts": int(time.time())}
        if _sid:
            _d["sid"] = _sid
        emit_event(_d)
        _ui_status("alat: %s" % _n[:80], sid=sid)
    except Exception:
        pass

