"""Extracted _run_agent_p2 (GAMA_AGENT_LOOP_V1); live harness context resolved at call time."""
from gama_core.llm.context_overflow import is_overflow, recover
try:  # CANCEL_TOKEN_V1
    from gama_core.agent.cancel_token import (
        reset_sid as _ct_reset_sid, token_for as _ct_token_for,
        cancel_sid as _ct_cancel_sid, clear_sid as _ct_clear_sid,
    )
except Exception:
    _ct_reset_sid = _ct_token_for = _ct_cancel_sid = _ct_clear_sid = None


def run_agent_p2(harness, text, sid, max_steps=12, model=None, mode="write"):
    """GAMA_AGENT_LOOP_V1: code task through gama_agent.AgentLoop (monolith remains fallback)."""
    h = harness
    CONFIG = h.CONFIG
    PRODUCT_SYSTEM_PROMPT = h.PRODUCT_SYSTEM_PROMPT
    _AGENT_PROGRESS = h._AGENT_PROGRESS
    _HARBOR_BRIDGE_TOOLS = h._HARBOR_BRIDGE_TOOLS
    _P2_DEFERRED_CORE = h._P2_DEFERRED_CORE
    _P2_PLAN_TOOLS = h._P2_PLAN_TOOLS
    _P2_READ_TOOLS = h._P2_READ_TOOLS
    _P2_TOOLS = h._P2_TOOLS
    _P2_WRITE_NAMES = h._P2_WRITE_NAMES
    _SUBAGENT_MAX_STEPS = h._SUBAGENT_MAX_STEPS
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _TOOL_MODE_LISTS = h._TOOL_MODE_LISTS
    _apply_tool_limit = h._apply_tool_limit
    _cancel_sid_io = h._cancel_sid_io
    _external_profile = h._external_profile
    _final_test_verify = h._final_test_verify
    _harbor_bridge_active = h._harbor_bridge_active
    _harbor_bridge_file_stats = h._harbor_bridge_file_stats
    _harbor_task_discipline_hint = h._harbor_task_discipline_hint
    _hist_for_agent = h._hist_for_agent
    _kill_active_pgids = h._kill_active_pgids
    _lean_tool_name = h._lean_tool_name
    _memory_pack = h._memory_pack
    _model_canonical = h._model_canonical
    _otel_begin = h._otel_begin
    _otel_end = h._otel_end
    _p2_code_mode_enabled = h._p2_code_mode_enabled
    _p2_code_mode_schema = h._p2_code_mode_schema
    _p2_deferred_core_names = h._p2_deferred_core_names
    _p2_deferred_enabled = h._p2_deferred_enabled
    _p2_load_tools_schema = h._p2_load_tools_schema
    _p2_wall_budget = h._p2_wall_budget
    _plan_make = h._plan_make
    _plan_mode_active = h._plan_mode_active
    _prompt_snapshot_apply = h._prompt_snapshot_apply
    _re = h._re
    _sid_fact_get = h._sid_fact_get
    _stop_flag_set = h._stop_flag_set
    _stop_flagged = h._stop_flagged
    _sys_prompt = h._sys_prompt
    _task_targets = h._task_targets
    _todo_read = h._todo_read
    _tool_mode_current = h._tool_mode_current
    _tool_mode_filter = h._tool_mode_filter
    _tool_search_core_schema = h._tool_search_core_schema
    _toolset_allowed = h._toolset_allowed
    _truncate = h._truncate
    _ui_status = h._ui_status
    all_tools = h.all_tools
    emit_event = h.emit_event
    exec_tool = h.exec_tool
    json = h.json
    llm_chat = h.llm_chat
    llm_chat_stream = h.llm_chat_stream
    log = h.log
    os = h.os
    threading = h.threading
    time = h.time
    try:
        import gama_agent as _A2
        from gama_agent.types import LoopBudget
        _p2_def_on = _p2_deferred_enabled()
        _p2_cm_on = _p2_code_mode_enabled() and mode == "write"
        _raw_tools = list(all_tools() or [])
        if _p2_cm_on and not any(
                isinstance(_t, dict) and (
                    ((_t.get("function") or {}).get("name") or _t.get("name")) == "code_mode")
                for _t in _raw_tools):
            _raw_tools.append(_p2_code_mode_schema())
        _raw_names_all = {((_t.get("function") or {}).get("name") or _t.get("name"))
                          for _t in _raw_tools if isinstance(_t, dict)}
        _schemas = []
        for _t in _raw_tools:
            try:
                _n = (_t.get("function") or {}).get("name") or _t.get("name")
            except Exception:
                _n = None
            _allowed = (_P2_TOOLS if mode == "write" else
                        (_P2_PLAN_TOOLS if mode == "plan" else _P2_READ_TOOLS))
            try:
                if _tool_mode_current(model) == "max":
                    _allowed = set(_raw_names_all)
            except Exception:
                pass
            if _p2_cm_on:
                _allowed = set(_allowed) | {"code_mode"}
            if _harbor_bridge_active(sid):
                _allowed = set(_allowed) | {"process"}  # HARBOR_BG_JOB_V1: polling handle
            if _p2_def_on:
                # reuse existing native tool_search/load_tools if present in TOOLS
                _allowed = set(_allowed) | ({"tool_search", "load_tools"} & _raw_names_all)
            if _n in _allowed and _toolset_allowed(_n):
                _schemas.append(_t)
        if _harbor_bridge_active(sid):
            _schemas = [t for t in _schemas
                        if ((t.get("function") or {}).get("name") or t.get("name")) in _HARBOR_BRIDGE_TOOLS]
        try:
            _tmode_p2 = _tool_mode_current(model)
            if _tmode_p2 == "max":
                # hidden max mode: allow every registry schema in P2 too (owner/admin only via handler gate)
                _schemas = [t for t in _raw_tools if _toolset_allowed(_lean_tool_name(t))]
                try:
                    if _p2_def_on:
                        _schemas = _p2_active_schemas()
                except Exception:
                    pass
            elif _tmode_p2 == "lean":
                _schemas = _tool_mode_filter(_schemas, "lean", text=text, model=model)
            elif _tmode_p2 in _TOOL_MODE_LISTS:
                _schemas = _tool_mode_filter(_schemas, _tmode_p2, text=text, model=model)
            _schemas = _apply_tool_limit(_schemas)
        except Exception:
            pass
        if not _schemas:
            return None

        # loaded tools are permanently added to _active_real (max = all allowed tools).
        _all_allowed_schemas = list(_schemas)
        _active_real = list(_schemas)
        _p2_loader_lock = threading.Lock()
        _p2_by_name = {}
        for _t in _all_allowed_schemas:
            try:
                _n = (_t.get("function") or {}).get("name") or _t.get("name")
            except Exception:
                _n = None
            if _n and _n not in _p2_by_name:
                _p2_by_name[_n] = _t
        if _p2_def_on:  # P2_DEFERRED_MCP_V1 (batch193): keep deferred MCP/plugin schemas loadable by name
            try:
                _p2_mcp_ok = (mode == "write") and not _harbor_bridge_active(sid)
                if _p2_mcp_ok:
                    try:
                        _tm_ex = str(_tool_mode_current(model) or "")
                    except Exception:
                        _tm_ex = ""
                    if _tm_ex == "lean" or (_tm_ex and _tm_ex in _TOOL_MODE_LISTS):
                        _p2_mcp_ok = False
                if _p2_mcp_ok:
                    from gama_core.agent.deferred_tool_stubs import deferred_mcp_catalog as _dmcp
                    for _n, _t in _dmcp(h, _raw_tools, existing_names=_p2_by_name.keys()):
                        if _n not in _p2_by_name:
                            _p2_by_name[_n] = _t
            except Exception:
                pass
        _p2_max_schemas = len(_p2_by_name)
        _p2_has_native_loader = "load_tools" in _p2_by_name
        if _p2_def_on:
            _core_set = set(_p2_deferred_core_names())
            if _p2_cm_on:
                _core_set.add("code_mode")
            _active_real = [_t for _t in _all_allowed_schemas
                            if (((_t.get("function") or {}).get("name") or _t.get("name")) in _core_set)]
            if not _active_real:  # neispravan GAMA_P2_DEFERRED_CORE -> default core
                _core_set = set(_P2_DEFERRED_CORE)
                if _p2_cm_on:
                    _core_set.add("code_mode")
                _active_real = [_t for _t in _all_allowed_schemas
                                if (((_t.get("function") or {}).get("name") or _t.get("name")) in _core_set)]
            if not _active_real:
                _active_real = list(_all_allowed_schemas[:1])
            if "tool_search" in _core_set and "tool_search" not in _p2_by_name:
                try:
                    _active_real.append(_tool_search_core_schema())
                    _p2_max_schemas += 1
                except Exception:
                    pass
            if _p2_has_native_loader and _p2_by_name["load_tools"] not in _active_real \
                    and len(_active_real) < _p2_max_schemas:
                _active_real.append(_p2_by_name["load_tools"])
            _schemas = list(_active_real)
            if not _p2_has_native_loader and len(_schemas) < _p2_max_schemas:
                _schemas.append(_p2_load_tools_schema())

        def _p2_active_schemas():
            if not _p2_def_on:
                return _schemas
            with _p2_loader_lock:
                _out = list(_active_real)
            if (not _p2_has_native_loader) and _p2_max_schemas > 0 and len(_out) < _p2_max_schemas:
                _out.append(_p2_load_tools_schema())
            return _out

        def _p2_load_tools(args):
            _a = args if isinstance(args, dict) else {}
            _raw_names = _a.get("names")
            if _raw_names is None:
                _raw_names = _a.get("name")
            if isinstance(_raw_names, str):
                _raw_names = [x.strip() for x in _raw_names.split(",") if x.strip()]
            elif not isinstance(_raw_names, (list, tuple, set)):
                _raw_names = []
            _req = []
            for _x in _raw_names:
                _n = str(_x or "").strip()
                if _n and _n not in _req:
                    _req.append(_n)
            if not _req:
                return {"ok": False, "err": "load_tools requires 'names' (list of tool names)."}
            _added, _already, _rejected, _skipped = [], [], [], []
            with _p2_loader_lock:
                _have = {((_t.get("function") or {}).get("name") or _t.get("name"))
                         for _t in _active_real}
                for _n in _req:
                    if _n not in _p2_by_name:
                        _rejected.append(_n)
                        continue
                    if _n in _have:
                        _already.append(_n)
                        continue
                    if len(_active_real) >= _p2_max_schemas:
                        _skipped.append(_n)
                        continue
                    _active_real.append(_p2_by_name[_n])
                    _have.add(_n)
                    _added.append(_n)
                _act = [((_t.get("function") or {}).get("name") or _t.get("name"))
                        for _t in _active_real]
            _res = {"ok": bool(_added or _already), "loaded": _added, "already": _already,
                    "rejected": _rejected, "active": _act}
            if _skipped:
                _res["skipped"] = _skipped
                _res["max_schemas"] = _p2_max_schemas
            if not _res["ok"]:
                if _rejected:
                    _res["err"] = "unknown or disallowed tools: " + ", ".join(_rejected)
                elif _skipped:
                    _res["err"] = "max tools reached (%d)" % _p2_max_schemas
                else:
                    _res["err"] = "load_tools: nista nije ucitano"
            return _res

        def _p2_absorb_tool_search(_r):
            if not _p2_def_on or not isinstance(_r, dict):
                return
            _names = []
            if isinstance(_r.get("names"), list):
                _names.extend(_r.get("names"))
            for _key in ("tools", "tool_search"):
                for _t in (_r.get(_key) or []):
                    if isinstance(_t, dict):
                        _n = (_t.get("function") or {}).get("name") or _t.get("name")
                        if _n:
                            _names.append(_n)
            if _names:
                try:
                    _p2_load_tools({"names": _names})
                except Exception:
                    pass

        def _llm(msgs, tools):
            if _stop_flagged(sid):
                return {"content": "", "tool_calls": [], "error": "stopped"}
            _llm_tools = _p2_active_schemas() if _p2_def_on else (tools or [])
            try:
                log("P2_LLM_PROBE_V1: mode=%s tools=%d names=%s" % (
                    mode, len(_llm_tools),
                    ",".join(str((t.get("function") or {}).get("name") or "") for t in _llm_tools)[:200]))
            except Exception:
                pass
            _mdl_p2 = model
            try:
                _mdl_p2 = model or _model_canonical()
            except Exception:
                _mdl_p2 = model
            try:  # P2_DEFERRED_STUB_TAIL_V1 (batch193)
                if _p2_def_on:
                    from gama_core.agent.deferred_tool_stubs import apply_deferred_stubs as _apply_dstubs_p2
                    _msgs_stub = _apply_dstubs_p2(h, msgs, list(_p2_by_name.values()), _llm_tools)
                    if isinstance(_msgs_stub, list):
                        msgs = _msgs_stub
            except Exception:
                pass
            try:
                msgs = _prompt_snapshot_apply(msgs, tools=(_llm_tools or None), sid=sid, model=_mdl_p2)
            except Exception:
                pass
            _tmo_llm = float(os.environ.get("GAMA_AGENT_LOOP_LLM_S", "300") or 300)
            try:
                if _harbor_bridge_active(sid):
                    _tmo_llm = max(_tmo_llm, float(os.environ.get("GAMA_HARBOR_LLM_S", "150") or 150))
            except Exception:
                pass
            _r = None
            _m = {}
            try:
                _p2_stream_on = str(os.environ.get("GAMA_P2_STREAM", "1")).strip().lower() not in ("0", "false", "off", "no")
            except Exception:
                _p2_stream_on = True
            def _p2_on_content(_dt):
                try:
                    emit_event({"type": "gama_text", "text": str(_dt), "sid": str(sid or "")})
                except Exception:
                    pass
            def _p2_on_reason(_dt):
                try:
                    emit_event({"type": "gama_reason", "text": str(_dt), "sid": str(sid or "")})
                except Exception:
                    pass
            for _att in range(3):
                if _stop_flagged(sid):
                    break
                if _att > 0:
                    try:
                        emit_event({"type": "gama_reset", "sid": str(sid or "")})
                    except Exception:
                        pass
                if _p2_stream_on:
                    _r = llm_chat_stream(msgs, tools=_llm_tools or None, timeout=_tmo_llm, model=_mdl_p2,
                                         on_content=_p2_on_content, on_reason=_p2_on_reason)
                else:
                    _r = llm_chat(msgs, tools=_llm_tools or None, timeout=_tmo_llm, model=_mdl_p2)
                _m = (_r or {}).get("message") or {}
                if _m or ("content" in (_r or {}) or "tool_calls" in (_r or {})):
                    break
                _err_p2 = str((_r or {}).get("err") or (_r or {}).get("error") or "")
                if _err_p2 and is_overflow(_err_p2) and _att < 2:
                    _nm_p2, _oi_p2 = recover(msgs, model=_mdl_p2, level=min(3, _att + 1))
                    if _oi_p2.get("changed"):
                        msgs = _nm_p2
                        try:
                            log("CONTEXT_OVERFLOW_RETRY_V1 level=%s chars=%s->%s" % (
                                _oi_p2.get("level"), _oi_p2.get("chars_before"),
                                _oi_p2.get("chars_after")), "warn")
                        except Exception:
                            pass
                        try:
                            emit_event({"type": "context_overflow",
                                        "level": _oi_p2.get("level"),
                                        "chars_before": _oi_p2.get("chars_before"),
                                        "chars_after": _oi_p2.get("chars_after"),
                                        "sid": str(sid or "")})
                        except Exception:
                            pass
                        continue
                try:
                    log("P2_LLM_RETRY_V1: attempt=%d/3 sid=%s err=%s" % (
                        _att + 1, str(sid)[:36], str(_err_p2 or "no_message")[:120]))
                except Exception:
                    pass
                if _att < 2:
                    time.sleep(2.0 * (_att + 1))
            # P2_USAGE_PASSTHROUGH_V1: proslijedi usage (tokeni/cost) u loop -> budzet po turnu
            _out_llm = {"content": _m.get("content") or "", "tool_calls": _m.get("tool_calls") or [],
                        "usage": (_r or {}).get("usage") or {}}
            if not _m:
                _out_llm["error"] = str((_r or {}).get("err") or (_r or {}).get("error") or "llm_no_message")[:160]
            return _out_llm

        _schema_names = ",".join(sorted(
            str((t.get("function") or {}).get("name") or "") for t in _schemas
            if (t.get("function") or {}).get("name")))

        # UnboundLocalError was silently swallowed -> _d_wd always "" -> false write_not_persisted).
        _tpaths2 = _task_targets(text)
        try:
            _d_wd = os.path.dirname(os.path.abspath(_tpaths2[0])) if _tpaths2 else ""
        except Exception:
            _d_wd = ""

        def _tool(name, args):
            if _stop_flagged(sid):
                return {"ok": False, "output": "STOPPED by user", "error": "stopped"}
            if _p2_def_on and str(name) == "load_tools":
                _lr = _p2_load_tools(args)
                return {"ok": bool(_lr.get("ok")),
                        "output": json.dumps(_lr, ensure_ascii=False, default=str)[:4000],
                        "error": str(_lr.get("err") or "")[:160],
                        "meta": {"loaded": _lr.get("loaded") or [],
                                 "rejected": _lr.get("rejected") or []}}
            if mode == "plan" and str(name) in _P2_WRITE_NAMES:
                return {"ok": False, "output": "PLAN MODE: write tools are disabled",
                        "error": "denied"}
            _prev = getattr(_TOOLSPEC_TLS, "raw", None)
            _ocm, _osp = _otel_begin("tool:" + str(name),
                                     {"tool": str(name), "sid": str(sid or "")[:80]})
            try:
                try:
                    if _p2_def_on:
                        _sn_now = ",".join(sorted(
                            str((t.get("function") or {}).get("name") or "")
                            for t in _p2_active_schemas()
                            if (t.get("function") or {}).get("name")))
                    else:
                        _sn_now = _schema_names
                    if _sn_now:
                        _TOOLSPEC_TLS.raw = _sn_now
                    _r = exec_tool(name, args or {})
                except BaseException as _oe:
                    _otel_end(_ocm, _osp, {"ok": False, "error": type(_oe).__name__}, _oe)
                    raise
            finally:
                try:
                    _TOOLSPEC_TLS.raw = _prev
                except Exception:
                    pass
            if _p2_def_on and str(name) == "tool_search":
                _p2_absorb_tool_search(_r)
            _otel_end(_ocm, _osp, {
                "ok": bool(_r.get("ok")) if isinstance(_r, dict) else bool(_r),
                "error": (str(_r.get("err") or _r.get("error") or "")[:160] if isinstance(_r, dict) else ""),
            })
            if not isinstance(_r, dict):
                _r = {"ok": bool(_r), "output": str(_r)[:2000]}
            # FS_EDIT_VERIFY_V1 (Codex P1#3): fs_edit "ok" must be confirmed on disk.
            try:
                if (not _harbor_bridge_active(sid)) and str(name) == "fs_edit" and isinstance(_r, dict) and _r.get("ok"):
                    _ep = str((args or {}).get("path") or (args or {}).get("file") or "")
                    _old = str((args or {}).get("old") or "")
                    _new = str((args or {}).get("new") or "")
                    if _ep and _old and _new:
                        _ap2 = _ep if os.path.isabs(_ep) else os.path.join(_d_wd or os.getcwd(), _ep)
                        try:
                            _disk2 = open(_ap2, encoding="utf-8", errors="replace").read()
                        except Exception:
                            _disk2 = None
                        if _disk2 is None or _new not in _disk2:
                            _r = dict(_r); _r["ok"] = False
                            _r["err"] = "edit_not_persisted: new text nije u fajlu na disku"
                            log("FS_EDIT_VERIFY_V1: %s not persisted" % _ap2)
            except Exception:
                pass
            try:
                if (not _harbor_bridge_active(sid)) and str(name) == "fs_write" and isinstance(_r, dict) and _r.get("ok"):
                    _pa = str((args or {}).get("path") or (args or {}).get("file") or "")
                    _pc = (args or {}).get("content")
                    if _pa and isinstance(_pc, str):
                        _ap = _pa if os.path.isabs(_pa) else os.path.join(_d_wd or os.getcwd(), _pa)
                        try:
                            _disk = open(_ap, encoding="utf-8", errors="replace").read()
                        except Exception:
                            _disk = None
                        if _disk is None or _disk != _pc:
                            _r = dict(_r); _r["ok"] = False
                            _r["err"] = "write_not_persisted: sadrzaj na disku se ne poklapa sa poslanim"
                            log("FS_WRITE_VERIFY_V1: %s not persisted" % _ap)
            except Exception:
                pass
            _out = _truncate(_r, 8000)
            # SHELL_WRITE_PERSIST_V1 (2026-12-16): shell redirection in the sandbox does not have to
            try:
                if (not _harbor_bridge_active(sid)) and str(name) in ("shell", "run") and _r.get("ok"):
                    _cmd_s = str((args or {}).get("cmd") or (args or {}).get("command") or "")
                    _mred = _re.search(r">>?\s*([^\s;|&]+)", _cmd_s)
                    if _mred and _cmd_s.strip():
                        _tgt = _mred.group(1).strip("'\"")
                        if not os.path.isabs(_tgt):
                            _tgt = os.path.join(os.getcwd(), _tgt)
                        if not os.path.exists(_tgt):
                            _r = {"ok": False, "rc": 1,
                                  "out": str((_r.get("meta") or {}).get("out") or "")[:400],
                                  "err": "shell_write_not_persisted: write via shell was not persisted"
                                         "perzistirao; koristi fs_write/fs_edit"}
                            _out = _truncate(_r, 8000)
            except Exception:
                pass
            return {"ok": bool(_r.get("ok")), "output": _out,
                    "error": str(_r.get("err") or _r.get("gate") or "")[:600],
                    "meta": {k: _r.get(k) for k in ("rc", "out", "path", "gate", "file_conflict",
                                                    "job_id", "pid", "status", "log", "running")
                             if _r.get(k) is not None}}

        if _external_profile():
            try:
                _sys = _sys_prompt()
            except Exception:
                _sys = PRODUCT_SYSTEM_PROMPT
        else:
            _sys = ("You are GAMA coding agent. Use tools to inspect and modify files. "
                    "Run the relevant test/build after editing. Do not claim success without rc=0 output.")
        if mode == "plan":
            _sys = ("You are GAMA in PLAN MODE: read-only. Do not edit or write files. "
                    "Inspect with fs_read/fs_grep/fs_glob and return a concrete step plan.")
        _hint = _sys + (" Use fs_write/fs_edit for files; run/shell is a sandbox where redirection writes may not persist to the host.")
        if _re.search(r"(?i)\b(?:koristi|koristite|use)\s+(?:mail_draft|make_doc|make_pdf|ponuda)\b", str(text or "")):
            _hint += (" Ako alat vrati putanju ili [FILE], to je dokaz da je fajl napravljen; "
                      "ne ponavljaj isti alat i ne pravi dodatne provjere.")
        # FINAL_OUTPUT_V1 (audit H11): at the end, state the actual stdout of the executed command; do not mix
        # nepovezani repo/memoriju u finalni odgovor.
        _hint += (" Na kraju navedi stvarni izlaz (stdout) komande koju si pokrenuo i drzi se "
                  "samo fajlova iz zadatka (ne spominji nepovezane repoe).")
        if _p2_def_on:
            _hint += " Use load_tools(names=[...]) if you need a tool that is not loaded yet."
        if "subagent_batch" in str(_schemas or ""):
            _hint += (" For 2+ independent parts (research, comparison, multiple files/modules, review angles), "
                      "use subagent_batch with one concrete self-contained task per part instead of doing them serially.")
        if _p2_cm_on:
            _hint += (" Use code_mode to batch multiple read-only tool calls in one Python script "
                      "when reading/analyzing (call_tool(name, args)); its token only allows the "
                      "code_mode allowlist (GAMA_CODE_MODE_BROAD opts into safe read-only extras).")
        try:
            _sfacts = _sid_fact_get(sid) or []
            if _sfacts:
                _hint += ("\nSESIJSKI PODACI (vaze u ovoj sesiji):\n" +
                          "\n".join("- " + str(_f) for _f in _sfacts[-8:]))
        except Exception:
            pass
        try:  # P2_MEMORY_ALWAYS_V1: memory pack + todos for every profile (not only external)
            _mp2 = _memory_pack(str(text or ""), sid=str(sid or ""))
            if _mp2:
                _hint += "\n\n" + _mp2
            _tdo2 = _todo_read(str(sid or "")) if sid else {}
            _ti2 = (_tdo2 or {}).get("items") or []
            if _ti2:
                _hint += "\n\nTODOS:\n" + "\n".join(
                    "- [%s] %s" % ("done" if x.get("done") else str(x.get("status") or "todo"),
                                   str(x.get("text") or "")[:160]) for x in _ti2[:12])
        except Exception:
            pass
        if mode == "write":
            _hint += (" Ako u radnom direktoriju postoje testovi koji NISU tvoji, ne popravljaj ih; "
                      "pokreni samo test za fajl koji si mijenjao (npr. pytest test_x.py). "
                      "Za jednostavan fajl zadatak: 1 upis + 1 provjera pa odgovori; ne ponavljaj iste provjere.")
            try:
                if _harbor_bridge_active(sid):
                    # HARBOR_HINTS_EXTERNAL_V1: benchmark disciplina zivi u adapteru
                    # (scripts/harbor_task_hints.txt), ne u produkcijskom promptu.
                    _hint += _harbor_task_discipline_hint()
            except Exception:
                pass
            try:
                import gama_deliverables as _GD
                _dpaths = _GD.extract_output_paths(str(text or ""))
                _dhint = _GD.format_deliverable_hint(_dpaths)
                if _dhint:
                    _hint += " " + _dhint
            except Exception:
                pass
        try:
            _wall = _p2_wall_budget(sid)
        except Exception:
            _wall = 3600.0
        _simple2 = bool(_tpaths2) and len(_tpaths2) <= 3 and not _re.search(
            r"(?i)(test|pytest|funkcij|function|klas|class|modul|module|bug|popravi|fix|"
            r"pokreni|izvr[sš]i|provjeri|run|execut|ejecuta|ausf[uü]hr|build|compile|cython|"
            r"recover|decrypt|optimiz|optimis|forensic|install|numpy|pip|make|compile|"
            r"запуст|выполн|実行|실행)", str(text or ""))
        if _harbor_bridge_active(sid):
            _simple2 = False  # HARBOR_FULL_BUDGET_V1: benchmark taskovi nisu "simple file" clamp
        _must2 = [x for x in _tpaths2 if not os.path.exists(x)] if (mode == "write" and _simple2) else []
        _ms2 = min(_SUBAGENT_MAX_STEPS, max(8, 6 + 2 * len(_tpaths2))) if (mode == "write" and _simple2) else int(max_steps or 40)
        if _re.search(r"(?i)\b(?:koristi|koristite|use)\s+(?:mail_draft|make_doc|make_pdf|ponuda)\b", str(text or "")):
            _ms2 = min(_ms2, 6)
        _tool_tmo_h = float(os.environ.get("GAMA_LOOP_TOOL_TIMEOUT_S", "600") or 600)
        _ctx_h = int(getattr(LoopBudget(), "max_ctx_chars", 60000) or 60000)
        _mtc_h = max(60, int(os.environ.get("GAMA_LOOP_MAX_TOOL_CALLS", "300") or 300))
        try:
            if _harbor_bridge_active(sid):
                _tool_tmo_h = float(os.environ.get("GAMA_HARBOR_TOOL_TIMEOUT_S", "300") or 300)
                _ctx_h = int(os.environ.get("GAMA_HARBOR_CTX_CHARS", "120000") or 120000)
                _mtc_h = max(60, int(_ms2) * 2)
        except Exception:
            _tool_tmo_h = 0.0
        _dpaths2, _dcheck2 = [], None
        try:
            import gama_deliverables as _GD2
            _dpaths2 = _GD2.extract_output_paths(str(text or ""))
        except Exception:
            _dpaths2 = []
        if _dpaths2 and mode == "write":
            def _dcheck2(paths):
                try:
                    if _harbor_bridge_active(sid):
                        _m = _harbor_bridge_file_stats(paths)
                        if not isinstance(_m, dict) or not _m:
                            return None
                        return [p for p in paths if p in _m and not ((_m.get(p) or 0) > 0)]
                    return [p for p in paths if not (os.path.isfile(p) and os.path.getsize(p) > 0)]
                except Exception:
                    return None
        _prog2 = {}
        def _emit_p2(ev, d=None):
            try:
                _ss = str(sid or "")
                if ev == "tool" and isinstance(d, dict):
                    _ui_status("tool %s: %s" % (d.get("name"), "ok" if d.get("ok") else "failed"),
                               sid=_ss, force=True)
                elif ev in ("doom_nudge", "repair", "deadline_nudge", "confidence_nudge", "prompt_nudge"):
                    _ui_status("agent: %s" % str(ev), sid=_ss)
            except Exception:
                pass
        try:
            _p2_hist = _hist_for_agent(sid)
        except Exception:
            _p2_hist = []
        def _p2_cancel_tool(name, args, reason="timeout"):
            try:
                _kill_active_pgids(str(sid or ""))
            except Exception:
                pass
            if str(reason) == "hard_timeout":
                try:
                    _stop_flag_set(str(sid or ""))
                except Exception:
                    pass
                try:
                    _cancel_sid_io(str(sid or ""))
                except Exception:
                    pass
                try:
                    if _ct_cancel_sid is not None:
                        _ct_cancel_sid(str(sid or ""), "hard_timeout")
                except Exception:
                    pass
        _ctok = None
        try:
            _cts = str(sid or "")
            try:
                _ct_stopped_now = bool(_stop_flagged(sid))
            except Exception:
                _ct_stopped_now = False
            if not _ct_stopped_now:
                _ctok = _ct_reset_sid(_cts) if _ct_reset_sid is not None else None
            else:
                _ctok = _ct_token_for(_cts) if _ct_token_for is not None else None
                if _ctok is not None:
                    try:
                        _ctok.cancel("stopped")
                    except Exception:
                        pass
        except Exception:
            _ctok = None
        _loop = _A2.AgentLoop(_llm, _tool, tools=_schemas,
                              budget=LoopBudget(max_steps=_ms2, wall_s=_wall, repair=1,
                                                tool_timeout_s=_tool_tmo_h, max_ctx_chars=_ctx_h,
                                                max_tool_calls=_mtc_h,
                                                deliverable_paths=_dpaths2,
                                                deliverable_check_fn=_dcheck2,
                                                progress=_prog2),
                              code_task=(mode == "write"), write_intent=(mode == "write"),
                              read_task=(mode in ("read", "plan")), plan_mode=(mode == "plan"),
                              paths_must_exist=_must2, emit=_emit_p2, history=_p2_hist,
                              cancel_fn=_p2_cancel_tool, model=str(model or _model_canonical() or ""),
                              cancel_token=_ctok)
        try:
            _AGENT_PROGRESS[str(sid or "")] = _prog2
        except Exception:
            pass
        try:
            _res = _loop.run(str(text or ""), hint=_hint)
        finally:
            try:
                if _AGENT_PROGRESS.get(str(sid or "")) is _prog2:
                    _AGENT_PROGRESS.pop(str(sid or ""), None)
            except Exception:
                pass
            try:
                if _ct_clear_sid is not None:
                    _ct_clear_sid(str(sid or ""))
            except Exception:
                pass
        _t = _res.as_dict() if hasattr(_res, "as_dict") else dict(_res)
        try:
            _usg = (_t.get("usage") or {}) if isinstance(_t, dict) else {}
            _t["timing"] = {"wall_s": _usg.get("wall_s"), "llm_s": _usg.get("llm_s"),
                            "tool_s": _usg.get("tool_s"), "steps": _t.get("steps"),
                            "mode": mode}
            log("P2_TIMING_V1: sid=%s mode=%s steps=%s wall=%ss llm=%ss tool=%ss" % (
                str(sid)[:36], mode, _t.get("steps"), _usg.get("wall_s"), _usg.get("llm_s"),
                _usg.get("tool_s")))
        except Exception:
            pass
        # UNCERTAINTY_IN_P2_V1 (2026-12-16, sestra Claude H9): isti deterministicki gate i na P2
        try:
            import gama_uncertainty as _GU2
            _uv2 = _GU2.verdict(list(_t.get("trajectory") or []), text=str(text or ""))
            if _uv2.get("level") == "bad" and _t.get("status") == "verified":
                _t["status"] = "unverified"
                _t["gate"] = _t.get("gate") or "uncertainty"
                _t["reason"] = (_t.get("reason") or "") + " | " + str(_uv2.get("say") or "")[:200]
                log("UNCERTAINTY_IN_P2_V1: verified -> unverified (%s)" % str(_uv2.get("signals"))[:120])
        except Exception as _u2e:
            log("UNCERTAINTY_IN_P2_V1 skip: %s" % str(_u2e)[:80], "warn")
        _say = str(_t.get("answer") or "").strip()
        if not _say:
            _say = ("Nisam završio: %s" % str(_t.get("reason") or "bez odgovora"))[:500]
        _p2_verified = _t.get("status") == "verified"
        _p2_edited = any(isinstance(x, dict) and str(x.get("tool")) in ("fs_write", "fs_edit", "apply_patch", "multi_file_edit") and x.get("ok")
                         for x in (_t.get("trajectory") or []))
        _cancel_hit = False
        try:
            if _ctok is not None and _ctok.is_cancelled():
                _cancel_hit = True
            if str(_t.get("gate") or "") == "cancelled" or "cancelled" in str(_t.get("reason") or "").lower():
                _cancel_hit = True
        except Exception:
            _cancel_hit = False
        _p2_ok = (not _cancel_hit) and (_t.get("status") != "failed") and ((not _external_profile()) or _p2_verified or (mode != "write") or (not _p2_edited))
        _out2 = {"ok": _p2_ok, "say": _say[:4000],
                 "verified": _p2_verified,
                 "status": _t.get("status"),
                 "reason": _t.get("reason"),
                 "gate": (_t.get("gate") or None),
                 "engine": "agent-p2", "steps": _t.get("steps"),
                 "timing": _t.get("timing"),
                 "usage": _t.get("usage") or {},
                 "model": model or str(CONFIG.get("model") or "deepseek-flash"),
                 "trajectory": _t.get("trajectory") or [],
                 "proof": {"verified": _p2_verified,
                           "edited": [x.get("args", {}).get("path") for x in (_t.get("trajectory") or [])
                                      if str(x.get("tool")) in ("fs_write", "fs_edit")][:8]}}
        if _cancel_hit:
            _out2["cancelled"] = True
            _out2["stopped"] = True
            _out2["ok"] = False
        if _external_profile() and mode == "write" and _p2_edited and _t.get("status") != "failed":
            try:
                _ftv_p2 = _final_test_verify(sid, _t.get("trajectory") or [], str(text or ""))
                if _ftv_p2:
                    _out2["independent_test"] = {k: _ftv_p2.get(k) for k in ("ok", "cmd", "rc", "n_files", "sec", "timeout")}
                    if _ftv_p2.get("ok") is False:
                        _out2["verified"] = False
                        _out2["ok"] = False
                        _out2["status"] = "unverified"
            except Exception:
                pass
        _plan_already = False
        try:
            _plan_already = bool(_plan_mode_active())
        except Exception:
            _plan_already = False
        if mode == "plan" and not _plan_already:
            try:
                _par2 = _plan_make(sid, text)
                if isinstance(_par2, dict) and _par2.get("ok"):
                    _out2["plan_id"] = _par2["plan_id"]
                    _out2["plan_path"] = _par2["path"]
                    _out2["mode"] = "plan"
                    _out2["say"] = (str(_out2.get("say") or "").rstrip()
                                    + "\n\nPlan je pripremljen (plan mode, bez izvrsenja): %s\n"
                                      "Odobri izvrsenje: POST /plan/%s/build {sid}."
                                      % (_par2["path"], _par2["plan_id"])).strip()[:4000]
            except Exception as _pe2:
                log("P2_PLAN_APPROVAL_V1: %s" % str(_pe2)[:120], "warn")
        return _out2
    except Exception as _e2:
        try:
            log("GAMA_AGENT_LOOP_V1 fail: %s" % str(_e2)[:160], "warn")
        except Exception:
            pass
        return None
