"""Extracted from gama_harness (gama_exec_tool); live harness context resolved at call time."""


def exec_tool(harness, name, args):
    h = harness
    MCP_NAMES = h.MCP_NAMES
    PLUGIN_TOOLS = h.PLUGIN_TOOLS
    _AGENT_TOOL_CTX = h._AGENT_TOOL_CTX
    _CUR_SID_V = h._CUR_SID_V
    _CUR_USER_V = h._CUR_USER_V
    _EFFECTIVE_TEXT = h._EFFECTIVE_TEXT
    _EXEC_CACHE_LOCK = h._EXEC_CACHE_LOCK
    _HANDLER_NAMES = h._HANDLER_NAMES
    _HARBOR_BRIDGE_TOOLS = h._HARBOR_BRIDGE_TOOLS
    _LAST_WRITE = h._LAST_WRITE
    _REP_G = h._REP_G
    _TAINT_ASK_RE = h._TAINT_ASK_RE
    _TAINT_EXTERNAL = h._TAINT_EXTERNAL
    _approval_consume = h._approval_consume
    _approval_record = h._approval_record
    _approvals_ask_bypass = h._approvals_ask_bypass
    _approvals_enabled = h._approvals_enabled
    _auto_diag = h._auto_diag
    _cap_tool_result = h._cap_tool_result
    _code_like = h._code_like
    _coerce_tool_args = h._coerce_tool_args
    _cur_user = h._cur_user
    _doc_tool_gate = h._doc_tool_gate
    _exec_plan_fresh = h._exec_plan_fresh
    _exec_tool_final = h._exec_tool_final
    _external_profile = h._external_profile
    _external_sandbox_gate = h._external_sandbox_gate
    _fsundo_before = h._fsundo_before
    _harbor_bridge_active = h._harbor_bridge_active
    _harbor_bridge_call = h._harbor_bridge_call
    _hk_active = h._hk_active
    _hk_args_blob = h._hk_args_blob
    _hk_emit = h._hk_emit
    _hk_sid = h._hk_sid
    _hook_stop_set = h._hook_stop_set
    _intent_get = h._intent_get
    _no_limit = h._no_limit
    _policy_ask_result = h._policy_ask_result
    _product_desktop = h._product_desktop
    _profile_full = h._profile_full
    _re = h._re
    _read_hash_set = h._read_hash_set
    _read_hash_stale = h._read_hash_stale
    _sa_bypass = h._sa_bypass
    _sandbox_level = h._sandbox_level
    _sandbox_level_gate = h._sandbox_level_gate
    _schema_check = h._schema_check
    _superadmin = h._superadmin
    _taint_active = h._taint_active
    _ui_tool_call = h._ui_tool_call
    _ui_tool_result = h._ui_tool_result
    log = h.log
    os = h.os
    time = h.time
    try:  # TOOL_SCHEMA_COERCE_V1
        args = _coerce_tool_args(str(name), args)
    except Exception:
        pass
    """TOOL_OUTPUT_CAP_V1 + AUTO_HOOKS_V1 + HOOK_EFFECTS_V1: cap + before/after_tool + block/ask/updated_input/system/stop_loop."""
    _t0 = time.time()
    _name = str(name)
    try:
        if _harbor_bridge_active():
            if _name not in _HARBOR_BRIDGE_TOOLS:
                log("HARBOR_BRIDGE_DENY_V1: %s nije dozvoljen u benchmark modu" % _name, "warn")
                return {"ok": False, "denied": "harbor_toolset", "gate": "harbor_toolset",
                        "err": "HARBOR_BRIDGE: tool `%s` is not allowed in benchmark mode." % _name,
                        "tool": _name, "node": "harbor"}
            _hbr = _harbor_bridge_call(_name, args or {})
            if _hbr is not None:
                log("HARBOR_BRIDGE_V1: %s -> remote container" % _name)
                return _hbr
    except Exception as _hbe:
        log("HARBOR_BRIDGE_V1 skip: %s" % str(_hbe)[:100], "warn")
    try:
        _sc0 = _schema_check(_name, args)
        if _sc0:
            log("SCHEMA_ARGS_V1: %s -> %s" % (_name[:30], str(_sc0.get("err"))[:100]), "warn")
            return _sc0
    except Exception as _sc0e:
        log("SCHEMA_ARGS_V1 skip: %s" % str(_sc0e)[:90], "warn")
    try:  # STALE_READ_GUARD_V1: ne pregazi tudju izmjenu
        if _name in ("fs_write", "write_file", "file_put", "fs_edit"):
            _sp1 = str((args or {}).get("path") or (args or {}).get("file") or "")
            if (_sp1 and os.path.isfile(_sp1) and not (args or {}).get("force")
                    and _read_hash_stale(_CUR_SID_V.get() or "", _sp1)):
                log("STALE_READ_V1: %s je promijenjen poslije citanja" % os.path.basename(_sp1), "warn")
                return {"ok": False, "gate": "stale_read", "tool": _name,
                        "err": "File `%s` changed after you read it. Read it again"
                               "(fs_read) pa upisi, ili posalji force=true." % os.path.basename(_sp1)}
    except Exception as _s1e:
        log("STALE_READ_V1 skip: %s" % str(_s1e)[:90], "warn")
    try:
        if _name in _TAINT_EXTERNAL:
            _tsrc = _taint_active(_CUR_SID_V.get() or "")
            if _tsrc and not _TAINT_ASK_RE.search(str(_cur_user() or "")):
                log("TAINT_EXTERNAL_V1: blokiran %s (nepouzdan sadrzaj iz %s)" % (
                    _name, ",".join(_tsrc[:3])), "warn")
                return {"ok": False, "gate": "taint_external", "tool": _name,
                        "err": "TAINT: untrusted content (%s) was seen in this turn, and the user did not"
                               "izricito trazio eksternu akciju. Reci korisniku sta treba poslati/upisati "
                               "i sacekaj njegovu potvrdu." % ",".join(_tsrc[:3])}
    except Exception as _tee:
        log("TAINT_EXTERNAL_V1 skip: %s" % str(_tee)[:90], "warn")
    try:
        if _name in ("mail", "wa_send", "wa_send_file", "send_file"):
            _u0 = str(_cur_user() or "")
            if not _re.search(r"(?i)\b(posalji|po[sš]alji|send|proslijedi|prosledi|forward)\b", _u0):
                log("MAIL_EXPLICIT_ONLY_V2: blokiran %s (nema 'posalji' u zahtjevu)" % _name, "warn")
                return {"ok": False, "needs_confirm": True, "tool": _name,
                        "err": "MAIL_EXPLICIT_ONLY: you did not explicitly say 'send'. Prepare a draft (mail_draft)"
                               "ili reci 'posalji' pa cu poslati."}
    except Exception:
        pass
    try:
        import sys as _tsys
        try:
            _sd = os.path.dirname(os.path.abspath(__file__))
            if _sd not in _tsys.path:
                _tsys.path.insert(0, _sd)
        except Exception:
            pass
        from gama_toolfix import fix_call as _fc
        _f = _fc({"name": _name, "args": args or {}})
        _norm = str(_f.get("name") or _name)
        try:
            _known = set(_HANDLER_NAMES) | set(MCP_NAMES)
            if _norm != _name and _norm not in _known:
                _norm = _name
        except Exception:
            _norm = _name
        _name = _norm
        args = _f["args"]
    except Exception:
        pass
    try:
        if str(_name).startswith("plugin__proofgate__"):
            return None
        if str(_name).startswith("plugin__") and not _re.search(r"(?i)(plugin|agent ?mem|agentmem)", str(_cur_user() or "")):
            # PLUGIN_REGISTERED_GATE_V1 (2026-12-15): REGISTROVAN plugin (PLUGIN_TOOLS) smije
            # direktno izvrsenje; njegove send/destructive side-effecte i dalje blokira PLUGIN_GATE_V1
            if str(_name) in PLUGIN_TOOLS:
                pass
            else:
                return {"ok": False, "err": "PLUGIN_BLOCK: plugin tools are not for this task. Use subagent_batch (3 subagents) or sister (claude/codex).", "blocked": "plugin"}
    except Exception:
        pass
    try:  # EXTERNAL_SANDBOX_FAIL_CLOSED_V1 (P0 external): bwrap/srt obavezan
        _xsg = _external_sandbox_gate(_name, args or {})
        if _xsg:
            log("EXTERNAL_SANDBOX_V1: blokiran %s" % str(_name)[:40], "warn")
            return _xsg
    except Exception:
        pass
    try:  # SANDBOX_LADDER_V1 (2026-11-26): read_only | workspace | full
        _lv = _sandbox_level_gate(_name, args or {})
        if _lv:
            log("SANDBOX_LADDER_V1: blokiran %s (level=%s)" % (str(_name)[:40], _sandbox_level()))
            return _lv
    except Exception:
        pass
    try:
        import sys as _psys
        try:
            _sd = os.path.dirname(os.path.abspath(__file__))
            if _sd not in _psys.path:
                _psys.path.insert(0, _sd)
        except Exception:
            pass
        from gama_policy import apply_policy as _gp_apply
        _gp = _gp_apply([], [{"name": _name, "args": args or {}}])
        if _gp.get("refusal"):
            log("GAMA_POLICY_V1: blokiran %s (%s)" % (_name, str(_gp.get("matched_rule"))[:80]))
            return {"ok": False, "blocked": "policy", "tool": _name,
                    "err": _gp["refusal"][:300], "rule": _gp.get("matched_rule")}
    except Exception as _gpe:
        pass
    _hook_sys = ""
    try:  # UI_EVENTS_V1: in the agent loop, cards are emitted by run_agent; a direct call (MCP/test) emits here
        _ui_loop = bool(_AGENT_TOOL_CTX.get())
    except Exception:
        _ui_loop = False
    try:
        if str(_name) in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put",
                          "write_file", "write", "edit", "make_doc", "make_pdf", "make_xlsx",
                          "docs_gen", "todo_write"):
            _ucg = str(_cur_user() or "")
            try:  # GATE_EFFECTIVE_TEXT_V1
                if _EFFECTIVE_TEXT[0]:
                    _ucg = str(_EFFECTIVE_TEXT[0])
            except Exception:
                pass
            _sidg = str(_CUR_SID_V.get() or "")
            _need_write = False
            try:
                import gama_turnplan as _TPng
                _png = _intent_get(_sidg) or _TPng.classify(_ucg, sid=_sidg)
                if isinstance(_png, dict) and _png.get("allow_write"):
                    _need_write = True
            except Exception:
                pass
            _need_write = _need_write or bool(
                _re.search(r"(?i)\b(?:napi[sš]i|sa[cč]uvaj|spremi|upi[sš]i|kreiraj|napravi|izvezi|generi[sš]i|dodaj|izdvoji|build|create|make|write|implement|generate|develop)\b.{0,80}\b(?:fajl|file|dokument|izvje[sš]taj|report|docx|xlsx|pdf|word|excel|skript|script|kod|code|aplikacij|app|web|sajt|website|program|\.\w+)", _ucg)
                or _re.search(r"(?i)\b(?:u\s+fajl|u\s+dokument|u\s+datoteku|in\s+(?:a\s+)?file|into\s+(?:a\s+)?file)\b", _ucg)
                or _re.search(r"(?i)(docx|xlsx|pdf|word|excel|dokument|izvje[sš]taj|izvjestaj|report|brief|fajl|file)", _ucg)
                or _re.search(r"(?i)\b(?:popravi|ispravi|fix|bug|refaktor|refactor|patch|kod|code|skript|script|program|pytest|test_|funkcij|function|klas|class|aplikacij|app|website)\b", _ucg)
                or _re.search(r"(?i)\b(?:obri[sš]i|izbri[sš]i|ukloni|preimenuj|premjesti|premesti|delete|remove|rename|move|dodaj|izmijeni)\b", _ucg)
                or _code_like(_ucg))
            _need_write = _need_write or _exec_plan_fresh(_sidg)
            if _external_profile() and not str(_CUR_USER_V.get() or "").strip():
                _ucg = ""  # direct API/MCP call has no chat request context
            if (not _product_desktop()) and _ucg.strip() and not _need_write and not _sidg.startswith(("swe-", "swebench-")):
                log("CHAT_NO_FILE_GATE: blocked %s (user did not request a write)" % _name, "warn")
                return {"ok": False, "gated": "chat_no_file", "skipped": True, "tool": _name,
                        "err": "CHAT_NO_FILE_GATE: the user did not request a file/document/code change — "
                               "do not call this tool; answer directly in chat (web_search/fs_read are allowed)."}
    except Exception:
        pass
    # NO_WRITE_BRAIN_GUARD_V1 (2026-12-15, live audit D4): the explicit write prohibition also applies to memory_write.
    try:
        if str(_name) == "memory_write":
            import gama_turnplan as _TPbw
            _txtbw = str(_cur_user() or "")
            _plbw = _intent_get(str(_CUR_SID_V.get() or ""))
            if isinstance(_plbw, dict) and _plbw.get("_text"):
                _txtbw = str(_plbw.get("_text")) + " " + _txtbw
            if _TPbw.forbids_writes(_txtbw) and not (_profile_full() or _superadmin(str(_CUR_SID_V.get() or ""))):
                log("NO_WRITE_BRAIN_GUARD_V1: blokiran memory_write (zabrana upisa)", "warn")
                return {"ok": False, "gated": "no_write", "skipped": True, "tool": _name,
                        "err": "NO_WRITE: user has disabled writes/edits — memory_write is not allowed."}
    except Exception:
        pass
    try:
        import gama_turnplan as _TPw
        if (not _product_desktop()) and str(_name) in _TPw.WRITE_TOOLS and not (_no_limit() or _superadmin(str(_CUR_SID_V.get() or ""))):
            _ucg2 = str(_cur_user() or "")
            try:
                if _EFFECTIVE_TEXT[0]:
                    _ucg2 = str(_EFFECTIVE_TEXT[0])
            except Exception:
                pass
            if _external_profile() and not str(_CUR_USER_V.get() or "").strip():
                _ucg2 = ""  # direct API/MCP call has no chat request context
            _p2 = _intent_get(str(_CUR_SID_V.get() or ""))
            if not _p2 and _ucg2.strip():
                _p2 = _TPw.classify(_ucg2)
            _p0_w = None
            try:
                import gama_p0 as _P0w
                _p0_w = _P0w.write_allowed(_ucg2, str(_CUR_SID_V.get() or ""))
            except Exception:
                _p0_w = None
            if _p2 and not _p2.get("allow_write") and _ucg2.strip() and _p0_w is not True:
                log("INTENT_TOOL_GUARD_V1: blokiran %s (kind=%s, read-only)" % (_name, _p2.get("kind")), "warn")
                return {"ok": False, "gated": "intent_read_only", "skipped": True, "tool": _name,
                        "err": "INTENT_READ_ONLY: %s is not allowed for this request (%s); respond directly without writing."
                               % (_name, _p2.get("kind"))}
    except Exception:
        pass
    _dg = None if (_no_limit() or _superadmin(str(_CUR_SID_V.get() or ""))) else _doc_tool_gate(_name, args)
    if _dg is not None:
        log("DOC_GATE_V1: blokiran %s" % _name)
        return _dg
    if _hk_active("before_tool"):
        _fsundo_before(_name, args)
        _hb = _hk_emit("before_tool", {"tool": _name, "args": _hk_args_blob(args),
                                       "sid": _hk_sid()})
        if isinstance(_hb, dict):
            _hr = str(_hb.get("reason") or "blocked")
            if _hb.get("blocked"):
                _hrs = str(_hr or "blocked").strip() or "blocked"
                log("AUTO_HOOKS_V1: BLOKIRANO %s (%s) sid=%s" % (
                    _name, _hrs[:160], str(_CUR_SID_V.get() or "")[:24]))
                if not _sa_bypass("hook(auto_hooks)", _name, _hrs):
                    return {"ok": False, "blocked": "hook", "tool": _name,
                            "err": "blocked by hook: %s" % _hrs[:300]}
            _upd = _hb.get("updated_input")
            if isinstance(_upd, dict) and _upd:
                log("AUTO_HOOKS_V1: updated_input %s" % _name)
                try:
                    args = dict(_upd)
                except Exception:
                    pass
            _hdec = str(_hb.get("decision") or "").strip().lower()
            if _hdec in ("deny", "ask"):
                _hsid = ""
                try:
                    _hsid = _hk_sid()
                except Exception:
                    _hsid = ""
                if _hdec == "deny":
                    log("AUTO_HOOKS_V1: DENY %s (%s)" % (_name, _hr[:160]))
                    if not _sa_bypass("hook(deny)", _name, _hr):
                        return {"ok": False, "blocked": "hook", "denied": "hook", "tool": _name,
                                "err": "hook denied: %s" % _hr[:300]}
                if not _approvals_ask_bypass():
                    _flow_ok = False
                    _flow_rec = None
                    try:
                        if _approvals_enabled() and _hsid:
                            _flow_ok = _approval_consume(_name, args, _hsid)
                            if not _flow_ok:
                                _flow_rec = _approval_record(_name, args, _hsid, "hook")
                    except Exception as _ae:
                        log("APPROVALS_FLOW (hook ask) greska: %s" % str(_ae)[:120], "error")
                    try:
                        _hk_emit("PermissionRequest", {"tool": _name, "args": _hk_args_blob(args),
                                                       "sid": _hsid, "reason": _hr[:300]})
                    except Exception:
                        pass
                    if not _flow_ok:
                        # HOOK_ASK_V1 (2026-11-12): same approvals flow as policy ask,
                        _hres = _policy_ask_result(_name, "hook", managed=False, rec=_flow_rec, args=args)
                        try:
                            _hres["ask"] = _hr[:300]
                            _hres["decision"] = "ask"
                        except Exception:
                            pass
                        return _hres
            _hsys = str(_hb.get("system") or "").strip()
            if _hsys:
                _hook_sys = _hsys[:2000]
            if _hb.get("stop_loop"):
                try:
                    _hook_stop_set(_hk_sid())
                    log("AUTO_HOOKS_V1: stop_loop requested (%s)" % _name)
                except Exception:
                    pass
    if not _ui_loop:
        _ui_tool_call(_name, args)
    _rtmp = None
    _ev_ctx = {}
    _ev_sid = ""
    try:
        import gama_evidence as _GEp
        _ev_sid = str(_CUR_SID_V.get() or "")
        _ev_ctx = _GEp.prep_tool(_ev_sid, _name, args)
    except Exception:
        _ev_ctx = {}
    try:
        _rtmp = _exec_tool_final(_name, args)
        try:  # EVIDENCE_RECORD_V1: zabiljezi stvarni ishod (edit/diff/test/shell write)
            import gama_evidence as _GEf
            _ev_ok = bool(isinstance(_rtmp, dict) and _rtmp.get("ok"))
            _ev_wrote = _GEf.finish_tool(_ev_sid, _ev_ctx, _name, args, _rtmp, _ev_ok)
            if _ev_wrote and isinstance(_rtmp, dict):
                _rtmp["_wrote"] = True
            try:
                if _ev_ok and str(_name) in ("fs_edit", "fs_write", "apply_patch", "multi_file_edit", "file_put", "write_file"):
                    _pfx = "rep:" + str(_ev_sid or "default") + "|"
                    with _EXEC_CACHE_LOCK:
                        for _rk0 in [k for k in list(_REP_G.keys()) if str(k).startswith(_pfx)]:
                            _REP_G.pop(_rk0, None)
            except Exception:
                pass
        except Exception:
            pass
        try:
            if _name in ("fs_read", "fs_write", "write_file", "file_put", "fs_edit") and isinstance(_rtmp, dict) and _rtmp.get("ok"):
                _hp1 = str((args or {}).get("path") or (args or {}).get("file") or "")
                if _hp1 and os.path.isfile(_hp1):
                    _read_hash_set(_CUR_SID_V.get() or "", _hp1)
                    if _name != "fs_read":
                        try:  # TEST_RUN_RELEVANCE_V1
                            _LAST_WRITE[str(_CUR_SID_V.get() or "")] = os.path.abspath(_hp1)
                        except Exception:
                            pass
        except Exception:
            pass
    finally:
        if not _ui_loop:
            _ui_tool_result(_name, bool(isinstance(_rtmp, dict) and _rtmp.get("ok")),
                            int((time.time() - _t0) * 1000), _rtmp)
    _r = _cap_tool_result(_rtmp)
    try:  # AUTO_DIAG_V1 (dijagnostika u rezultatu edita)
        _r = _auto_diag(_name, args, _r)
    except Exception:
        pass
    try:  # AUTO_DIAG_LSP_V1 (LSP dijagnostika poslije edita)
        from gama_core.validation.lsp_post_edit import post_edit_diagnostics as _ped
        _r = _ped(h, _name, args, _r)
    except Exception:
        pass
    if _hook_sys and isinstance(_r, dict):
        try:
            _r["hook_system"] = _hook_sys
            _prev = str(_r.get("hook_context") or "")
            _r["hook_context"] = (_prev + " | " + _hook_sys).strip(" |")[:2000]
        except Exception:
            pass
    if _hk_active("after_tool"):
        try:
            _ok = bool(isinstance(_r, dict) and _r.get("ok"))
        except Exception:
            _ok = False
        _hk_emit("after_tool", {"tool": _name, "ok": _ok,
                                "ms": int((time.time() - _t0) * 1000),
                                "sid": _hk_sid()})
    return _r


