"""Extracted from gama_harness (gama_task_state_save); live harness context resolved at call time."""


def task_state_save(harness, sid, text="", status="running", traj=None, extra=None):
    """TASK_STATE_V1: jedan perzistentan zapis zadatka za 'nastavi'."""
    h = harness
    _PUBMEM = h._PUBMEM
    _external_profile = h._external_profile
    _secret_scrub = h._secret_scrub
    _todo_read = h._todo_read
    try:
        _ext_ts = bool(_external_profile())
        import gama_memory_service as _MSt
        import gama_evidence as _GEt
        _txt = str(text or "")
        _b = _GEt.get(sid) or {}
        _prev = ((_PUBMEM.load_task(sid) if _PUBMEM is not None else None) if _ext_ts else (_MSt.task_load(sid) or {})) or {}
        _goal = str(_b.get("text") or _txt or "").strip()
        if (not _goal or _goal.lower().startswith(("nastavak", "nastavi"))) and _prev.get("goal"):
            _goal = str(_prev.get("goal"))
        if not _goal:
            _goal = str(_prev.get("goal") or "")
        if not _goal:
            return None
        plan = []
        try:
            _td = _todo_read(sid) or {}
            for it in (_td.get("items") or [])[:20]:
                plan.append({"text": str(it.get("text") or it.get("content") or "")[:200],
                             "status": "done" if (it.get("done") or it.get("status") == "done") else str(it.get("status") or "open")})
        except Exception:
            plan = []
        if not plan and _prev.get("plan"):
            plan = _prev.get("plan")
        edits = []
        try:
            for e in (_b.get("edits") or [])[-20:]:
                edits.append(str(e.get("path") or ""))
        except Exception:
            edits = []
        if not edits and _prev.get("files_touched"):
            edits = list(_prev.get("files_touched"))
        last_tool = None
        try:
            for t in reversed(traj or []):
                if isinstance(t, dict) and t.get("tool"):
                    last_tool = {"name": str(t.get("tool")), "ok": bool(t.get("ok")),
                                 "args": str(t.get("args"))[:200]}
                    break
        except Exception:
            last_tool = None
        if not last_tool:
            try:
                _cmds = _b.get("commands") or []
                if _cmds:
                    _c = _cmds[-1]
                    last_tool = {"name": "run", "ok": bool(_c.get("ok")), "args": str(_c.get("cmd"))[:200]}
            except Exception:
                pass
        if not last_tool and _prev.get("last_tool"):
            last_tool = _prev.get("last_tool")
        tests = _b.get("tests") or {}
        last_test = {}
        if tests.get("ran"):
            last_test = {"cmd": str(tests.get("cmd") or "")[:200], "rc": tests.get("rc"), "ok": tests.get("ok")}
        elif _prev.get("last_test"):
            last_test = _prev.get("last_test")
        try:
            _goal = _secret_scrub(str(_goal))[:1000]
            if isinstance(last_tool, dict):
                last_tool = dict(last_tool, args=_secret_scrub(str(last_tool.get("args") or ""))[:200])
            if isinstance(last_test, dict) and last_test.get("cmd"):
                last_test = dict(last_test, cmd=_secret_scrub(str(last_test.get("cmd")))[:200])
        except Exception:
            pass
        st = {"schema_version": 1, "type": "task_state", "sid": str(sid),
              "status": str(status or "running"), "goal": _goal[:1000], "plan": plan,
              "current_step": int((extra or {}).get("step") or _prev.get("current_step") or 0),
              "last_tool": last_tool, "files_touched": edits[-20:], "last_test": last_test,
              "open_items": [str(x.get("text") or "") for x in plan if x.get("status") != "done"][:10]
                            or (_prev.get("open_items") or []),
              "created_at": _prev.get("created_at")}
        if _ext_ts:
            if _PUBMEM is not None:
                _PUBMEM.save_task(sid, st)
        else:
            _MSt.task_save(sid, st)
        return st
    except Exception:
        return None


