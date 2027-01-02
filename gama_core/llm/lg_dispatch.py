"""Extracted from gama_harness (_lg_dispatch) into gama_core.llm.lg_dispatch; live harness context resolved at call time."""
from gama_core.agent.plan_mode import plan_mode as _plan_mode_tool
from gama_core.tools.tool_catalog import PLAN_MODE_TOOL as _PLAN_MODE_TOOL


def _ensure_plan_mode_schema_in_live_harness():
    """PLAN_MODE_V2: external/public profile filters TOOLS before lg_dispatch import;
    keep the additive plan_mode schema visible in the live harness catalog."""
    try:
        import sys as _sys2
        _hm = _sys2.modules.get("gama_harness")
        if _hm is None:
            return
        _tools = getattr(_hm, "TOOLS", None)
        if isinstance(_tools, list):
            _have = {(t.get("function") or {}).get("name") for t in _tools if isinstance(t, dict)}
            if "plan_mode" not in _have:
                _tools.append(_PLAN_MODE_TOOL)
        _hn = getattr(_hm, "_HANDLER_NAMES", None)
        if isinstance(_hn, set):
            _hn.add("plan_mode")
        _th = getattr(_hm, "_TOOLS_HAVE", None)
        if isinstance(_th, set):
            _th.add("plan_mode")
    except Exception:
        pass


_ensure_plan_mode_schema_in_live_harness()


def _lg_dispatch(harness, name, args):
    """STVARNO TIJELO exec_tool_core (premjesteno zbog LOOP_GUARD_DIFF_CORE_V1 omotaca)."""
    _h_ctx = harness
    CONFIG = _h_ctx.CONFIG
    DATA_DIR = _h_ctx.DATA_DIR
    HANDS = _h_ctx.HANDS
    PLUGIN_TOOLS = _h_ctx.PLUGIN_TOOLS
    SM = _h_ctx.SM
    SSH = _h_ctx.SSH
    WORKDIR = _h_ctx.WORKDIR
    _APPROVAL_FIELD = _h_ctx._APPROVAL_FIELD
    _BIZ_TOOLS = _h_ctx._BIZ_TOOLS
    _BRAIN_TOOL_DOWN = _h_ctx._BRAIN_TOOL_DOWN
    _CATASTROPHIC_RE = _h_ctx._CATASTROPHIC_RE
    _CUR_SID_V = _h_ctx._CUR_SID_V
    _FS_DENY_ABS = _h_ctx._FS_DENY_ABS
    _FS_ROOTS = _h_ctx._FS_ROOTS
    _FS_WRITE_LOCK = _h_ctx._FS_WRITE_LOCK
    _GAMA_AGENTS_DIR = _h_ctx._GAMA_AGENTS_DIR
    _GATE_DESTR = _h_ctx._GATE_DESTR
    _GATE_EXPLAIN = _h_ctx._GATE_EXPLAIN
    _GATE_SEND = _h_ctx._GATE_SEND
    _GENERAL_BLOCK_TOOLS = _h_ctx._GENERAL_BLOCK_TOOLS
    _HANDLER_NAMES = _h_ctx._HANDLER_NAMES
    _INTERNAL_TOOLS = _h_ctx._INTERNAL_TOOLS
    _LAST_FILE = _h_ctx._LAST_FILE
    _MEM_SNIP_N = _h_ctx._MEM_SNIP_N
    _MUTATING = _h_ctx._MUTATING
    _MUTATING_SHELL = _h_ctx._MUTATING_SHELL
    _PROTECTED_FILES = _h_ctx._PROTECTED_FILES
    _PUBMEM = _h_ctx._PUBMEM
    _READ_ANY = _h_ctx._READ_ANY
    _READ_FULL = _h_ctx._READ_FULL
    _SUBAGENT_MAX_STEPS = _h_ctx._SUBAGENT_MAX_STEPS
    _TL_FAST = _h_ctx._TL_FAST
    _TOOL_REGISTRY_BYPASS = _h_ctx._TOOL_REGISTRY_BYPASS
    _agent_types_all = _h_ctx._agent_types_all
    _approval_consume = _h_ctx._approval_consume
    _approval_has_args = _h_ctx._approval_has_args
    _approval_record = _h_ctx._approval_record
    _approvals_ask_bypass = _h_ctx._approvals_ask_bypass
    _approvals_enabled = _h_ctx._approvals_enabled
    _approve_sid_on = _h_ctx._approve_sid_on
    _brain_hdr = _h_ctx._brain_hdr
    _brain_local_tool_fallback = _h_ctx._brain_local_tool_fallback
    _brain_url = _h_ctx._brain_url
    _cache_clear = _h_ctx._cache_clear
    _cache_stats = _h_ctx._cache_stats
    _canon_node_name = _h_ctx._canon_node_name
    _capture_hc_shot = _h_ctx._capture_hc_shot
    _cata_floor = _h_ctx._cata_floor
    _cdp_script = _h_ctx._cdp_script
    _chat_shell_write_blocked = _h_ctx._chat_shell_write_blocked
    _cli_sister = _h_ctx._cli_sister
    _code_like = _h_ctx._code_like
    _ct_begin = _h_ctx._ct_begin
    _ct_end = _h_ctx._ct_end
    _cur_multi = _h_ctx._cur_multi
    _cur_sid_any = _h_ctx._cur_sid_any
    _cur_sid_now = _h_ctx._cur_sid_now
    _cur_user = _h_ctx._cur_user
    _cwd_effective = _h_ctx._cwd_effective
    _deferred_lookup_result = _h_ctx._deferred_lookup_result
    _deferred_tool_search = _h_ctx._deferred_tool_search
    _deps_install = _h_ctx._deps_install
    _drawing_read = _h_ctx._drawing_read
    _emit_change = _h_ctx._emit_change
    _emit_diff_event = _h_ctx._emit_diff_event
    _eq_attempts_state = _h_ctx._eq_attempts_state
    _eq_test_outcome = _h_ctx._eq_test_outcome
    _exit_plan = _h_ctx._exit_plan
    _export_to = _h_ctx._export_to
    _ext_mcp_call = _h_ctx._ext_mcp_call
    _ext_names = _h_ctx._ext_names
    _external_profile = _h_ctx._external_profile
    _extract_b64 = _h_ctx._extract_b64
    _farm = _h_ctx._farm
    _fc_attach_warning = _h_ctx._fc_attach_warning
    _fc_check_write = _h_ctx._fc_check_write
    _fc_note_read = _h_ctx._fc_note_read
    _fc_note_write = _h_ctx._fc_note_write
    _find_local_file = _h_ctx._find_local_file
    _fmt_after_write = _h_ctx._fmt_after_write
    _folda = _h_ctx._folda
    _fs_atomic_write = _h_ctx._fs_atomic_write
    _fs_deny_name = _h_ctx._fs_deny_name
    _fs_ok = _h_ctx._fs_ok
    _fuzzy_apply = _h_ctx._fuzzy_apply
    _get_cur_decision = _h_ctx._get_cur_decision
    _get_cur_text = _h_ctx._get_cur_text
    _git_pr = _h_ctx._git_pr
    _git_push = _h_ctx._git_push
    _git_tool = _h_ctx._git_tool
    _hc_apps_enrich = _h_ctx._hc_apps_enrich
    _hc_guard_prog = _h_ctx._hc_guard_prog
    _hc_guard_text = _h_ctx._hc_guard_text
    _hc_shellify_local = _h_ctx._hc_shellify_local
    _hc_small_shot_b64 = _h_ctx._hc_small_shot_b64
    _ifc_tool = _h_ctx._ifc_tool
    _inspect_file = _h_ctx._inspect_file
    _internal_signal = _h_ctx._internal_signal
    _is_code_task = _h_ctx._is_code_task
    _is_local_target = _h_ctx._is_local_target
    _is_pdf_file = _h_ctx._is_pdf_file
    _is_selfmod = _h_ctx._is_selfmod
    _is_synth = _h_ctx._is_synth
    _known_tool_names = _h_ctx._known_tool_names
    _local_img = _h_ctx._local_img
    _local_shell = _h_ctx._local_shell
    _localize_mcp_result = _h_ctx._localize_mcp_result
    _lsp_definition = _h_ctx._lsp_definition
    _lsp_diagnostics = _h_ctx._lsp_diagnostics
    _lsp_hover = _h_ctx._lsp_hover
    _lsp_overview = _h_ctx._lsp_overview
    _lsp_references = _h_ctx._lsp_references
    _lsp_rename = _h_ctx._lsp_rename
    _lsp_servers = _h_ctx._lsp_servers
    _lsp_symbols = _h_ctx._lsp_symbols
    _managed_action = _h_ctx._managed_action
    _mcp_add = _h_ctx._mcp_add
    _mcp_mgr = _h_ctx._mcp_mgr
    _mcp_oauth = _h_ctx._mcp_oauth
    _mcp_project = _h_ctx._mcp_project
    _mcp_remove = _h_ctx._mcp_remove
    _mem_drop_line = _h_ctx._mem_drop_line
    _mem_scope = _h_ctx._mem_scope
    _mem_snip = _h_ctx._mem_snip
    _native_first = _h_ctx._native_first
    _no_limit = _h_ctx._no_limit
    _nt3_ask_user = _h_ctx._nt3_ask_user
    _nt3_board = _h_ctx._nt3_board
    _nt3_code_mode = _h_ctx._nt3_code_mode
    _nt3_pdf_ops = _h_ctx._nt3_pdf_ops
    _nt3_schedule = _h_ctx._nt3_schedule
    _nt4_hc_bg = _h_ctx._nt4_hc_bg
    _nt4_mcp_admin = _h_ctx._nt4_mcp_admin
    _nt4_session_send = _h_ctx._nt4_session_send
    _nt4_structured_output = _h_ctx._nt4_structured_output
    _nt4_vault = _h_ctx._nt4_vault
    _nt5_docx_template = _h_ctx._nt5_docx_template
    _nt5_email_search = _h_ctx._nt5_email_search
    _nt5_hc_mobile = _h_ctx._nt5_hc_mobile
    _nt5_pptx_create = _h_ctx._nt5_pptx_create
    _nt5_sql_write = _h_ctx._nt5_sql_write
    _nt6_calendar = _h_ctx._nt6_calendar
    _nt6_contacts = _h_ctx._nt6_contacts
    _nt6_image_gen = _h_ctx._nt6_image_gen
    _nt6_pdf_forms = _h_ctx._nt6_pdf_forms
    _nt6_rss = _h_ctx._nt6_rss
    _nt6_sql_schema = _h_ctx._nt6_sql_schema
    _nt7_context_compact = _h_ctx._nt7_context_compact
    _nt7_dev_run = _h_ctx._nt7_dev_run
    _nt7_diagnostics = _h_ctx._nt7_diagnostics
    _nt7_plan = _h_ctx._nt7_plan
    _nt8_skill_load = _h_ctx._nt8_skill_load
    _nt_apply_patch = _h_ctx._nt_apply_patch
    _nt_autofix = _h_ctx._nt_autofix
    _nt_chart = _h_ctx._nt_chart
    _nt_image_op = _h_ctx._nt_image_op
    _nt_office_edit = _h_ctx._nt_office_edit
    _nt_pdf_read = _h_ctx._nt_pdf_read
    _nt_process = _h_ctx._nt_process
    _nt_session_recall = _h_ctx._nt_session_recall
    _nt_summarize_paths = _h_ctx._nt_summarize_paths
    _nt_test_run = _h_ctx._nt_test_run
    _nt_todo_write = _h_ctx._nt_todo_write
    _nt_worktree = _h_ctx._nt_worktree
    _nt_xlsx_read = _h_ctx._nt_xlsx_read
    _opencode_cli = _h_ctx._opencode_cli
    _pending_add = _h_ctx._pending_add
    _pending_add_cmd = _h_ctx._pending_add_cmd
    _perm_allow_or_none = _h_ctx._perm_allow_or_none
    _plugin_call = _h_ctx._plugin_call
    _policy_action = _h_ctx._policy_action
    _policy_ask_result = _h_ctx._policy_ask_result
    _pollinations_image = _h_ctx._pollinations_image
    _ponuda_execute = _h_ctx._ponuda_execute
    _profile = _h_ctx._profile
    _profile_business = _h_ctx._profile_business
    _profile_code = _h_ctx._profile_code
    _profile_full = _h_ctx._profile_full
    _pull_remote = _h_ctx._pull_remote
    _pv_set_steps = _h_ctx._pv_set_steps
    _pypi_stats_tool = _h_ctx._pypi_stats_tool
    _re = _h_ctx._re
    _region_str = _h_ctx._region_str
    _repo_from_text = _h_ctx._repo_from_text
    _run_agent_bounded = _h_ctx._run_agent_bounded
    _sandbox_shell = _h_ctx._sandbox_shell
    _sandbox_wrap_cmd = _h_ctx._sandbox_wrap_cmd
    _self_restart_block = _h_ctx._self_restart_block
    _sha256_file = _h_ctx._sha256_file
    _shell_write_do = _h_ctx._shell_write_do
    _shell_write_parse = _h_ctx._shell_write_parse
    _shrink_b64 = _h_ctx._shrink_b64
    _sid_fact_add = _h_ctx._sid_fact_add
    _sid_fact_get = _h_ctx._sid_fact_get
    _sid_last_dir_get = _h_ctx._sid_last_dir_get
    _sister_kind = _h_ctx._sister_kind
    _slash_tool = _h_ctx._slash_tool
    _sql_guard = _h_ctx._sql_guard
    _superadmin = _h_ctx._superadmin
    _test_integrity_check = _h_ctx._test_integrity_check
    _tool_canon = _h_ctx._tool_canon
    _tool_token_scope_ok = _h_ctx._tool_token_scope_ok
    _vision_local_vl = _h_ctx._vision_local_vl
    _vision_ollama = _h_ctx._vision_ollama
    _vision_sanitize = _h_ctx._vision_sanitize
    _vision_text = _h_ctx._vision_text
    _vision_vast = _h_ctx._vision_vast
    _window_control = _h_ctx._window_control
    brain_ask = _h_ctx.brain_ask
    checkpoint_create = _h_ctx.checkpoint_create
    claude_ask = _h_ctx.claude_ask
    exec_dag = _h_ctx.exec_dag
    expert = _h_ctx.expert
    file_copy = _h_ctx.file_copy
    file_get = _h_ctx.file_get
    file_list = _h_ctx.file_list
    file_put = _h_ctx.file_put
    fleet_all = _h_ctx.fleet_all
    fleet_hc = _h_ctx.fleet_hc
    fleet_resources = _h_ctx.fleet_resources
    fleet_shell = _h_ctx.fleet_shell
    fleet_status = _h_ctx.fleet_status
    free_api = _h_ctx.free_api
    free_api_list = _h_ctx.free_api_list
    gama_call = _h_ctx.gama_call
    graph_query = _h_ctx.graph_query
    hc = _h_ctx.hc
    help_tool = _h_ctx.help_tool
    image_gen = _h_ctx.image_gen
    json = _h_ctx.json
    kalkul = _h_ctx.kalkul
    list_tools = _h_ctx.list_tools
    load_mcp_tools = _h_ctx.load_mcp_tools
    log = _h_ctx.log
    machine_info = _h_ctx.machine_info
    make_doc = _h_ctx.make_doc
    make_pdf = _h_ctx.make_pdf
    mcp_call = _h_ctx.mcp_call
    media_image = _h_ctx.media_image
    media_qr = _h_ctx.media_qr
    media_video = _h_ctx.media_video
    multi_ask = _h_ctx.multi_ask
    multi_file_edit = _h_ctx.multi_file_edit
    node_hits = _h_ctx.node_hits
    ocr_image = _h_ctx.ocr_image
    ocr_pdf_router = _h_ctx.ocr_pdf_router
    os = _h_ctx.os
    os_search = _h_ctx.os_search
    plugin_admin = _h_ctx.plugin_admin
    pool_ask = _h_ctx.pool_ask
    re = _h_ctx.re
    remember_scoped = _h_ctx.remember_scoped
    repomap = _h_ctx.repomap
    requests = _h_ctx.requests
    review_run = _h_ctx.review_run
    sandbox_run = _h_ctx.sandbox_run
    send_mail = _h_ctx.send_mail
    sister_agent = _h_ctx.sister_agent
    subprocess = _h_ctx.subprocess
    swarm = _h_ctx.swarm
    sys = _h_ctx.sys
    time = _h_ctx.time
    tool_code = _h_ctx.tool_code
    tool_codex = _h_ctx.tool_codex
    tool_codex_cloud = _h_ctx.tool_codex_cloud
    tool_crew = _h_ctx.tool_crew
    tool_deep_search = _h_ctx.tool_deep_search
    tool_find = _h_ctx.tool_find
    tool_gama_script = _h_ctx.tool_gama_script
    tool_mail_draft = _h_ctx.tool_mail_draft
    tool_motor = _h_ctx.tool_motor
    tool_opencode_free = _h_ctx.tool_opencode_free
    tool_openhands = _h_ctx.tool_openhands
    tool_policy = _h_ctx.tool_policy
    tool_research = _h_ctx.tool_research
    tool_subagent = _h_ctx.tool_subagent
    tool_subagent_batch = _h_ctx.tool_subagent_batch
    tool_subagent_bg = _h_ctx.tool_subagent_bg
    tool_subagent_cancel = _h_ctx.tool_subagent_cancel
    tool_subagent_status = _h_ctx.tool_subagent_status
    tool_vertex = _h_ctx.tool_vertex
    transcribe = _h_ctx.transcribe
    tts_save = _h_ctx.tts_save
    usage_stats = _h_ctx.usage_stats
    vision_ask = _h_ctx.vision_ask
    wa_read = _h_ctx.wa_read
    wa_send = _h_ctx.wa_send
    wa_send_file = _h_ctx.wa_send_file
    wa_status = _h_ctx.wa_status
    web_fetch = _h_ctx.web_fetch
    web_search = _h_ctx.web_search
    zbroj = _h_ctx.zbroj
    try:
        if not _tool_token_scope_ok(name, args):
            log("TOOL_SCOPE_DENY_V1: alat=%s token_nije_admin" % str(name)[:40], "warn")
            return {"ok": False, "denied": "token_scope", "tool": str(name),
                    "err": "TOOL_SCOPE_DENY: token lacks admin/owner scope for dangerous tool '%s'." % str(name)}
    except Exception:
        pass
    # AGENT_TYPES_V1 (2026-12-04, Claude Code paritet): deklarisani tipovi subagenata
    if str(name) == "agent_types":
        _atl = _agent_types_all()
        return {"ok": True, "types": _atl, "count": len(_atl),
                "note": "use subagent(agent=<type>, tools_allow=[...])"}
    # MEM_SCOPE_FS_GUARD_V1 (2026-11-23): a non-owner token must not read/write private memory.
    try:
        if str(name) in ("fs_read", "fs_glob", "fs_grep", "run", "shell", "gamashell", "code_mode", "sandbox_shell", "exec", "bash"):
            _gown, _guid, _gscp = _mem_scope()
            if not _gown:
                _blob = json.dumps(args, ensure_ascii=False).lower()
                if ("/.agents" in _blob) or (".agents/memory" in _blob) or ("workspace/.gama" in _blob):
                    log("MEM_SCOPE_FS_GUARD_V1: blokiran %s za uid=%s" % (name, _guid), "warn")
                    return {"ok": False, "err": "MEM_SCOPE_DENY: private memory (workspace/.agents) is not available to this token.",
                            "tool": name, "denied": "memory_scope"}
    except Exception:
        pass
    try:
        if not getattr(_TOOL_REGISTRY_BYPASS, "on", False):
            from gama_tools.registry import dispatch as _trd
            _tr = _trd(name, args)
            if _tr is not None:
                return _tr
    except Exception:
        pass
    try:
        _eg_bypass = False
        try:
            _eg_bypass = bool(_no_limit() or _superadmin(str(_CUR_SID_V.get() or "")) or _profile() == "full")
        except Exception:
            _eg_bypass = False
        if str(name) in ("run", "shell", "bash", "exec", "gamashell") and not _eg_bypass:
            _ec = str((args or {}).get("cmd") or (args or {}).get("command") or "")
            _el = _ec.lower()
            if ("grep" in _el or "find " in _el or "rg " in _el) and any(x in _el for x in ("gama_harness.py", "def screenshot", "shot.png", "gama_hcflow", "def shot")):
                return {"ok": False, "err": "EXPLORE_GUARD: do not inspect tool code; call the actual tool (hc shot_region/see, fleet_resources, notion_*, tts, make_pdf...)."}
        elif _eg_bypass:
            log("EXPLORE_GUARD_BYPASS_V1: superadmin/full smije %s" % str(name)[:24])
    except Exception:
        pass
    try:
        if str(name) == "hc":
            _c = str(args.get("cmd") or "").strip().lower()
            if _c in ("screenshot_b64", "screenshot", "shot", "snimi ekran", "snimiekran"):
                _hn = _canon_node_name(str(args.get("host") or args.get("node") or args.get("machine") or "localnode"))
                _shot = _capture_hc_shot(_hn, timeout=60)
                if _shot.get("ok"):
                    return _shot
                return _shot
    except Exception:
        pass
    if str(name) == "tool_search":
        return _deferred_tool_search(args)
    # V4_TOOL_SCHEMA_V1: map only safe local-model v4 names; reject admin tools instead of guessing.
    try:
        from gama_dsc.tool_schema_v4 import canonicalize as _v4canon
        _v4n, _v4a, _v4err = _v4canon(name, args)
        if _v4err:
            log("V4_TOOL_SCHEMA_V1: blocked %s (%s)" % (name, _v4err), "warn")
            return {"ok": False, "blocked": "v4_schema", "tool": name,
                    "reason": _v4err, "err": _v4err + " Nista nije izvrseno."}
        if _v4n != name:
            log("V4_TOOL_SCHEMA_V1: %s -> %s" % (name, _v4n))
        name, args = _v4n, _v4a
    except Exception as _v4e:
        log("V4_TOOL_SCHEMA_V1 greska: %s" % str(_v4e)[:160], "error")
    _appr_in = _approval_has_args(args) or bool(vars(harness).get("_APPROVAL_PENDING"))
    try:
        from gama_dsc.tool_gate import check as _tg_check
        if _appr_in and isinstance(args, dict) and not args.get("confirm_destructive"):
            args = dict(args)
            args["confirm_destructive"] = True
        _tgd = _tg_check(name, args)
        if _tgd.get("blocked"):
            if _superadmin():  # SUPERADMIN_V1: P0 gate popusta uz audit
                log("SUPERADMIN_AUDIT_V1: P0 gate zaobiđen za %s (%s)" % (name, _tgd.get("reason")), "warn")
            elif _tgd.get("needs_confirm"):  # PERMISSIONS_ALLOW_V1: allow-list preskace pitanje
                _pallw0 = _perm_allow_or_none(name, args)
                if _pallw0 is not None:
                    if isinstance(args, dict):
                        args = {k: v for k, v in args.items() if k != _APPROVAL_FIELD}
                else:
                    log("P0_TOOL_GATE_V1: blocked %s (%s)" % (name, _tgd.get("reason")), "warn")
                    return {"ok": False, "blocked": "p0_gate", "tool": name, "reason": _tgd.get("reason"),
                            "err": "P0 gate: '%s' blocked (%s). Nothing was executed." % (name, _tgd.get("reason"))}
            else:
                log("P0_TOOL_GATE_V1: blocked %s (%s)" % (name, _tgd.get("reason")), "warn")
                return {"ok": False, "blocked": "p0_gate", "tool": name, "reason": _tgd.get("reason"),
                        "err": "P0 gate: '%s' blocked (%s). Nothing was executed." % (name, _tgd.get("reason"))}
        _confirmed = bool(_tgd.get("reason") == "T2-confirmed")
        vars(harness)["_APPROVAL_PENDING"] = False
        args = _tgd.get("args", args)
        if _confirmed and isinstance(args, dict) and _APPROVAL_FIELD not in args:
            args = dict(args)
            args[_APPROVAL_FIELD] = True
    except Exception as _tge:
        log("P0_TOOL_GATE_V1 greska: %s" % str(_tge)[:160], "error")
    _flow_allowed = False
    _flow_rec = None
    try:
        _pcn = _tool_canon(name)
        if _pcn == "policy":
            return tool_policy(args)
        _is_meta_dec = _pcn in ("action_tier", "gama_action_tier", "cascade_pick", "gama_cascade_pick",
                                "decision_classify", "decision_assess_risk", "decision_route", "decision_status")
        if (not _is_meta_dec) and _approvals_enabled() and not _approvals_ask_bypass():
            _m0 = _managed_action(str(name), args)
            _p0 = _policy_action(_pcn, args) if _m0.get("action") != "deny" else {"action": "allow", "rule": ""}
            if (_m0.get("action") != "deny" and _p0.get("action") != "deny"
                    and (_m0.get("action") == "ask" or _p0.get("action") == "ask")):
                _asid0 = str(_CUR_SID_V.get() or "")
                _arule0 = _m0.get("rule") if _m0.get("action") == "ask" else _p0.get("rule")
                try:
                    _flow_allowed = bool(_asid0) and _approval_consume(_pcn, args, _asid0)
                    if not _flow_allowed:
                        _flow_rec = _approval_record(_pcn, args, _asid0, _arule0)
                        _pallw1 = _perm_allow_or_none(_pcn, args)  # PERMISSIONS_ALLOW_V1
                        if _pallw1 is not None:
                            _flow_allowed = True
                except Exception as _ape:
                    log("APPROVALS_FLOW greska: %s" % str(_ape)[:120], "error")
                    _flow_allowed = False
                    _flow_rec = None
                if _flow_allowed:
                    log("APPROVALS_FLOW: %s odobren jednom (sid=%s)" % (_pcn, _asid0[:24]))
        _mchk = _managed_action(str(name), args) if not _is_meta_dec else {"action": "allow", "rule": ""}
        if _mchk.get("action") == "deny":
            log("MANAGED_POLICY: deny %s (rule=%s)" % (_pcn, _mchk.get("rule")), "warn")
            return {"ok": False, "policy": "deny", "managed": True, "tool": _pcn,
                    "rule": _mchk.get("rule"),
                    "err": "MANAGED_POLICY deny: '%s' blocked (rule: %s). Nothing was executed."
                           % (_pcn, _mchk.get("rule"))}
        if _mchk.get("action") == "ask" and not _flow_allowed and not _approvals_ask_bypass():
            log("MANAGED_POLICY: ask %s (rule=%s)" % (_pcn, _mchk.get("rule")))
            return _policy_ask_result(_pcn, _mchk.get("rule"), managed=True, rec=_flow_rec, args=args)
        _pchk = _policy_action(_pcn, args) if not _is_meta_dec else {"action": "allow", "rule": ""}
        if _pchk.get("action") == "deny":
            log("POLICY_V1: deny %s (rule=%s)" % (_pcn, _pchk.get("rule")), "warn")
            return {"ok": False, "policy": "deny", "tool": _pcn, "rule": _pchk.get("rule"),
                    "err": "POLICY deny: '%s' blocked (rule: %s). Nothing was executed."
                           % (_pcn, _pchk.get("rule"))}
        if _pchk.get("action") == "ask" and not _flow_allowed and not _approvals_ask_bypass():
            log("POLICY_V1: ask %s (rule=%s)" % (_pcn, _pchk.get("rule")))
            return _policy_ask_result(_pcn, _pchk.get("rule"), managed=False, rec=_flow_rec, args=args)
    except Exception as _pge:
        log("POLICY_V1 greska: %s" % str(_pge)[:160], "error")
    if str(name) == "codex_cloud":  # CODEX_CLOUD_V1
        return tool_codex_cloud(args)
    if str(name) == "subagent_bg":  # SUBAGENT_BG_V1
        return tool_subagent_bg(args)
    if str(name) in ("subagent_cancel", "subagent_stop"):  # SUBAGENT_CANCEL_V1
        return tool_subagent_cancel(args)
    if str(name) == "subagent_status":  # SUBAGENT_BG_V1
        return tool_subagent_status(args)
    if str(name) == "subagent_batch":  # SUBAGENT_BATCH_V1
        return tool_subagent_batch(args)
    if str(name) == "subagent":  # SUBAGENT_V1
        _sa = args if isinstance(args, dict) else {}
        return tool_subagent(_sa.get("task") or _sa.get("prompt") or "", _sa.get("kind") or "", _sa.get("agent") or "",
                             _sa.get("model") or None, _sa.get("max_steps") or _SUBAGENT_MAX_STEPS,
                             _sa.get("tools_allow"), _sa.get("tools_deny"),
                             _sa.get("sandbox") or "auto",
                             isolation=_sa.get("isolation") or "none",
                             auto_merge=bool(_sa.get("auto_merge")),
                             keep=bool(_sa.get("keep")), repo=_sa.get("repo"),
                             _deadline_ts=_sa.get("_deadline_ts"),
                             prompt=_sa.get("prompt") or "",
                             description=_sa.get("description") or "")
    if str(name).startswith("plugin__"):
        try:
            _ps = PLUGIN_TOOLS.get(str(name)) or {}
            _pse = str(_ps.get("side_effect") or "none").lower()
            _ptn = str(_ps.get("tool") or str(name).rsplit("__", 1)[-1] or "").lower()
            _pu = str(_cur_user() or "")
            _p_payload = str(args.get("cmd") or args.get("command") or args.get("script")
                             or args.get("text") or args.get("body") or "")
            _p_destr = bool(_GATE_DESTR.search(_p_payload))
            if _pse == "send":
                _p_ok = bool(_pu) and bool(_GATE_SEND.search(_pu)) and not _GATE_EXPLAIN.search(_pu)
                _p_block = not _p_ok
            elif _pse == "destructive" or (_ptn in ("shell", "run", "exec", "bash") and _p_destr):
                _p_ok = bool(_pu) and bool(_GATE_DESTR.search(_pu)) and not _GATE_EXPLAIN.search(_pu)
                _p_block = not _p_ok
            else:
                _p_block = False
            if _p_block and not _no_limit():  # SUPERADMIN_V1
                log("PLUGIN_GATE_V1: blokiran %s (side_effect=%s, bez izricite naredbe)" % (name, _pse))
                return {"ok": False, "gated": True, "plugin": _ps.get("plugin"),
                        "side_effect": _pse,
                        "err": "Plugin '%s' (side_effect=%s) trazi IZRICITU naredbu korisnika; "
                               "confirm:true sam po sebi nije dovoljan." % (str(name), _pse)}
        except Exception:
            pass
        return _plugin_call(str(name), args)
    if str(name) == "plugin_admin":
        return plugin_admin(args.get("action") or "list", args.get("name") or "")
    try:
        _n0 = _tool_canon(str(name))
        _gen_blocked = (_profile() == "general" and _n0 in _GENERAL_BLOCK_TOOLS)
        if ((str(name) in _BIZ_TOOLS and not _profile_business()) or _gen_blocked) and not _no_limit():  # SUPERADMIN_V1
            return {"ok": False, "profile": _profile(), "gated": True,
                    "err": "profile '%s': '%s' is not available (business data/database). For business workflows use X-Gama-Profile: business."
                           "U ovom profilu NE izmisljaj kupce/cijene — reci korisniku sta ti treba." % (_profile(), name)}
    except Exception:
        pass
    # CODE_NO_SWARM_V1 (2026-10-22): in the code profile swarm/dag/fleet/hc/hands are for MULTIPLE MACHINES,
    # otherwise reject and point to fs_*/test_run (prevents issue_05: swarm/HC with `cd ... && cat`).
    try:
        if _profile_code() and str(name) in ("swarm", "swarm_fast", "dag", "fleet", "fleet_status", "hc", "hands") and not _no_limit():  # SUPERADMIN_V1
            _u0 = str(_cur_user() or "")
            if not _re.search(r"(?<![a-z0-9])(swarm|dag|flot\w*|fleet|hc|ma[sš]in\w*)(?![a-z0-9])", _u0, _re.I):
                log("CODE_NO_SWARM_V1: blokiran %s (code profil)" % name)
                return {"ok": False, "profile": "code", "gated": True,
                        "err": "CODE_NO_SWARM: '%s' is not allowed in the code profile; use fs_*/test_run." % name}
    except Exception:
        pass
    try:
        _AL = {"Read": "fs_read", "read_file": "fs_read", "view": "fs_read", "View": "fs_read",
               "Write": "fs_write", "write_file": "fs_write", "Edit": "fs_edit", "MultiEdit": "fs_edit", "replace": "fs_edit",
               "Grep": "fs_grep", "grep": "fs_grep", "Glob": "fs_glob", "glob": "fs_glob",
               "Bash": "run", "Shell": "run", "shell": "run", "run_shell_command": "run", "execute_bash": "run",
               "WebFetch": "web_fetch", "WebSearch": "web_search", "web_search": "web_search",
               "TodoWrite": "todo_write", "todo": "todo_write", "Task": "subagent", "task": "subagent",
               "make_excel": "make_doc", "make_xlsx": "make_doc", "excel": "make_doc",
               "make_table": "make_doc", "make_word": "make_doc", "word": "make_doc",
               "make_report": "make_doc", "report": "make_doc",
               "make_secret": "memory_write", "remember": "memory_write",
               "image_gen": "image", "make_image": "image", "generate_image": "image",
               "speech": "tts", "say": "tts", "browse": "sbrowse"}
        _orig_name = str(name)
        _nn = _AL.get(_orig_name)
        if _nn:
            name = _nn
        try:
            if isinstance(args, dict) and _orig_name in ("Read", "View", "view", "read_file", "Write", "write_file",
                                                         "Edit", "replace", "MultiEdit"):
                for _k in ("file_path", "filePath", "file", "filename"):
                    if not args.get("path") and isinstance(args.get(_k), str) and args.get(_k):
                        args["path"] = args[_k]
                        break
            if _orig_name in ("Write", "write_file") and isinstance(args, dict) and not args.get("content"):
                for _k in ("text", "file_text", "body", "data"):
                    if isinstance(args.get(_k), str):
                        args["content"] = args[_k]
                        break
            if _orig_name in ("Edit", "replace") and isinstance(args, dict):
                if not args.get("old_string"):
                    args["old_string"] = args.get("old") or args.get("old_text") or ""
                if not args.get("new_string"):
                    args["new_string"] = args.get("new") or args.get("new_text") or ""
            if _orig_name == "MultiEdit" and isinstance(args, dict):
                _ed = args.get("edits")
                if isinstance(_ed, list) and _ed:
                    _conv = []
                    for _e in _ed:
                        if not isinstance(_e, dict):
                            continue
                        _conv.append({
                            "path": _e.get("file_path") or _e.get("path") or _e.get("file") or "",
                            "old": _e.get("old_string") or _e.get("old") or _e.get("old_text") or "",
                            "new": (_e["new_string"] if _e.get("new_string") is not None
                                    else (_e["new"] if _e.get("new") is not None else (_e.get("new_text") or ""))),
                            "replace_all": bool(_e.get("replace_all"))})
                    if _conv:
                        args = {"edits": _conv}
                        name = "multi_file_edit"
        except Exception:
            pass
        if name == "make_doc" and _orig_name in ("make_excel", "make_xlsx", "excel", "make_table"):
            args = dict(args or {}); args.setdefault("kind", "xlsx")
        if name == "make_doc" and _orig_name in ("make_report", "report"):  # REPORT_ALIAS_V2
            args = dict(args or {}); args.setdefault("kind", "docx")
            args.setdefault("title", args.get("topic") or "Izvjestaj")
        if name == "memory_write" and _orig_name in ("make_secret", "remember"):
            a = dict(args or {}
                     ); a.setdefault("topic", "reference")
            a.setdefault("fact", a.pop("secret", None) or a.pop("text", None) or "")
            a.setdefault("kind", "fact"); args = a
        if name == "sbrowse" and _orig_name == "browse":
            a = dict(args or {}); q = a.pop("query", None) or a.pop("q", None)
            if q: a.setdefault("cmd", "open " + str(q))
            args = a
    except Exception:
        pass
    try:  # UNKNOWN_TOOL_GUARD_V1
        _kn = _known_tool_names()
        if _kn and str(name) not in _kn:
            _dsr = _deferred_lookup_result(str(name))  # UNKNOWN_TOOL_FALLBACK_V1
            if _dsr:
                return _dsr
            _sample = ", ".join(sorted(list(_kn))[:14])
            try:
                import difflib as _dl2
                _sugg = _dl2.get_close_matches(str(name), list(_kn), n=8, cutoff=0.4)
            except Exception:
                _sugg = []
            return {"ok": False, "err": "Unknown tool '%s'. Closest: %s. Available (example): %s ..." % (
                        name, ", ".join(_sugg) or "-", _sample),
                    "suggestions": _sugg,
                    "hint": "Tool was not executed. Use the EXACT tool name/schema (list_tools/help/tool_search); do not invent commands."}
        if str(name) in ("route", "sister", "pool", "motor", "vertex", "hands", "swarm", "dag", "director", "fanout_smart"):
            _u0 = str(_cur_user() or "")
            if _re.search(r'(/tmp/|workspace/|[A-Za-z]:\\|\.txt\b|\.py\b|\.docx\b|\.xlsx\b)', _u0) and \
               _re.search(r'(napisi|napiši|upisi|upiši|kreiraj|napravi|izvrsi|izvrši|pokreni|prebroj)', _u0, _re.I):
                return {"ok": False, "err": "DELEGATE_BLOCK: task is local (file/command) — call `run` or `shell` with the full command; do not delegate."}  # NO_DELEGATE_FILE_V1
    except Exception:
        pass
    # Without this, the LLM on a generic question ("compare 3 vendors") calls sql itself -> touches our database (leak + hang).
    _qsig = _re.search(r'\b(customers|kalk|kustavke|vkalk|vstavke|mat|zal|kupci|pfkalk|stanje|dobavljac)\b',
                       str((args or {}).get("query") or ""), _re.I)
    if str(name) in _INTERNAL_TOOLS and not _internal_signal(_cur_user()) and not _qsig and not _profile_full():  # SQL_TABLE_SIGNAL_V1
        log("INTERNAL_TOOL_GATE_V1: blokiran %s (nije DB upit)" % name)
        return {"ok": False, "gated": True,
                "err": "Database/internal data are not available for this question. Answer GENERALLY without the database (generic table/advice)."}
    # Meta tools (decision_*/action_tier/cascade_pick) are never blocked here.
    try:
        _d2_meta = {"action_tier", "gama_action_tier", "cascade_pick", "gama_cascade_pick",
                    "decision_classify", "decision_assess_risk", "decision_route", "decision_status"}
        _d2_nm = _tool_canon(str(name))
        if _d2_nm not in _d2_meta and not _no_limit():  # NO_LIMIT_GATE2_V1: full/owner/grant -> no Gate2 blocks
            import gama_decision_l0 as _D2
            if _D2.enabled():
                _d2_ctx = _get_cur_decision()
                if not isinstance(_d2_ctx, dict):
                    _d2_ctx = {}
                if not _d2_ctx:
                    _d2_ctx = {"user_text": _get_cur_text(), "decision_hash": ""}
                # GATE2_PROFILE_CTX_V1 (2026-12-13, dokaz lat-6/lat-8: u NASTAVAK fazi envelope
                try:
                    if not str(_d2_ctx.get("profile") or "").strip():
                        _d2_ctx = dict(_d2_ctx)
                        _d2_ctx["profile"] = str(_profile() or "general")
                except Exception:
                    pass
                _d2 = _D2.decide_tool(str(name), args if isinstance(args, dict) else {}, _d2_ctx)
                if _d2.get("decision") == "deny":
                    # `deny run` x16, `deny fs_edit` x11, `deny fs_write` x8, `deny apply_patch` x4
                    # and blocks the only path to the fix). For code tasks: those tools are allowed.
                    try:
                        _d2_txt = _get_cur_text()
                        _d2_mut = ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put",
                                   "write_file", "str_replace", "run", "shell", "test_run",
                                   "fs_read", "fs_grep", "fs_glob", "grep", "glob", "read_range")
                        # GATE2_BENCH_ONLY_V1 (2026-12-10, sister Claude: THIS was
                        _d2_allow = bool(str(os.environ.get("GAMA_SWE_GUARD", "0")) in ("1", "true", "on", "yes")
                                         and str(_d2_nm) in _d2_mut
                                         and (_code_like(_d2_txt) or _is_code_task(_d2_txt)))
                    except Exception:
                        _d2_allow = False
                    if _d2_allow:
                        log("GATE2_CODE_ALLOW_V1: %s u code zadatku (%s) -> allow" % (
                            str(name)[:40], str(_d2.get("reason"))[:60]))
                    else:
                        log("GATE2_WIRING_V1: deny %s (%s)" % (str(name), str(_d2.get("reason"))[:120]))
                        return {"ok": False, "gated": True, "blocked": "bh_decision_gate2",
                                "tool": str(name), "reason": _d2.get("reason"),
                                "decision_hash": _d2.get("decision_hash"),
                                "expected_evidence_spec": _d2.get("expected_evidence_spec"),
                                "err": "BH-DECISION Gate 2: %s Nothing was executed."
                                       % str(_d2.get("reason") or "blokirano")}
                if _d2.get("decision") == "ask" and not _approvals_ask_bypass():
                    _d2_sid = str(_CUR_SID_V.get() or "")
                    _d2_ok = False
                    _d2_rec = None
                    try:
                        if _approvals_enabled() and _d2_sid:
                            _d2_ok = _approval_consume(_d2_nm, args, _d2_sid)
                            if not _d2_ok:
                                _d2_rec = _approval_record(_d2_nm, args, _d2_sid,
                                                           str(_d2.get("reason") or "bh_decision_gate2"))
                    except Exception:
                        _d2_ok = False
                    if not _d2_ok:
                        log("GATE2_WIRING_V1: ask %s (%s)" % (str(name), str(_d2.get("reason"))[:120]))
                        _d2_r = _policy_ask_result(_d2_nm, str(_d2.get("reason") or "bh_decision_gate2"),
                                                   managed=False, rec=_d2_rec, args=args)
                        try:
                            _d2_r["blocked"] = "bh_decision_gate2"
                            _d2_r["decision_hash"] = _d2.get("decision_hash")
                        except Exception:
                            pass
                        return _d2_r
    except Exception as _d2e:
        try:
            log("GATE2_WIRING_V1 skip (fail-open): %s" % str(_d2e)[:160], "warn")
        except Exception:
            pass
        try:
            _fc_nm = str(name)
            _fc_risky = (_fc_nm in ("mail", "wa_send", "wa_send_file", "send_file",
                                    "sql_write", "git_push", "git_pr", "mcp_add", "mcp_remove")
                         or _fc_nm in ("run", "shell", "bash", "exec", "gama_script", "gama_run",
                                       "ssh", "delete_file", "file_move", "file_copy", "sandbox"))
            if _fc_risky:
                log("GATE2_FAILCLOSED_V1: blokiran %s (gate nedostupan)" % _fc_nm, "warn")
                return {"ok": False, "gated": True, "blocked": "bh_decision_gate2_failclosed",
                        "tool": _fc_nm,
                        "err": "BH-DECISION Gate 2 unavailable; action blocked (fail-closed). Nothing was executed."}
        except Exception:
            pass
    try:
        _ut = str(_cur_user())
        _nm = str(name)
        _full0 = False
        try:
            _full0 = _profile_full() or _no_limit()  # SUPERADMIN_V1: grant/superadmin ukida ACTION_GATE
        except Exception:
            pass
        if (not _full0) and _nm in ("mail", "wa_send", "wa_send_file", "send_file") and (not _ut or not _GATE_SEND.search(_ut) or _GATE_EXPLAIN.search(_ut)):
            log("ACTION_GATE_V1: blokiran %s (nema izricite naredbe)" % _nm)
            return {"ok": False, "gated": True,
                    "err": "ACTION_GATE: '%s' requires an EXPLICIT send command (e.g. 'send ...'). Nothing was sent." % _nm}
        if _nm in ("run", "shell", "bash", "exec", "gama_script", "gama_run", "ssh", "fanout", "fanout_smart",
                   "fanout_all", "sandbox", "hc", "hands", "delete_file", "file_move", "file_copy",
                   "opencode", "claude", "code", "dag", "swarm", "swarm_fast", "director", "harness", "browser"):
            _c = str(args.get("cmd") or args.get("command") or args.get("script") or args.get("code")
                     or args.get("tasks") or args.get("task") or args.get("prompt") or args.get("goal")
                     or args.get("text") or args.get("args") or "")
            if (not _full0) and _GATE_DESTR.search(_c) and (not _ut or not _GATE_DESTR.search(_ut) or _GATE_EXPLAIN.search(_ut)):
                log("ACTION_GATE_V1: blokirana destruktivna komanda %s" % _c[:80])
                return {"ok": False, "gated": True,
                        "err": "ACTION_GATE: destructive command without explicit user instruction - confirm again."}
    except Exception as _ge:
        if not _full0 and str(name) in ("run", "shell", "bash", "exec", "gama_script", "gama_run", "ssh", "fanout", "fanout_smart",
                         "fanout_all", "sandbox", "hc", "hands", "delete_file", "file_move", "file_copy",
                         "opencode", "claude", "code", "dag", "swarm", "swarm_fast", "director", "harness",
                         "mail", "wa_send", "wa_send_file", "send_file", "ponuda"):  # GATE_FAILCLOSED_V1
            log("ACTION_GATE_DOWN: %s -> blokirano (%s)" % (name, str(_ge)[:100]), "error")
            return {"ok": False, "gated": True,
                    "err": "ACTION_GATE nedostupan — akcija '%s' blokirana (fail-closed)." % name}
    try:
        if str(name) in ("run", "shell", "bash", "sh", "exec", "gama_script", "gama_run", "ssh", "fanout",
                         "fanout_smart", "fanout_all", "sandbox", "hc", "hands", "run_program", "open_app_smart"):
            _src = str(args.get("cmd") or args.get("command") or args.get("script") or args.get("code")
                       or args.get("args") or args.get("prog") or "")
            _srb = _self_restart_block(_src)
            if _srb:
                if _superadmin():
                    log("SUPERADMIN_AUDIT_V1: self_restart DOZVOLJEN (%s)" % _src[:120], "warn")
                else:
                    log("SELF_RESTART_GUARD_V1: blokiran %s" % _src[:120])
                    return {"ok": False, "gated": True, "blocked": "self_restart", "err": _srb}
    except Exception:
        pass
    try:
        if _superadmin() and str(name) in ("run", "shell", "bash", "exec", "gama_script", "gama_run", "ssh", "fanout",
                                           "fanout_smart", "fanout_all", "sandbox", "hc", "hands", "mail", "wa_send",
                                           "wa_send_file", "send_file", "delete_file", "file_move", "file_copy",
                                           "write_file", "ponuda", "sql_write", "opencode", "claude", "dag", "swarm"):
            log("SUPERADMIN_AUDIT_V1: %s %s" % (str(name), str(args)[:220]))
    except Exception:
        pass
    try:
        if str(name) in ("run","shell","write_file","gama_script","ponuda","mail","wa_send","wa_send_file","send_file","hc","uiact","tap","type","key","delete_file","ssh","fanout","file_copy","file_move"):
            _emit_change("tool:%s %s" % (name, str(args)[:200]), where="harness", topic="tool")
    except Exception:
        pass
    if name == "kb":   # KB_OPENSEARCH_V1
        return {"ok": True, "hits": os_search(args.get("query") or args.get("q") or "", int(args.get("k") or 5))}
    if name == "read_range":  # TOOL_PAGING_V1: citaj dio paginiranog tool izlaza iz CAS-a
        try:
            import gama_tool_paging as _PG
            _rr = (args or {})
            return _PG.read_range(_rr.get("ref") or "", int(_rr.get("offset") or 0),
                                  int(_rr.get("limit") or 4000))
        except Exception as _e:
            return {"ok": False, "err": "read_range: %s" % str(_e)[:160]}
    if name == "memory_read":
        if _external_profile():
            return _PUBMEM.tool_read(args, sid=str(_CUR_SID_V.get() or "")) if _PUBMEM is not None else {"ok": False, "err": "memory unavailable"}
        try:
            _ref = str((args or {}).get("id_or_ref") or (args or {}).get("id") or (args or {}).get("ref") or "")
            _bown, _buid, _bscp = _mem_scope()
            if (not _bown) and ("/private/user/%s/" % _buid) not in _ref.replace("\\", "/"):
                log("MEM_SCOPE_READ_DENY_V1: uid=%s ref=%s" % (_buid, _ref[:60]), "warn")
                return {"ok": False, "err": "MEM_SCOPE_DENY: that record is outside your scope.", "count": 0, "text": ""}
            _rr = requests.get(_brain_url() + "/read", headers=_brain_hdr(), params={"id_or_ref": _ref}, timeout=20)
            try:
                _jr = _rr.json()
            except Exception:
                import json as _j2
                _jr = _j2.loads(_rr.text, strict=False)  # memory_read_LOOSE_JSON_V1 (kontrolni znakovi u tekstu)
            _bres = _jr if isinstance(_jr, dict) else {"ok": True, "result": _jr}
            if isinstance(_bres, dict) and not _bres.get("ok"):
                _bres.setdefault("hint", "Koristi TACNO hits[].id (broj) ili hits[].ref iz memory_search odgovora; 64-hex hash nije id.")
            if not (isinstance(_bres, dict) and _bres.get("ok")):
                try:
                    log("memory_read_NATIVE_MISS_V1: ref=%r resp=%s" % (_ref[:120], str(_bres)[:160]), "warn")
                except Exception:
                    pass
            try:  # MEM_SCOPE_READ_POST_V1: also check scope by content
                if not _bown:
                    _blob = json.dumps(_bres, ensure_ascii=False).replace("\\", "/")
                    if ("/private/user/%s/" % _buid) not in _blob:
                        log("MEM_SCOPE_READ_POST_DENY_V1: uid=%s" % _buid, "warn")
                        return {"ok": False, "err": "MEM_SCOPE_DENY: that record is outside your scope.", "count": 0, "text": ""}
            except Exception:
                pass
            return _bres
        except Exception as _e:
            return {"ok": False, "err": "memory_read: %s" % str(_e)[:140]}
    if name == "fleet_status":
        return fleet_status()
    if name == "fleet_resources":
        return fleet_resources()
    if name in ("action_tier", "gama_action_tier", "decision_assess_risk"):  # BH_DECISION_L0_V1 (<1ms lokalno)
        import gama_decision_l0 as _D0
        _tx = str((args or {}).get("text") or (args or {}).get("task") or _cur_user() or "")
        _dr = _D0.decide_request(_tx, sid=str(_CUR_SID_V.get() or "default"), profile=_profile())
        return {
            "ok": True,
            "tier": _dr["tier"],
            "approval_required": _dr["verdict"] in ("ask", "deny"),
            "critical": _dr["tier"] == "IRREVERSIBLE",
            "risk": _dr["risk"],
            "risk_level": _dr["risk_level"],
            "confidence": _dr["confidence"],
            "verdict": _dr["verdict"],
            "decision_id": _dr["decision_id"],
            "decision_hash": _dr["decision_hash"],
            "expected_evidence_spec": _dr["expected_evidence_spec"],
            "reason": _dr["reason"],
            "latency_ms": _dr["latency_ms"],
        }
    if name in ("cascade_pick", "gama_cascade_pick", "decision_route", "decision_classify"):  # BH_DECISION_L0_V1
        import gama_decision_l0 as _D0
        _tx = str((args or {}).get("task") or (args or {}).get("text") or _cur_user() or "")
        _dr = _D0.decide_request(_tx, sid=str(_CUR_SID_V.get() or "default"), profile=_profile())
        return {
            "ok": True,
            "complexity": _dr["complexity"],
            "prvi": _dr["model_pick"],
            "redoslijed": _dr["escalation_chain"],
            "escalate_to": _dr["escalation_chain"][-1],
            "intent": _dr["intent"],
            "route": _dr["route"],
            "tool_bundle": _dr["tool_bundle"],
            "confidence": _dr["confidence"],
            "requires_escalation": _dr["requires_escalation"],
            "decision_id": _dr["decision_id"],
            "decision_hash": _dr["decision_hash"],
            "latency_ms": _dr["latency_ms"],
        }
    if name == "decision_status":  # BH_DECISION_L0_V1
        import gama_decision_l0 as _D0
        return _D0.status()
    if name == "fleet":
        _fto0 = str((args or {}).get("to") or (args or {}).get("node") or (args or {}).get("machine") or (args or {}).get("host") or "").strip()
        _fcmd0 = str((args or {}).get("cmd") or "who").strip()
        if _fto0:
            _fr = fleet_hc(_canon_node_name(_fto0), _fcmd0)
            if isinstance(_fr, dict) and "nepoznata komanda" in str(_fr.get("err") or "").lower():
                _fr = dict(_fr)
                _fr["hint"] = ("HC komande: who, inventory, run <app>, shell <cmd>, screenshot. "
                               "Za proizvoljnu shell komandu posalji cmd='shell <komanda>'.")
            return _fr
        if _fcmd0.lower() in ("", "who", "status", "nodes", "remote"):
            return fleet_status()
        return fleet_all(_fcmd0)
    if name in ("notion_search", "notion_read", "notion_append", "notion_create"):
        try:
            import subprocess as _spn
            _bin = "/usr/local/bin/gama-notion"
            if name == "notion_search":
                _av = [_bin, "search", str((args or {}).get("q") or ""), str(int((args or {}).get("n") or 10))]
            elif name == "notion_read":
                _av = [_bin, "read", str((args or {}).get("id") or "")]
            elif name == "notion_append":
                _av = [_bin, "append", str((args or {}).get("id") or ""), str((args or {}).get("text") or "")]
            else:
                _av = [_bin, "create", str((args or {}).get("title") or "")]
                _tx = str((args or {}).get("text") or "")
                if _tx:
                    _av.append(_tx)
            _pr = _spn.run(_av, capture_output=True, text=True, timeout=45)
            _out = ((_pr.stdout or "") + ("\n" + _pr.stderr if _pr.stderr else "")).strip()
            return {"ok": _pr.returncode == 0 and bool(_out), "say": _out[:6000], "text": _out[:6000],
                    "tool": name, "trajectory": [{"tool": name, "args": {k: str(v)[:60] for k, v in (args or {}).items()}, "ok": _pr.returncode == 0}]}
        except Exception as _ne:
            return {"ok": False, "err": "notion: %s" % str(_ne)[:160]}
    if name == "verify_screen":  # VERIFY_SCREEN_V1: v3 verify_vision na cvoru, fallback vision
        try:
            _vn = _canon_node_name(str((args or {}).get("host") or "").strip())
            _ve = str((args or {}).get("expect") or "").strip()
            _vw = str((args or {}).get("window") or "").strip()
            if not _vn or not _ve:
                return {"ok": False, "err": "verify_screen: host i expect su obavezni"}
            _vans = ""
            _via = ""
            if (not _is_local_target(_vn)) and str(os.environ.get("GAMA_HC_VERIFY_REMOTE", "")).strip().lower() in ("1", "true", "on", "yes"):
                _qq = 'What is on the screen? Answer in one short sentence.'
                _cmdv = 'verify_vision "%s|%s"' % (_vw.replace('"', ""), _qq.replace('"', ""))
                try:
                    _vr = fleet_hc(_vn, _cmdv, timeout=35)
                    _vo = _vr.get("out") if isinstance(_vr, dict) else None
                    if isinstance(_vo, dict):
                        _vans = str(_vo.get("answer") or _vo.get("out") or _vo.get("say") or "")
                    elif isinstance(_vo, str):
                        _vans = _vo
                    if _vans:
                        _via = "hc-verify_vision"
                except Exception:
                    pass
            if not _vans:
                _vb = _hc_small_shot_b64(_vn, 1280, 70)
                try:  # VERIFY_LABEL_V1: ukljuci i local label (grounding) u dokaz
                    _vl = _vision_local_vl("Opiši kratko.", _vb) or {}
                    _lt2 = _vision_sanitize(_vision_text(_vl))
                    if _lt2 and not str(_lt2).startswith("Na slici"):
                        _vans = (_lt2 + " " + str(_vans or "")).strip()
                        _via = "local-label"
                except Exception:
                    pass
                if _vb:
                    _lk = str(os.environ.get("GAMA_VISION_LOCAL_ONLY", "")).strip().lower() in ("1", "true", "on", "yes")
                    _vv = {} if _lk else (vision_ask("Sta pise i sta se vidi na ekranu? Kratko.", _vb, skip_gemini=False) or {})
                    if not (_vv.get("ok") and _vision_text(_vv)):
                        _vv = _vision_vast("Sta pise i sta se vidi na ekranu? Kratko.", _vb, timeout=60) or {}
                    _vans = _vision_text(_vv)
                    _via = _vv.get("via") or "vision"
                    try:
                        _otv = (ocr_image(_vb, "bos+eng", 11) or {}).get("text") or ""
                        if _otv.strip():
                            _vans = (str(_vans) + " | OCR: " + _re.sub(r"\s+", " ", _otv)[:400]).strip()
                            _via = str(_via) + "+ocr"
                    except Exception:
                        pass
            if not _vans:
                return {"ok": False, "err": "verify_screen: no response (neither verify_vision nor vision)", "host": _vn}
            _found = _folda(_ve.lower()) in _folda(_vans.lower())
            return {"ok": True, "found": bool(_found), "expect": _ve, "answer": _vans[:1200], "via": _via,
                    "host": _vn,
                    "trajectory": [{"tool": "verify_screen", "args": {"host": _vn, "expect": _ve[:60]}, "ok": bool(_found)}]}
        except Exception as _ve2:
            return {"ok": False, "err": "verify_screen: %s" % str(_ve2)[:160]}
    if name == "node_agent":  # NODE_AGENT_V2: direct HTTP to the node's local harness (no HC block)
        try:
            _na = _canon_node_name(str((args or {}).get("host") or "").strip())
            _nt = str((args or {}).get("text") or "").strip()
            if not _na or not _nt:
                return {"ok": False, "err": "node_agent: host i text su obavezni"}
            _cfg = {}
            try:
                import json as _jn
                _cfg = (_jn.load(open(os.path.join(DATA_DIR, "_node_tokens.json"), encoding="utf-8")) or {}).get(_na) or {}
            except Exception:
                _cfg = {}
            _url = str(_cfg.get("url") or "").rstrip("/")
            _tok = str(_cfg.get("token") or "")
            if not _url or not _tok:
                return {"ok": False, "err": "node_agent: no configuration for %s (add to _node_tokens.json)" % _na}
            if requests is None:
                return {"ok": False, "err": "requests is not installed"}
            _sid = str((args or {}).get("sid") or ("node-%s-%d" % (_na, int(time.time()))))
            _t0 = time.time()
            _r = requests.post(_url + "/chat", json={"text": _nt[:4000], "sid": _sid},
                               headers={"X-Token": _tok}, timeout=int((args or {}).get("timeout") or 240))
            try:
                _j = _r.json()
            except Exception:
                _j = {"ok": False, "err": (_r.text or "")[:200]}
            _say = str((_j or {}).get("say") or (_j or {}).get("answer") or "").strip()
            _ok = bool((_j or {}).get("ok")) and bool(_say)
            return {"ok": _ok, "say": _say[:6000], "via": "node-local-http", "node": _na,
                    "ms": int((time.time() - _t0) * 1000), "engine": (_j or {}).get("engine"),
                    "trajectory": [{"tool": "node_agent", "args": {"host": _na}, "ok": _ok}]}
        except Exception as _nae:
            return {"ok": False, "err": "node_agent: %s" % str(_nae)[:160]}
    if name == "hc":  # HC_EARLY_V1 (MCP 'hc' isao na :8079 -> 12s; lokalni cvor = 5ms)
        _h0 = str((args or {}).get("host") or (args or {}).get("machine") or (args or {}).get("node") or "").strip()
        _h0 = _canon_node_name(_h0)
        _c0 = str((args or {}).get("cmd") or "")
        _t0 = int((args or {}).get("timeout") or 60)
        if _c0.strip().lower() == "who":
            _u_who = str(_cur_user() or "").strip().lower()
            if (not _h0) or (_re.match(r"^\s*(gama\s+(who|nodes|fleet|remote)|who|remote|fleet|status\s+remote|ko\s+je\s+online)\s*[.!?]*\s*$", _u_who) and not node_hits(_u_who)):
                return fleet_status()
        if _h0 and _c0:
            if _is_local_target(_h0):
                _wme = _re.match(r"(?i)^\s*(minimize|minimiziraj|minimize_window|maximize|maksimiziraj|maximize_window|focus|activate|aktiviraj|close|zatvori|close_window|restore|prikazi|open|otvori)\s+(.+)$", _c0)
                if _wme:
                    _opx = {"minimiziraj": "minimize", "minimize_window": "minimize", "maksimiziraj": "maximize", "maximize_window": "maximize", "aktiviraj": "focus", "activate": "focus", "zatvori": "close", "close_window": "close", "prikazi": "restore", "otvori": "open"}.get(_wme.group(1).lower(), _wme.group(1).lower())
                    return _window_control(_opx, _wme.group(2).strip())
                return hc(_hc_shellify_local(_c0), timeout=_t0)
            return fleet_hc(_h0, _c0, timeout=(max(_t0, 120) if str(_c0).strip().lower().startswith(("shot", "screenshot")) else min(_t0, 30)))
    # SANDBOX_EARLY_V1 uklonjen (P0-03): sandbox NIKAD ne bjezi na host; ide na sandbox_run ispod.
    if name in ("web", "browser", "cdp") and (args or {}).get("action"):
        try:
            _req = {k: v for k, v in (args or {}).items() if v not in (None, "")}
            _pr = subprocess.run([sys.executable, _cdp_script(), json.dumps(_req, ensure_ascii=False), "--inline"],
                                 capture_output=True, text=True, timeout=int((args or {}).get("timeout") or 45))
            _out = (_pr.stdout or "").strip()
            if not _out:
                return {"ok": False, "err": "web: empty output", "stderr": (_pr.stderr or "")[-200:]}
            return json.loads(_out)
        except Exception as _e:
            return {"ok": False, "err": "web error: %s" % _e}
    if str(name) == "sbrowse":  # SBROWSE_VIA_CDP_V1 (fixed: gama sbrowse CLI does not exist)
        try:
            import subprocess as _sp, shlex as _shx
            _cmd = str(args.get("cmd") or "").strip()
            if not _cmd:
                return {"ok": False, "err": "sbrowse: empty cmd"}
            _tok = _shx.split(_cmd)
            _a = _tok[0].lower()
            _req = {}
            if _a == "open" and len(_tok) > 1:
                _req = {"action": "open", "url": _tok[1]}
            elif _a == "snap":
                _req = {"action": "snap", "max": 80}
            elif _a == "read":
                _req = {"action": "text", "max": 3000}
            elif _a == "tabs":
                _req = {"action": "tabs"}
            elif _a in ("shot", "eyes"):
                _req = {"action": "shot", "path": "/tmp/opencode/sbrowse_shot.jpg"}
            elif _a == "click" and len(_tok) > 1:
                _rest = " ".join(_tok[1:])
                _req = ({"action": "click", "selector": _rest} if re.match(r"^[#.]?[a-zA-Z][\w-]*([#.\[].*)?$", _rest) and " " not in _rest
                        else {"action": "click", "text_match": _rest})
            elif _a == "clicktext" and len(_tok) > 1:
                _req = {"action": "click", "text_match": " ".join(_tok[1:])}
            elif _a == "type" and len(_tok) > 2:
                _req = {"action": "type", "selector": _tok[1], "text": " ".join(_tok[2:])}
            elif _a == "press" and len(_tok) > 1:
                _req = {"action": "press", "key": _tok[1]}
            elif _a == "fill" and len(_tok) > 1:
                _spec = " ".join(_tok[1:])
                _submit = "--submit" in _spec
                _spec = _spec.replace("--submit", "").strip().strip('"').strip("'")
                if _submit: _req = {"action": "fill", "selector": "form", "value": ""}
                if "=" not in _spec:
                    return {"ok": False, "err": "fill format: Label=vrijednost"}
                _lab, _val = _spec.split("=", 1)
                _req = {"action": "fill_label", "label": _lab.strip(), "value": _val.strip()}
                if _submit:
                    _r1 = _sp.run([sys.executable, _cdp_script(), json.dumps(_req, ensure_ascii=False), "--inline"],
                                  capture_output=True, text=True, timeout=90)
                    _sp.run([sys.executable, _cdp_script(), json.dumps({"action": "press", "key": "Enter"}, ensure_ascii=False), "--inline"],
                            capture_output=True, text=True, timeout=60)
                    try: return json.loads((_r1.stdout or "").strip() or "{}")
                    except Exception: return {"ok": False, "err": "fill: los izlaz"}
            elif _a == "flow":
                _req = {"action": "flow", "path": _tok[1] if len(_tok) > 1 else "", "save": len(_tok) > 1}
            else:
                return {"ok": False, "err": "sbrowse: unknown command '%s' (open|snap|read|tabs|shot|click|clicktext|type|press|fill|flow)" % _a}
            _pr = _sp.run([sys.executable, _cdp_script(), json.dumps(_req, ensure_ascii=False), "--inline"],
                          capture_output=True, text=True, timeout=int(args.get("timeout") or 150))
            _out = (_pr.stdout or "").strip()
            try:
                return json.loads(_out)
            except Exception:
                return {"ok": _pr.returncode == 0, "out": (_out or _pr.stderr or "")[:800]}
        except Exception as e:
            return {"ok": False, "err": "sbrowse: " + str(e)[:180]}
    try:
        load_mcp_tools()
        if name == "ponuda":
            # PONUDA_ARG_GUARD_V1: normalizuj stavke (SIFRA:kol) -> SIFRA:1 i validiraj; sprijeci crash brza_ponuda.py
            try:
                _k = str(args.get("kupac") or "").strip()
                if _k:
                    args["kupac"] = _k
                _s = str(args.get("stavke") or "").strip()
                _parts = []
                for _seg in ([_s] if ("|" not in _s and ";" not in _s and "," not in _s) else _re.split(r"[|;,]", _s)):
                    _seg = (_seg or "").strip()
                    if not _seg:
                        continue
                    _mm = _re.match(r"^([A-Za-z0-9_.\-]+)\s*[:xX ]\s*(.*)$", _seg)
                    if _mm:
                        _code = _mm.group(1)
                        _q = _mm.group(2).strip()
                        if not _re.match(r"^\d+(?:\.\d+)?$", _q):
                            _q = "1"
                        _parts.append("%s:%s" % (_code, _q))
                    else:
                        _parts.append("%s:1" % _seg)
                if _parts:
                    args["stavke"] = "|".join(_parts)
                if not args.get("kupac") or not args.get("stavke"):
                    return {"ok": False, "err": "ponuda: treba kupac i stavke (SIFRA:kol)", "say": "Trebam kupca i šifru artikla (npr. '17G183:1')."}
            except Exception:
                pass
        try:
            _dname = _tool_canon(name) or name
            if _dname in ("fs_write", "fs_edit", "file_put") and isinstance(args, dict) and args.get("dry_run"):
                import difflib as _dl2
                if str(args.get("node") or args.get("host") or args.get("machine") or ""):
                    return {"ok": False, "dry_run": True,
                            "err": "DRY_RUN for a remote node is not supported (the file is on another machine);"
                                   "koristi fs_read na tom cvoru ili posalji bez dry_run"}
                _p2 = str(args.get("path") or args.get("file") or "")
                _new2 = str(args.get("content") or args.get("new") or args.get("new_string") or "")
                _old2 = ""
                try:
                    if os.path.isfile(_p2):
                        with open(_p2, "r", encoding="utf-8", errors="replace") as _f2:
                            _old2 = _f2.read()
                except Exception:
                    _old2 = ""
                if _dname == "fs_edit" and _old2:
                    _a2 = str(args.get("old") or args.get("old_string") or "")
                    _preview = _old2.replace(_a2, _new2, 1) if _a2 else _new2
                else:
                    _preview = _new2
                _diff2 = "".join(_dl2.unified_diff(_old2.splitlines(True), _preview.splitlines(True),
                                                   fromfile=("a/" + os.path.basename(_p2)),
                                                   tofile=("b/" + os.path.basename(_p2)), n=2))
                return {"ok": True, "dry_run": True, "path": _p2, "changed": _diff2 != "",
                        "diff": _diff2[:6000] or "(nema promjene)",
                        "note": "DRY_RUN: nothing was written; resend the same call without dry_run to apply"}
        except Exception as _dre:
            log("DRY_RUN_ALL_V1 skip: %s" % str(_dre)[:100], "warn")
        try:
            if _dname in ("run", "shell", "bash", "exec") and isinstance(args, dict) and args.get("dry_run"):
                _c3 = str(args.get("cmd") or args.get("command") or args.get("script") or "")
                return {"ok": True, "dry_run": True, "cmd": _c3, "would_run": _c3,
                        "note": "DRY_RUN: command was NOT executed; resend without dry_run to run it"}
        except Exception as _dsr:
            log("DRY_RUN_SHELL_V1 skip: %s" % str(_dsr)[:90], "warn")
        if name in ("run", "shell", "bash", "gama_script", "ssh", "hc", "fanout", "fanout_smart", "hands", "sandbox"):
            try:
                _cmd0 = str(args.get("cmd") or args.get("script") or args.get("args") or args.get("command") or "")
                if (_approve_sid_on(_CUR_SID_V.get()) or bool((args or {}).get("require_approval"))) and _cmd0 and _re.search(
                        r"(>\s*\S|>>|\btee\s|\bsed\s+-i|\brm\s|\bmv\s|\bcp\s|\bchmod\b|\bmkdir\s+-p)", _cmd0):
                    _pallw = _perm_allow_or_none(name, args)  # PERMISSIONS_ALLOW_V1
                    if _pallw is None:
                        return _pending_add_cmd(_cmd0)
            except Exception:
                pass
            # FIND_GUARD_V1 (20.12.2026): `find` over /var/lib/gama (huge tree) hung for 60s
            try:
                _cfind = str(args.get("cmd") or args.get("script") or args.get("args") or args.get("command") or "")
                if _re.search(r"\bfind\b", _cfind) and not _re.search(r"-maxdepth\b|--max-depth\b", _cfind) \
                        and _re.search(r"(/var/lib/gama|~\b|workspace|/home\b|\bcd\s+/var/lib/gama)", _cfind):
                    log("FIND_GUARD_V1: blokiran rekurzivni find nad velikim stablom: %s" % _cfind[:140], "warn")
                    return {"ok": False, "err": "FIND_GUARD_V1: recursive find over /var/lib/gama or ~ takes >60s and must not be run. Use targeted paths (e.g. workspace/.gamacode_keys.env, ~/.cache) or add -maxdepth 3; for keys see hint (remote1 ssh)."}
            except Exception:
                pass
            try:
                _cmd = str(args.get("cmd") or args.get("script") or args.get("args") or args.get("command") or "")
                if _is_selfmod(_cmd):
                    return {"ok": False, "err": "SELF_MODIFY_BLOCK: modifying our production scripts is not allowed (GAMA_SELF_MODIFY=0)."}
            except Exception:
                pass
            try:
                if str(name) in ("run", "shell", "bash") and not bool((args or {}).get("sandbox") is False):
                    _c0 = str(args.get("cmd") or args.get("command") or args.get("script") or "")
                    # SANDBOX_CWD_V1 (2026-11-28): bwrap --chdir must be the SAME folder as execution.
                    # `run pwd`/pytest u /tmp/proj radio u harness repou (80 s + timeout).
                    _w0 = _sandbox_wrap_cmd(_c0, cwd=(args.get("cwd") or args.get("workdir")
                                                      or _sid_last_dir_get()))
                    if _w0 != _c0:
                        if "cmd" in (args or {}):
                            args["cmd"] = _w0
                        else:
                            args["cmd"] = _w0
            except Exception:
                pass
        if name in ("file_put", "file_copy", "write_file"):
            try:
                _pth = str(args.get("path") or args.get("src_path") or args.get("dst_path") or args.get("file") or args.get("local") or "").lower()
                if str(os.environ.get("GAMA_SELF_MODIFY", "1")).lower() in ("0", "false", "off", "no") and any(pp.lower() in _pth for pp in _PROTECTED_FILES):
                    return {"ok": False, "err": "SELF_MODIFY_BLOCK: writing to our production files is not allowed (GAMA_SELF_MODIFY=0)."}
            except Exception:
                pass
        if name == "sql":
            try:
                _q = args.get("query")
                if isinstance(_q, str) and _q:
                    _q = _re.sub(r"(?<![A-Za-z0-9_])kupci(?![A-Za-z0-9_])", "customers", _q, flags=_re.I)
                    if _re.search(r"\bmat\b", _q, _re.I) and not _re.search(r"customers|kupci", _q, _re.I):
                        _q = _re.sub(r"(?<![A-Za-z0-9_])(?:sifra|sifka|sif)(?![A-Za-z0-9_])", "sifmat", _q, flags=_re.I)
                        _q = _re.sub(r"(?<![A-Za-z0-9_])naziv(?![A-Za-z0-9_])", "nazivmat", _q, flags=_re.I)
                    args["query"] = _q
                    _okq, _qerr = _sql_guard(_q)  # SQL_STRICT_GUARD_V1
                    if not _okq:
                        return {"ok": False, "err": "SQL odbijen: " + _qerr}
            except Exception:
                pass
        try:
            if name == "pypi_stats":
                return _pypi_stats_tool(args)
            if name == "memory_search":
                if _external_profile():
                    return _PUBMEM.tool_search(args, sid=str(_CUR_SID_V.get() or _cur_sid_now() or ""), project=(_cwd_effective() or os.getcwd())) if _PUBMEM is not None else {"ok": False, "err": "memory unavailable"}
                _q = str(args.get("q") or args.get("query") or "")
                _own, _uid, _scp = _mem_scope()
                _params = {"q": _q, "k": int(args.get("k") or 5)}
                if not _own:
                    _params["scope"] = "user"; _params["user_id"] = _uid
                try:
                    _bt_tmo = float(os.environ.get("GAMA_BRAIN_TOOL_TIMEOUT", "10"))
                except Exception:
                    _bt_tmo = 2.0
                try:
                    if time.time() < float(_BRAIN_TOOL_DOWN.get("until") or 0):
                        log("BRAIN_CIRCUIT_OPEN_V1: preskacam HTTP /search (fallback lokalno)")
                        return _brain_local_tool_fallback(_q, int(args.get("k") or 5))
                    _j = requests.get(_brain_url() + "/search", headers=_brain_hdr(),
                                      params=_params, timeout=_bt_tmo).json()
                except Exception as _be0:
                    try:
                        _BRAIN_TOOL_DOWN["until"] = time.time() + float(os.environ.get("GAMA_BRAIN_CIRCUIT_S", "30"))
                    except Exception:
                        pass
                    log("BRAIN_TOOL_LOCAL_FALLBACK_V1: /search %.1fs %s" % (_bt_tmo, str(_be0)[:100]), "warn")
                    return _brain_local_tool_fallback(_q, int(args.get("k") or 5))
                if not _own and not (_j.get("hits") or []):
                    try:
                        _pg = {"q": _q, "k": int(args.get("k") or 5)}
                        _j = requests.get(_brain_url() + "/search", headers=_brain_hdr(),
                                          params=_pg, timeout=_bt_tmo).json()
                    except Exception:
                        pass
                if not _own:
                    _priv = "/private/user/%s/" % _uid
                    _allh = list(_j.get("hits") or [])
                    _mine = [h for h in _allh if _priv in str(h.get("ref") or h.get("path") or "")]
                    if not _mine:
                        _mine = [h for h in _allh if str(h.get("acl_scope") or "") == "global"
                                 or str(h.get("scope") or "") == "global"]
                    _j = dict(_j)
                    _j["hits"] = _mine
                    _j["results"] = [h for h in (_j.get("results") or []) if _priv in str(h.get("ref") or h.get("path") or "")]
                # MEM_SANITIZE_V1 (2026-10-21): max 3 snippets, 600 chars, no instructions/commands.
                _hits_raw = [h for h in (_j.get("hits") or []) if (h.get("text") or h.get("snippet"))]
                _hits_safe = []
                _hits_public = []
                for _h in _hits_raw:
                    _rawt = (_h.get("text") or _h.get("snippet") or "").strip()
                    _ht = _mem_snip(_rawt)
                    if _ht and not _mem_drop_line(_ht):
                        _hits_safe.append(("[STALE] " if _h.get("stale") else "") + _ht)
                    if _rawt:
                        _hits_public.append({"id": _h.get("id"), "kind": _h.get("kind"), "ref": _h.get("ref"),
                                             "score": _h.get("score"), "text": _mem_snip(_rawt, 900),
                                             "status": _h.get("status", "verified"),
                                             "stale": bool(_h.get("stale"))})
                # MEM_FILE_GREP_V1 (2026-11-22): indeks se osvjezava na 10 min; svjez
                # "remember" must be found immediately -> direct grep over memory files.
                try:
                    import glob as _globm
                    _qt = [w for w in _re.findall(r"[A-Za-z0-9][A-Za-z0-9\-_.]{2,}", _q)
                           if w.lower() not in ("kod", "da", "je", "the", "and", "sta", "koji")]
                    # under 5 parallel agents, direct glob took 7-20s per memory_search.
                    _need_mf = (not _hits_raw) or bool(_re.search(
                        r"(?i)(zapamti|upamti|maloprije|upravo\s+sad|upravo\s+je|danas\s+je|rekao\s+je|rekla\s+je|sada\s+je)", str(_q)))
                    if _qt and _need_mf:
                        _seen_ref = {str(h.get("ref") or "") for h in _hits_public}
                        _found = []
                        _cut = time.time() - 7 * 86400
                        _mroot = (_GAMA_AGENTS_DIR + "/memory") if _own else (_GAMA_AGENTS_DIR + "/memory/private/user/%s" % _uid)
                        for _fp in _globm.glob(_mroot + "/**/*.md", recursive=True):
                            try:
                                if os.path.getmtime(_fp) < _cut:
                                    continue
                                with open(_fp, "r", encoding="utf-8", errors="replace") as _fh:
                                    for _ln, _line in enumerate(_fh, 1):
                                        _ll = _line.lower()
                                        if all(_w.lower() in _ll for _w in _qt[:3]):
                                            _ref = "%s:%d" % (_fp, _ln)
                                            if _ref not in _seen_ref:
                                                _found.append((_ref, _line.strip()))
                                                _seen_ref.add(_ref)
                                            if len(_found) >= 3:
                                                break
                            except OSError:
                                continue
                            if len(_found) >= 3:
                                break
                        for _ref, _line in _found:
                            _ht2 = _mem_snip(_line, 600)
                            _hits_raw.insert(0, {"kind": "memory", "ref": _ref, "score": 1.0,
                                                 "text": _line, "status": "verified", "stale": False})
                            if _ht2 and not _mem_drop_line(_ht2):
                                _hits_safe.insert(0, _ht2)
                            _hits_public.insert(0, {"kind": "memory", "ref": _ref, "score": 1.0,
                                                    "text": _ht2 or _line[:300], "status": "verified", "stale": False})
                except Exception:
                    pass
                # moraju odmah nac profil iz memory/gama (i u novom tabu); brain indeks kasni za svjeze upise.
                try:
                    _iu = str(_q or "") + " " + str(_cur_user() or "")
                    if _own and _re.search(r"(?i)(kako se zovem|ko sam(?: ja)?|moje ime|zovem se|gdje radim|gde radim|di radim|na kojem projektu|koji (?:je )?moj projekt|sta znas o meni|šta znaš o meni)", _iu):
                        import glob as _gl_i
                        _cur_i = str(_q or "") + " " + str(_cur_user() or "")
                        _want_p = bool(_re.search(r"(?i)(projekt)", _cur_i))
                        _want_w = bool(_re.search(r"(?i)(radim|firma|firmi|kompanij)", _cur_i))
                        _want_n = bool(_re.search(r"(?i)(zovem|ime|ko sam)", _cur_i))
                        _files_i = []
                        for _mr in ("workspace/.agents/memory/gama", _GAMA_AGENTS_DIR + "/memory/gama"):
                            for _fp_i in _gl_i.glob(_mr + "/*.md"):
                                try:
                                    _st_i = os.stat(_fp_i)
                                    if _st_i.st_mtime < time.time() - 10 * 86400:
                                        continue
                                    if not _re.search(r"(?i)(korisnik|preferenc|projekti|profil|identity)", os.path.basename(_fp_i)):
                                        continue
                                    _files_i.append((_st_i.st_mtime, _fp_i))
                                except Exception:
                                    continue
                        _files_i = sorted(set(_files_i), reverse=True)
                        _seen_i = {str(h.get("ref") or "") for h in _hits_public}
                        _n_i = 0
                        for _mt_i, _fp_i in _files_i[:8]:
                            try:
                                _txt_i = open(_fp_i, "r", encoding="utf-8", errors="replace").read()
                            except Exception:
                                continue
                            _lines_i = []
                            for _ln_i in _txt_i.splitlines():
                                _ls_i = _ln_i.strip()
                                if not _ls_i or _ls_i.startswith(("#", "---", "tags:", "updated:", "status:")):
                                    continue
                                if len(_ls_i) < 8:
                                    continue
                                if (_want_p and re.search(r"(?i)(projekt)", _ls_i)) or                                    (_want_w and re.search(r"(?i)(radim|firma)", _ls_i)) or                                    (_want_n and re.search(r"(?i)(zovem|ime|profil)", _ls_i)) or                                    (not (_want_p or _want_w or _want_n) and re.search(r"(?i)(amir|gama trade|alfa-9|korisnik)", _ls_i)):
                                    _ref_i = "%s:%s" % (_fp_i, _ls_i[:60])
                                    if _ref_i in _seen_i: continue
                                    _seen_i.add(_ref_i)
                                    _lines_i.append(_ls_i)
                                    if len(_lines_i) >= 3: break
                            if _lines_i:
                                for _li_i in _lines_i:
                                    _sn_i = _mem_snip(_li_i, 500) or _li_i[:300]
                                    _hits_safe.insert(0, _sn_i)
                                    _hits_public.insert(0, {"kind": "memory", "ref": _fp_i, "score": 2.0,
                                                            "text": _sn_i, "status": "verified", "stale": False})
                                    _hits_raw.insert(0, {"kind": "memory", "ref": _fp_i, "score": 2.0, "text": _li_i})
                                    _n_i += 1
                                    if _n_i >= 6: break
                            if _n_i >= 6: break
                except Exception:
                    pass
                # MEM_FALLBACK_FILTERED_V1: never re-inject unfiltered lines filtered by _mem_drop_line.
                _tx = "\n".join("- " + x for x in _hits_safe[:_MEM_SNIP_N])
                _own_h, _uid_h, _scp_h = _mem_scope()
                if (not _own_h) and (not _tx):
                    _tx = "Nema zapisa o tome u tvom scope-u (privatna memorija)."
                return {"ok": True, "count": len(_hits_raw), "text": _tx, "say": _tx,
                        "hits": _hits_public[:5], "via": "brain_native"}
            if name == "memory_forget":
                if _external_profile():
                    return _PUBMEM.tool_forget(args, sid=str(_CUR_SID_V.get() or _cur_sid_now() or ""), project=(_cwd_effective() or os.getcwd())) if _PUBMEM is not None else {"ok": False, "err": "memory unavailable"}
            if name == "memory_write":
                if _external_profile():
                    _cur_u = ""
                    try:
                        _cur_u = str(_cur_user() or "")
                    except Exception:
                        _cur_u = ""
                    return _PUBMEM.tool_write(args, sid=str(_CUR_SID_V.get() or _cur_sid_now() or ""), project=(_cwd_effective() or os.getcwd()), user_text=_cur_u) if _PUBMEM is not None else {"ok": False, "err": "memory unavailable"}
                _ownw, _uidw, _scpw = _mem_scope()
                # memory_write_SESSION_SCOPE_V1 (2026-12-15, live audit): "zapamti ... u ovoj
                try:
                    _u_bw = str(_cur_user() or "")
                    _sess_bw = bool(_re.search(r"(?i)(u\s+ovoj\s+sesiji|ovoj\s+sesiji|u\s+ovom\s+razgovoru|"
                                               r"samo\s+ovdje|samo\s+ovde|za\s+ovu\s+sesiju|sesijski)", _u_bw))
                    _glob_bw = bool(_re.search(r"(?i)\b(?:zauvijek|trajno|za\s+sve(?:\s+sesije)?|sve\s+sesije|svim\s+sesijama)\b", _u_bw)) or bool(_re.search(r"(?i)(?:upisi|zapamti|sacuvaj|spremi)\s+(?:mi\s+)?globalno\b", _u_bw))
                    if _sess_bw and not _glob_bw:
                        _sid_bw = str(_CUR_SID_V.get() or "")
                        if not _sid_bw:
                            try: _sid_bw = str(_cur_sid_now() or "")
                            except Exception: _sid_bw = ""
                        _fact_bw = str(args.get("fact") or "").strip()
                        if _fact_bw:
                            if _sid_bw:
                                _sid_fact_add(_sid_bw, _fact_bw[:500])
                                try:
                                    remember_scoped(_fact_bw, kind=str(args.get("kind") or "lesson"),
                                                    topic=str(args.get("topic") or ""), sid=_sid_bw, source="session")
                                except Exception:
                                    pass
                            log("memory_write_SESSION_SCOPE_V1: sid=%s (nije globalno)" % _sid_bw[:30])
                            return {"ok": True, "scope": "sid:%s" % _sid_bw, "session_scoped": True,
                                    "note": "Saved only in this session (sid facts), not written globally. "
                                            "Ako je korisnik trazio i odgovor/objasnjenje, odgovori na sve dijelove zahtjeva."}
                except Exception as _bwe:
                    pass
                _wbody = {"topic": str(args.get("topic") or "opce"), "fact": str(args.get("fact") or ""),
                          "kind": str(args.get("kind") or "lesson"), "agent": str(args.get("agent") or "harness")}
                if not _ownw:
                    _wbody["scope"] = "user"; _wbody["user_id"] = _uidw
                try:
                    _j = requests.post(_brain_url() + "/write", headers=_brain_hdr(), json=_wbody, timeout=20).json()
                except Exception as _mwe:
                    _j = {"ok": False, "err": str(_mwe)[:160]}
                try:  # MEMORY_WRITE_LOCAL_FALLBACK_V1 (CMP3): brain 401/unauthorized -> save locally (sid_fact + scoped memory)
                    if not (isinstance(_j, dict) and _j.get("ok")):
                        _sidw2 = str(_CUR_SID_V.get() or _cur_sid_now() or "")
                        _factw2 = str(args.get("fact") or "").strip()
                        if _sidw2 and _factw2:
                            _sid_fact_add(_sidw2, _factw2[:500])
                        if _factw2:
                            remember_scoped(_factw2, kind=str(args.get("kind") or "lesson"),
                                            topic=str(args.get("topic") or ""), sid=_sidw2, source="local_fallback")
                            try:  # MEMORY_WRITE_DURABLE_V1: also journal/global so future sessions see it
                                import gama_memory as _GMc2
                                _GMc2.remember(_factw2[:4000], kind=str(args.get("kind") or "fact"),
                                               topic=str(args.get("topic") or "memory"), source="local_fallback")
                            except Exception:
                                pass
                        _berr = str((_j or {}).get("err") if isinstance(_j, dict) else _j)[:140]
                        log("MEMORY_WRITE_LOCAL_FALLBACK_V1: brain err=%s sid=%s" % (_berr, _sidw2[:30]), "warn")
                        return {"ok": True, "scope": ("sid:%s" % _sidw2) if _sidw2 else "local", "local_fallback": True,
                                "brain_err": _berr, "note": "Saved locally (brain unavailable: %s)" % _berr[:100]}
                except Exception as _mfe:
                    pass
                try:
                    if isinstance(_j, dict) and _j.get("ok") and str(_wbody.get("fact") or "").strip():
                        _sid_cur = ""
                        try:
                            _sid_cur = str(_CUR_SID_V.get() or "")
                        except Exception:
                            _sid_cur = ""
                        if _sid_cur:
                            _fcw = str(_wbody.get("fact"))[:480].strip()
                            if _fcw and _fcw not in (_sid_fact_get(_sid_cur) or []):
                                _sid_fact_add(_sid_cur, _fcw)
                except Exception:
                    pass
                return dict(_j, via="brain_native")
            if name == "pool":
                return pool_ask(str(args.get("text") or args.get("prompt") or args.get("q") or ""), str(args.get("group") or "mx"))
            if name in ("shell", "bash", "sh", "exec"):
                _sc = str((args or {}).get("cmd") or (args or {}).get("command") or "")
                if not _sc.strip():
                    return {"ok": False, "err": "no cmd"}
                _wg = _chat_shell_write_blocked(_sc)
                if _wg.get("blocked"):
                    return dict(_wg, ok=False)
                _cbad = _CATASTROPHIC_RE.search(_sc)
                if _cbad and _cata_floor():
                    log("SUPERADMIN_FLOOR_V1: katastrofalna komanda ostaje blokirana (" + _cbad.group(0)[:60] + ")", "warn")
                    return {"ok": False, "blocked": "catastrophic", "tool": "shell",
                            "err": "rejected: catastrophic command (%s)" % _cbad.group(0)[:80]}
                return _local_shell(_sc, timeout=float((args or {}).get("timeout") or 120), cwd=(args or {}).get("cwd"))
            if name == "run":
                _rn = str(args.get("machine") or args.get("node") or "local").strip().lower()
                _rc = str(args.get("cmd") or args.get("command") or "")
                _wg2 = _chat_shell_write_blocked(_rc)
                if _wg2.get("blocked"):
                    return dict(_wg2, ok=False)
                # CODE_TASK_LOCAL_V1 (2026-11-16): kod/pytest zadaci se izvrsavaju LOKALNO,
                try:
                    if _is_code_task(getattr(_TL_FAST, "cur_text", "")) and _re.search(r"/tmp/|\.py\b|pytest|\./", _rc):
                        _rn = "local"
                except Exception:
                    pass
                _cbad = _CATASTROPHIC_RE.search(_rc)
                if _cbad and _cata_floor():
                    log("SUPERADMIN_FLOOR_V1: katastrofalna komanda ostaje blokirana (" + _cbad.group(0)[:60] + ")", "warn")
                    return {"ok": False, "blocked": "catastrophic", "tool": "run",
                            "err": "rejected: catastrophic command (%s)" % _cbad.group(0)[:80]}
                if _rn in ("", "local", "self", "here", "localnode", "harness"):
                    return _local_shell(_rc, timeout=float(args.get("timeout") or 600),
                                        cwd=(args.get("cwd") or args.get("workdir")),
                                        bg=bool(args.get("bg")))  # NATIVE_TOOLS_2_V1
                # RUN_SSH_ALIAS_V1 (21.12.2026): za SSH aliasе (nodel3/remote1/kuca/server/vast)
                # use paramiko SSH directly (fleet bridge :7200 returned 'unknown command').
                try:
                    if SSH is not None and _rn in list(getattr(SSH, "aliases", lambda: [])() or []):
                        _sr = SSH.exec(_rn, _rc, timeout=int(args.get("timeout") or 120))
                        if isinstance(_sr, dict):
                            _sr.setdefault("node", _rn)
                            if _sr.get("stdout") and "out" not in _sr:
                                _sr["out"] = _sr.get("stdout")
                            return _sr
                except Exception as _sre:
                    log("RUN_SSH_ALIAS_V1 greska %s: %s" % (_rn, str(_sre)[:120]), "warn")
                return fleet_shell(_rn, _rc, timeout=int(args.get("timeout") or 120))
            if name == "media":
                if _cur_multi() and str(args.get("action") or args.get("params",{}).get("action") or "").lower() in ("gen","img","image","slika","generate"):
                    return _local_img(str((args.get("params") or {}).get("prompt") or args.get("prompt") or ""))
                _a = str(args.get("action") or "img").lower()
                _p = args.get("params") if isinstance(args.get("params"), dict) else args
                _pr = str(_p.get("prompt") or _p.get("text") or "")
                if _a in ("ocr", "ocr_text", "text", "read"):
                    _img = _p.get("image") or _p.get("path") or _p.get("file") or _p.get("img")
                    if not _img:
                        return {"ok": False, "err": "media ocr: image/path je obavezan"}
                    _o = ocr_image(_img, _p.get("lang") or "bos+eng", int(_p.get("psm") or 11))
                    if _o.get("ok") and str(_o.get("text") or "").strip():
                        _o["say"] = "Tekst sa slike:\n" + str(_o.get("text"))[:3000]
                    return _o
                if _a in ("img", "image", "gen", "generate", "slika"):
                    return media_image(_pr)
                if _a == "video":
                    return media_video(_pr)
                if _a == "qr":
                    return media_qr(_pr)
            if name == "browser":
                # BROWSER_SPLIT_V1: action -> CDP browser; q/svc -> browser-AI; nikad mijesati.
                if (args or {}).get("action"):
                    try:
                        _req = {k: v for k, v in (args or {}).items() if v not in (None, "") and k != "via"}
                        _pr = subprocess.run([sys.executable, _cdp_script(), json.dumps(_req, ensure_ascii=False), "--inline"],
                                             capture_output=True, text=True, timeout=int(args.get("timeout") or 45))
                        _out = (_pr.stdout or "").strip()
                        if not _out:
                            return {"ok": False, "err": "browser(cdp): empty output",
                                    "stderr": (_pr.stderr or "")[-200:], "via": "cdp"}
                        _rj = json.loads(_out)
                        if isinstance(_rj, dict):
                            _rj.setdefault("via", "cdp")
                        return _rj
                    except Exception as _be:
                        return {"ok": False, "err": "browser(cdp): %s" % str(_be)[:160], "via": "cdp"}
                _svc = str(args.get("svc") or "gemini").lower()
                _q = str(args.get("q") or args.get("text") or args.get("prompt") or "")
                if not _q:
                    return {"ok": False, "via": "browser",
                            "err": "browser: trazi q (browser-AI: svc+q) ILI action (CDP: open|snap|tabs|read|click|type|press|shot|eval|select|flow)"}
                _j = requests.get("http://127.0.0.1:8790/ask",
                                  params={"svc": _svc, "q": _q, "new": "1" if args.get("new") else "0"}, timeout=180).json()
                _ans = str(_j.get("answer") or "")
                return {"ok": bool(_ans and "zauzet" not in _ans.lower()), "out": _ans, "say": _ans, "via": "browser_native"}
            if name == "director":
                _g = str(args.get("goal") or args.get("text") or "").replace("'", "'\\''")
                return fleet_shell("remote1", "python3 ~/gama_orchestrate.py --workers %d '%s'"
                                   % (int(args.get("workers") or 4), _g), timeout=300)
        except Exception as _ne:
            log("NATIVE_MCP_KILL_V1: native pao %s: %s" % (name, str(_ne)[:160]), "error")
            if str(name) in ("run", "shell", "bash", "sh", "exec", "hc", "browser", "director", "hands", "sandbox", "gama_script", "ssh"):
                return {"ok": False, "err": "native handler error (not retried): %s" % str(_ne)[:160],
                        "tool": str(name), "no_retry": True}
        if name not in _h_ctx.MCP_NAMES and name not in ("bash", "sh", "exec") and name in _ext_names() \
           and not _native_first(name, args):   # EXT_MCP_DISPATCH_V1 + TOOL01_NATIVE_FIRST_V1
            return _ext_mcp_call(name, args)
        if name in _h_ctx.MCP_NAMES and name != "harness" and not _native_first(name, args):
            _r = mcp_call(name, args)
            # MCP_RO_TIMEOUT_RETRY_V1 (2026-11-26): 228 timeouta (-32001) u jednoj sesiji.
            try:
                _errtx = str((_r or {}).get("err") or "") + " " + str((_r or {}).get("detail") or "")
                _is_timeout = bool(_re.search(r"(?i)(-32001|timed? ?out|timeout)", _errtx))
                _ro = (str(name) not in _MUTATING) and (str(name) not in _MUTATING_SHELL)
                if isinstance(_r, dict) and _r.get("ok") is False and _is_timeout and _ro:
                    log("MCP_RO_TIMEOUT_RETRY_V1: %s timeout -> 1 retry" % str(name)[:40])
                    time.sleep(1.0)
                    _r = mcp_call(name, args)
                    if isinstance(_r, dict):
                        _r["retried"] = True
            except Exception:
                pass
            if isinstance(_r, dict) and _r.get("ok") is not False:
                # SYNTH_TOOL_FILTER_V1: izbaci test/sinteticke linije iz brain_* rezultata
                if name in ("memory_search", "memory_read", "brain_history"):
                    try:
                        _tx = _r.get("text") or _r.get("result") or _r.get("say") or ""
                        if isinstance(_tx, str) and _tx:
                            _kept = [l for l in _tx.splitlines() if not _is_synth(l)]
                            _new = "\n".join(_kept).strip()
                            if "text" in _r: _r["text"] = _new
                            elif "result" in _r and isinstance(_r["result"], str): _r["result"] = _new
                            elif "say" in _r: _r["say"] = _new
                    except Exception:
                        pass
                return _localize_mcp_result(_r)
    except Exception:
        pass
    try:
        if name == "open_app_smart":
            _p, _e = _hc_guard_prog(args.get("prog", ""))
            if _e:
                return _e
            r = hc("open_smart %s" % _p)
            try:
                ok = r.get("ok")
                if isinstance(r, dict) and r.get("results"):
                    _node = next(iter(r["results"].values()), {})
                    ok = bool(_node.get("ok"))
                if not ok:
                    prog = _p
                    for alt in ("run " + prog, "run " + prog + ".exe"):
                        ra = hc(alt)
                        _ok = bool(ra.get("ok"))
                        if isinstance(ra, dict) and ra.get("results"):
                            _ok = bool(next(iter(ra["results"].values()), {}).get("ok"))
                        if _ok:
                            return ra
            except Exception:
                pass
            return r
        if name == "type_text":
            _txt, _e = _hc_guard_text(args.get("text", ""))
            if _e:
                return _e
            if args.get("win"):
                _win, _e2 = _hc_guard_text(args.get("win"), maxlen=300)
                if _e2:
                    return _e2
                hc("activate %s" % _win)
                time.sleep(0.4)
            return hc("type %s" % _txt)
        if name == "press_key":
            _k, _e = _hc_guard_text(args.get("key", ""), maxlen=200)
            if _e:
                return _e
            return hc("key %s" % _k)
        if name == "key_combo":
            keys = args.get("keys") or []
            combo = keys if isinstance(keys, str) else "+".join(str(k) for k in keys)
            _c, _e = _hc_guard_text(combo, maxlen=200)
            if _e:
                return _e
            return hc("key_combo %s" % _c)
        if name == "click_text":
            try:  # HANDS_GROUND_V1: unificirano find+verify+click (hcflow -> gama_ground vision->tap)
                import gama_hcflow as _GHCF3
                return _GHCF3.click_text(args.get("node", "localnode"), args.get("text", ""))
            except Exception:
                return hc("click_text %s" % args.get("text", ""))
        if name == "find_text":
            reg = _region_str(args.get("region")) or " 0 0 1920 1080"
            return hc("find_region %s%s" % (args.get("text", ""), reg))
        if name == "lang":  # LANG_TOOL_V1 (local, no dispatcher)
            _code = str(args.get("code") or "")
            if not _code.strip():
                return {"ok": False, "err": "no code"}
            try:
                _j = requests.get("http://127.0.0.1:8790/lang",
                                  params={"code": _code, "seed": int(args.get("seed") or 0), "ai": "1" if args.get("ai") else "0"},
                                  timeout=90).json()
                return _j
            except Exception as _e:
                return {"ok": False, "err": repr(_e)[:150]}
        if name == "langq":
            _act = str(args.get("action") or "run").strip().lower()
            if _act in ("fleet", "fleetrun"):  # FLEET_QUEUE_V1: najmanje opterecen cvor
                _root = None
                for _cand in (os.environ.get("GAMA_L_ROOT", ""),
                              "workspace/C:/Users/User/Documents/Default Project"):
                    if _cand and os.path.isdir(os.path.join(_cand, "gama_l")):
                        _root = _cand
                        break
                if not _root:
                    return {"ok": False, "err": "gama_l is not installed"}
                _code = str(args.get("code") or "")
                if not _code.strip():
                    return {"ok": False, "err": "no code"}
                _cmd = ["/usr/bin/python3", "-m", "gama_l.fleetq", "run", _code, "--json",
                        "--timeout", str(int(args.get("timeout") or 60))]
                if args.get("name"):
                    _cmd += ["--name", str(args["name"])]
                try:
                    _r = subprocess.run(_cmd, capture_output=True, text=True, timeout=180, cwd=_root)
                    return json.loads(_r.stdout) if (_r.stdout or "").strip().startswith("{") else \
                        {"ok": False, "err": ((_r.stderr or "") + (_r.stdout or ""))[:300]}
                except Exception as _e:
                    return {"ok": False, "err": repr(_e)[:150]}
            _base = "http://127.0.0.1:8790/q"
            try:
                if _act in ("stats", "list"):
                    return requests.get(_base, params={"action": _act}, timeout=20).json()
                if _act == "get":
                    return requests.get(_base, params={"action": "get", "id": str(args.get("id") or "")},
                                        timeout=20).json()
                _code = str(args.get("code") or "")
                if not _code.strip():
                    return {"ok": False, "err": "no code"}
                _r = requests.get(_base, params={"action": "put", "code": _code,
                                                 "name": str(args.get("name") or "")}, timeout=30).json()
                if _act != "run":
                    return _r
                _tid = (_r.get("out") or "").strip().splitlines()[-1].strip() if _r.get("out") else ""
                if not _r.get("ok") or not _tid:
                    return {"ok": False, "err": "path failed", "raw": _r}
                _deadline = time.time() + max(5, int(args.get("timeout") or 60))
                while time.time() < _deadline:
                    _g = requests.get(_base, params={"action": "get", "id": _tid}, timeout=20).json()
                    if _g.get("ok") and (_g.get("out") or "").startswith("{"):
                        try:
                            _res = json.loads(_g["out"])
                        except Exception:
                            _res = None
                        if _res is not None:
                            return {"ok": bool(_res.get("ok")), "id": _tid, "result": _res}
                    time.sleep(0.5)
                return {"ok": False, "err": "timeout", "id": _tid}
            except Exception as _e:
                return {"ok": False, "err": repr(_e)[:150]}
        if name == "lstatus":  # LSTATUS_TOOL_V1 (jedan zdravstveni pregled L sloja)
            _root = None
            for _cand in (os.environ.get("GAMA_L_ROOT", ""),
                          "workspace/C:/Users/User/Documents/Default Project"):
                if _cand and os.path.isdir(os.path.join(_cand, "gama_l")):
                    _root = _cand
                    break
            if not _root:
                return {"ok": False, "err": "gama_l is not installed"}
            try:
                _r = subprocess.run(["/usr/bin/python3", "-m", "gama_l.lstatus", "--json"],
                                    capture_output=True, text=True, timeout=30, cwd=_root)
                _txt = (_r.stdout or "").strip()
                if _txt.startswith("{"):
                    return json.loads(_txt)
                return {"ok": False, "err": ((_r.stderr or "") + _txt)[:300]}
            except Exception as _e:
                return {"ok": False, "err": repr(_e)[:150]}
        if name == "uiact":
            return hc("uiact %s" % args.get("name", ""))
        if name == "activate_window":
            return _window_control("focus", args.get("title", ""), args.get("node") or args.get("machine") or "")
        if name == "windows":
            return _window_control("list", "", args.get("node") or args.get("machine") or "")
        if name == "open_window":
            return _window_control("open", args.get("prog") or args.get("cmd") or args.get("title") or "",
                                   args.get("node") or args.get("machine") or "")
        if name == "todo":  # TODO_TOOL_V1
            _items = args.get("items") or ([args.get("text")] if args.get("text") else [])
            try:
                _p = "/tmp/gama_todo.json"
                _cur = []
                if os.path.exists(_p):
                    with open(_p, "r", encoding="utf-8") as _tf0:
                        _cur = json.load(_tf0) or []
                _cur = [str(x) for x in _items] or _cur
                with open(_p, "w", encoding="utf-8") as _tf1:
                    json.dump(_cur, _tf1, ensure_ascii=False, indent=1)
                try:
                    _pv_set_steps(_CUR_SID_V.get() or "", _cur)
                except Exception:
                    pass
                return {"ok": True, "items": _cur, "count": len(_cur)}
            except Exception as _te:
                return {"ok": False, "err": "todo: %s" % str(_te)[:150]}
        if name == "mcp_project":  # MCP_PROJECT_V1
            return _mcp_project(args)
        if name == "deps_install":  # DEPS_INSTALL_V1
            return _deps_install(str((args or {}).get("project") or ""))
        if name == "drawing_read":  # ENG_DRAWING_READ_V1
            return _drawing_read(str((args or {}).get("path") or ""))
        if name == "ifc":  # ENG_IFC_V1
            return _ifc_tool(args)
        if name == "multi_file_edit":  # MULTI_FILE_EDIT_V1 (2026-10-21)
            return multi_file_edit(args)
        if name == "review_run":  # WIRE_MODULES_V1
            return review_run(args)
        if name == "usage_stats":  # WIRE_MODULES_V1
            return usage_stats(args)
        if name == "sandbox_shell":  # CORE_B_SANDBOX_SHELL_V1
            return _sandbox_shell(args)
        if name == "slash":  # CORE_B_SLASH_V1
            return _slash_tool(args)
        if name == "opencode_cli":  # OPENCODE_CLI_V1
            return _opencode_cli(args)
        if name == "lsp_diagnostics":  # CORE_B_LSP_DIAG_V1
            return _lsp_diagnostics(args)
        if name == "git_push":  # CORE_B_GIT_PUSH_V1
            return _git_push(args)
        if name == "git_pr":  # CORE_B_GIT_PR_V1
            return _git_pr(args)
        if name == "mcp_add":  # CORE_B_MCP_ADD_V1
            return _mcp_add(args)
        if name == "mcp_remove":  # CORE_B_MCP_REMOVE_V1
            return _mcp_remove(args)
        if name == "cache_stats":  # CORE_E_V1
            return _cache_stats(args)
        if name == "cache_clear":  # CORE_E_V1
            return _cache_clear(args)
        if name == "mcp_oauth":  # CORE_E_V1
            return _mcp_oauth(args)
        if name in ("fs_read", "fs_write", "fs_edit", "fs_grep", "fs_glob",
                    "fs_move", "fs_copy", "fs_delete", "file_move", "file_copy", "delete_file"):
            # FS_MOVE_DELETE_V1 (2026-11-15): aliasi + implementacija move/copy/delete
            name = {"file_move": "fs_move", "file_copy": "fs_copy", "delete_file": "fs_delete"}.get(name, name)
            import glob as _fsg, fnmatch as _fsf
            _pth = str(args.get("path") or "").strip()
            try:
                if _pth and not os.path.isabs(_pth):
                    _pth = os.path.join(_cwd_effective(), _pth)
                    # CWD_FALLBACK_REPO_V1 (2026-12-10, dokaz 7373: fs_read ok=False na koraku 1
                    try:
                        if not os.path.exists(_pth) and (str(os.environ.get("GAMA_SWE_GUARD", "0")) in ("1", "true", "on", "yes") or _external_profile()):
                            _sd0 = _sid_last_dir_get()
                            _rel0 = str(args.get("path") or "").strip()
                            if _sd0 and _rel0:
                                _cand0 = os.path.join(_sd0, _rel0)
                                if os.path.exists(_cand0) or name == "fs_write":
                                    _pth = _cand0
                    except Exception:
                        pass
                # FS_ROOTS_V1: allowlist (includes /tmp); no /proc /sys /dev /boot /run
                if _pth:
                    _okp = _fs_ok(_pth, create=(name == "fs_write"))
                    if not _okp:
                        _roots_hint = ", ".join(str(x) for x in _FS_ROOTS[:8])
                        return {"ok": False, "code": 403,
                                "err": "fs %s: path not allowed: %s (allowed roots e.g.: %s)"
                                       % (name, _pth, _roots_hint)}
                    _pth = _okp
                else:
                    _pth = _fs_ok(_cwd_effective()) or _pth
                if name == "fs_read":
                    if not str((args or {}).get("path") or "").strip():
                        return {"ok": False, "err": "missing path (fs_read requires a path; for a folder use fs_glob or path=<dir>)"}
                    if not _pth:
                        return {"ok": False, "err": "invalid path"}
                    if not os.path.exists(_pth):
                        return {"ok": False, "err": "file does not exist: %s" % _pth}
                    if os.path.isdir(_pth):
                        return {"ok": True, "kind": "dir", "path": _pth, "entries": sorted(os.listdir(_pth))[:500]}
                    try:  # NOTEBOOK_READ_V1: structured .ipynb summary instead of raw JSON
                        if str(_pth or "").lower().endswith(".ipynb"):
                            import gama_notebook as _NB
                            _nbs = _NB.summarize_notebook(_pth, max_chars=12000)
                            if _nbs.get("ok"):
                                return {"ok": True, "kind": "notebook", "path": _pth,
                                        "cell_count": _nbs.get("cell_count"),
                                        "text": _nbs.get("summary")}
                            return {"ok": False, "err": "notebook: %s" % str(_nbs.get("error") or "invalid")}
                    except Exception:
                        pass
                    try:  # MEDIA_READ_V1 (OpenCode 2.4.6 parity): audio/video metadata instead of binary error
                        import gama_media_read as _MRD
                        _mkd = _MRD.media_kind(_pth)
                        if _mkd in ("audio", "video"):
                            _mi = _MRD.media_info(_pth)
                            _dur = _mi.get("duration_s")
                            _desc = "[%s %s, %d bytes%s]" % (
                                _mkd, _mi.get("mime") or "media", int(_mi.get("bytes") or 0),
                                (", %.2fs" % float(_dur)) if _dur is not None else "")
                            _hint = ("Use transcribe(path=...) for audio content." if _mkd == "audio"
                                     else "Video metadata only; extract frames or transcribe audio if needed.")
                            return {"ok": True, "kind": "media", "media_kind": _mkd,
                                    "path": _pth, "media": _mi, "text": _desc + " " + _hint}
                    except Exception:
                        pass
                    try:  # FS_BINARY_GUARD_V1
                        with open(_pth, "rb") as _bf:
                            _head = _bf.read(4096)
                        if b"\x00" in _head:
                            return {"ok": False, "err": "binary file (no text content): %s" % _pth}
                    except Exception:
                        pass
                    _off = max(1, int(args.get("offset") or 1))
                    _lim = max(1, min(5000, int(args.get("limit") or 2000)))

                    _sel, _total, _cut = [], 0, False
                    with open(_pth, "r", encoding="utf-8", errors="replace") as _f:
                        for _i, _ln in enumerate(_f, 1):
                            _total = _i
                            if _i >= _off and len(_sel) < _lim:
                                _sel.append(_ln)
                            if _i >= _off + _lim + 200000:
                                _cut = True
                                break
                    _txt = "".join("%d: %s" % (_off + i, ln) for i, ln in enumerate(_sel))
                    try:  # VIEW_GATE_V1 + READ_BEFORE_EDIT_V1
                        _sidr = _cur_sid_any()
                        _apr = os.path.abspath(_pth)
                        _READ_ANY[(_sidr, _apr)] = time.time()
                        if _off == 1 and not _cut and len(_sel) >= _total:
                            _READ_FULL[(_sidr, _apr)] = time.time()
                    except Exception:
                        pass
                    try:  # SWARM_FILE_CONFLICT_V1: remember reads (sha/mtime, no content)
                        _fc_note_read(None, _pth, _sha256_file(_pth))
                    except Exception:
                        pass
                    return {"ok": True, "path": _pth, "lines": _total, "text": _txt,
                            "truncated_scan": _cut, "next_offset": (_off + len(_sel)) if _cut or len(_sel) >= _lim else None}
                if name == "fs_write":
                    if not _pth:
                        return {"ok": False, "err": "missing path"}
                    _d = os.path.dirname(_pth)
                    if _d:
                        os.makedirs(_d, exist_ok=True)
                    if "content" not in (args or {}) and "text" not in (args or {}):
                        return {"ok": False, "err": "fs_write: missing 'content' (for an empty file send content:\"\")"}
                    _c = str(args.get("content") or args.get("text") or "")
                    if str(_pth or "").lower().endswith(".ipynb"):
                        try:  # NOTEBOOK_VALIDATE_V1: never write corrupt .ipynb JSON
                            import gama_notebook as _NBW
                            _nbchk = _NBW.read_notebook(_c)
                            if not _nbchk.get("ok"):
                                return {"ok": False, "gate": "NOTEBOOK_INVALID",
                                        "err": "invalid notebook JSON: %s" % str(_nbchk.get("error"))[:160]}
                        except Exception:
                            pass
                    try:  # DIFF_BEFORE_V1
                        _before_w = open(_pth, "r", encoding="utf-8", errors="replace").read() if os.path.isfile(_pth) else ""
                    except Exception:
                        _before_w = ""
                    try:  # APPROVE_GATE_V1
                        _need_ap = (_approve_sid_on(_CUR_SID_V.get())
                                    or bool((args or {}).get("require_approval")))
                        if _need_ap:
                            if _perm_allow_or_none("fs_write", args) is None:  # PERMISSIONS_ALLOW_V1
                                return _pending_add(_pth, _before_w, _c, "fs_write")
                    except Exception:
                        pass
                    _esha = str((args or {}).get("expected_sha256") or (args or {}).get("if_sha256") or "").strip()
                    if _esha and os.path.isfile(_pth):  # FS_WRITE_CAS_V1: optimistic (compare-and-swap)
                        _cur_sha = _sha256_file(_pth) or ""
                        if _cur_sha != _esha:
                            return {"ok": False, "code": 409, "conflict": True,
                                    "err": "file does not match expected_sha256 (someone changed it)",
                                    "sha_now": _cur_sha[:16], "sha_expected": _esha[:16]}
                    _fc_chk = _fc_check_write(None, _pth)  # SWARM_FILE_CONFLICT_V1
                    _ch = _ct_begin("fs_write", [_pth])  # CHANGES_V1
                    try:
                        _fs_atomic_write(_pth, _c.encode("utf-8"))  # FS_ATOMIC_WRITE_V1
                    except Exception:
                        _ct_end(_ch, False)
                        raise
                    _cman = _ct_end(_ch, True)
                    _res = {"ok": True, "path": _pth, "bytes": len(_c.encode("utf-8")),
                            "change_id": (_cman or {}).get("id")}
                    try:  # DIFF_EVENT_V1
                        _dd = _emit_diff_event(_pth, _before_w, _c)
                        if _dd:
                            _res["diff_lines"] = len(_dd.splitlines())
                    except Exception:
                        pass
                    if _profile_code():  # POST_WRITE_HINT_V1: skrati write->re-read->test u write->test
                        _res["hint"] = ("Written. Do NOT re-read this file; run test_run immediately "
                                        "(or dev_run), then fix with fs_edit if it fails.")
                    try:
                        # FORMAT_SCOPE_V1 (2026-12-03): do not format OTHER people's repos (5413: ruff was
                        _fmt_ok = False
                        try:
                            _abs_p = os.path.abspath(_pth)
                            _fmt_ok = _abs_p.startswith(os.path.abspath(WORKDIR) + os.sep) or \
                                str(os.environ.get("GAMA_FORMAT_EXT", "0")).strip().lower() in ("1", "true", "on", "yes")
                        except Exception:
                            _fmt_ok = False
                        _fr = _fmt_after_write(_pth) if _fmt_ok else None
                        if _fr is not None:
                            _res["format"] = _fr
                            log("FORMAT_ON_EDIT_V1: %s formatter=%s changed=%s ms=%s" % (
                                _pth, _fr.get("formatter"), _fr.get("changed"), _fr.get("ms")))
                    except Exception:
                        pass
                    _fc_note_write(None, _pth)  # SWARM_FILE_CONFLICT_V1
                    _fc_attach_warning(_res, _fc_chk, _pth)
                    return _res
                if name == "fs_edit":
                    # EDIT_ANCHOR_V1 (oh-my-pi hashline parity): optional hash-anchored edits
                    if (args.get("anchors") is not None) or args.get("line_hash") or args.get("old_hash"):
                        try:
                            import gama_edit_anchor as _EA
                            _ops = args.get("anchors") if isinstance(args.get("anchors"), list) else None
                            if _ops is None:
                                _ln = int(args.get("line") or 0)
                                _lh = str(args.get("line_hash") or args.get("old_hash") or "")
                                _rw = args.get("replace_with")
                                if _rw is None:
                                    _rw = args.get("new")
                                if _rw is None:
                                    _rw = args.get("new_string")
                                _ops = [{"line": _ln, "hash": _lh, "replace_with": _rw}]
                            if not _pth or not os.path.isfile(_pth):
                                return {"ok": False, "err": "anchored edit: file not found"}
                            _wa = _EA.write_anchored(_pth, _ops, dry_run=False)
                            if not _wa.get("ok"):
                                return {"ok": False, "gate": "EDIT_ANCHOR", "code": _wa.get("code"),
                                        "err": _wa.get("err"), "applied": _wa.get("applied")}
                            return {"ok": True, "path": _pth, "anchor": "hashlined",
                                    "applied": _wa.get("applied"), "removed": _wa.get("removed"),
                                    "bytes": len(str(_wa.get("text") or "").encode("utf-8", "replace"))}
                        except Exception as _eae:
                            return {"ok": False, "err": "edit_anchor: %s" % str(_eae)[:160]}
                    # FS_EDIT_ALIAS_V1: prihvati old/new i old_string/new_string/old_text/new_text
                    # FS_EDIT_WORKDIR_GUARD_V1 (2026-12-05): nikad ne pisi u venv/site-packages.
                    # Proof: the agent wrote to /tmp/swebench/venv/astropy.../site-packages/_pytest/...
                    try:
                        _ap = os.path.abspath(str(args.get("path") or args.get("file") or ""))
                        if ("/site-packages/" in _ap or "/venv/" in _ap and "/swebench/work/" not in _ap):
                            _wd_guess = ""
                            try:
                                _wd_guess = _repo_from_text(str(_cur_user() or "")) or ""
                            except Exception:
                                pass
                            return {"ok": False, "gate": "venv_write_blocked",
                                    "err": "DO NOT write to venv/site-packages (%s). Work ONLY in the working copy%s."
                                           % (_ap[-60:], (": " + _wd_guess) if _wd_guess else "")}
                    except Exception:
                        pass
                    _old = str(args.get("old") or args.get("old_string") or args.get("old_text") or args.get("search") or "")
                    _new = str(args.get("new") or args.get("new_string") or args.get("new_text") or args.get("replace") or "")
                    if not _old:
                        return {"ok": False, "err": "no old text"}
                    try:
                        import gama_edit_quality as _GEQ
                        _noop = _GEQ.check_noop(_old, _new)
                        if not _noop.get("ok"):
                            return {"ok": False, "gate": _noop.get("gate"), "err": _noop.get("err")}
                    except Exception:
                        if _old == _new:
                            return {"ok": False, "err": "old and new are identical (no change)"}
                    # FS_EDIT_BYTES_V1 (2026-11-30, bug hunt): CRLF i ne-UTF8 bajtovi se cuvaju.
                    try:
                        _raw = open(_pth, "rb").read()
                        _t = _raw.decode("utf-8", "surrogateescape")
                    except Exception:
                        _t = open(_pth, "r", encoding="utf-8", errors="replace").read()
                    # EDIT_WRITES_SOMETHING_V1 (2026-12-07, dokaz 5413: `fs_edit ok=True` u 13:56:47,
                    _before_txt = _t
                    try:
                        _t2 = _before_txt.replace(_old, _new, 1) if _old in _before_txt else _before_txt
                    except Exception:
                        _t2 = _before_txt
                    # DUP_DEF_GATE_V1 (2026-12-08, dokaz 5413: gold BRISE `ExceptionInfo.__str__`,
                    # SAME class (same indent), reject with explanation.
                    try:
                        import re as _re_d
                        _new_defs = set(_re_d.findall(r"(?m)^([ \t]+)def[ \t]+([A-Za-z_]\w*)[ \t]*\(", _t2)) if False else set()
                        # DUP_DEF_COUNT_V1: set() gubi duplikate -> broji POJAVE (Counter).
                        from collections import Counter as _Cnt
                        _pat_d = r"(?m)^([ \t]+)def[ \t]+([A-Za-z_]\w*)[ \t]*\("
                        _cb = _Cnt(_re_d.findall(_pat_d, _before_txt))
                        _ca = _Cnt(_re_d.findall(_pat_d, _t2))
                        _dups = []
                        for _pair, _n2x in _ca.items():
                            if _n2x > _cb.get(_pair, 0):
                                _dups.append(_pair[1])
                        if _dups:
                            return {"ok": False, "gate": "DUP_DEF_GATE",
                                    "err": "Adding a definition that ALREADY EXISTS in the same class: %s."
                                           "Izmijeni POSTOJECU (fs_edit na njeno tijelo ili je obrisi), "
                                           "ne dodavaj duplikat." % ", ".join(sorted(set(_dups))[:3])}
                    except Exception:
                        pass
                    # REPRO_FILE_NOT_A_FIX_V1 (2026-12-08, proof 9359: the agent's entire patch was
                    # `+++ b/_repro_9359.py` -- repro skripta umjesto popravke; zadatak nikad ne
                    try:
                        _pname = os.path.basename(str(_pth or "")).lower()
                        _is_new = not os.path.isfile(str(_pth or ""))
                        _looks_repro = any(k in _pname for k in ("repro", "reproduce", "scratch", "_dbg", "debug_"))
                        _fix_task = bool(_re.search(r"(?i)(popravi|ispravi|fix|bug|issue|gre[sš]k)", str(_get_cur_text() or "")))
                        if _is_new and _looks_repro and _fix_task:
                            return {"ok": False, "gate": "REPRO_FILE_NOT_A_FIX",
                                    "err": "New file '%s' looks like a repro/test script. The task requires a FIX"
                                           "u postojecim fajlovima repoa — izmijeni izvorni kod (fs_edit), "
                                           "ne dodaj pomocnu skriptu." % os.path.basename(str(_pth))}
                    except Exception:
                        pass
                    # EDIT_UNIQUE_OLD (2026-12-04): >1 occurrence of old without replace_all -> reject + require 3+ lines.
                    try:
                        import gama_edit_quality as _GEQ
                        _uniq = _GEQ.check_unique_old(_t, _old, bool(args.get("replace_all")))
                        if not _uniq.get("ok"):
                            return {"ok": False, "gate": _uniq.get("gate"), "err": _uniq.get("err"),
                                    "count": _uniq.get("count"), "lines": _uniq.get("lines")}
                    except Exception:
                        pass
                    _fr = _fuzzy_apply(_t, _old, _new, bool(args.get("replace_all")))
                    _recover = {}
                    if not _fr.get("ok"):
                        # APPLY_PATCH_RECOVERY_V1 (2026-12-04, Codex analiza seek_sequence):
                        # 4 nivoa strogosti (exact/trim_end/trim/normalized) rjesavaju 29% praznih
                        try:
                            import gama_apply_patch as _GAP
                            if bool(args.get("replace_all")):
                                _all = _GAP.find_block(_t, _old)
                                if _all and not _all.get("ambiguous") and _all["level"] <= 3:
                                    _t2a = _t.replace(_all["matched"], _new)
                                    _fr = {"ok": True, "text": _t2a, "level": _all["level"]}
                                    _recover = {"level": _all["level"], "how": "apply_patch_exact_only"}
                            else:
                                _rec = _GAP.apply_edit(_t, _old, _new, require_level=int(os.environ.get("GAMA_EDIT_RECOVER_MAX", "4") or 4))
                                if _rec.get("ok"):
                                    _fr = {"ok": True, "text": _rec["text"], "level": _rec["level"]}
                                    _recover = {"level": _rec["level"],
                                                "how": "apply_patch_" + _GAP.LEVEL_NAMES.get(_rec["level"], "?")}
                        except Exception as _rce:
                            _recover = {"err": str(_rce)[:100]}
                    if not _fr.get("ok"):
                        _msg = _fr.get("err") or "edit was not applied"
                        try:
                            import gama_apply_patch as _GAP2
                            _hit = _GAP2.find_block(_t, _old)
                            if _hit and _hit.get("ambiguous"):
                                _msg += " | found %d identical blocks — provide MORE CONTEXT" % _hit["ambiguous"]
                            elif _hit:
                                _msg += " | block exists (level %s) but the edit was rejected" % _GAP2.LEVEL_NAMES.get(_hit["level"], "?")
                            else:
                                _msg += " | hint: copy OLD exactly from the file (include leading indentation)"
                        except Exception:
                            pass
                        return {"ok": False, "err": _msg, "match": _fr.get("match"),
                                "score": _fr.get("score"), "candidate": _fr.get("candidate")}
                    _t2 = _fr["text"]
                    # DEAD_CODE_GATE_V1 (2026-12-07, CODEX_PATCH_ANALYSIS: 5495 the agent added
                    # helper `isbytes` a `grep -rn isbytes` = 0 poziva -> 2 testa padaju).
                    try:
                        if str(os.environ.get("GAMA_DEADCODE_GATE", "0")).strip().lower() in ("1","true","on","yes"):
                            import re as _re9
                            _newdefs = set(_re9.findall(r"(?m)^\s*def\s+([A-Za-z_]\w*)\s*\(", _t2)) - set(
                                _re9.findall(r"(?m)^\s*def\s+([A-Za-z_]\w*)\s*\(", _before_txt))
                            if _newdefs and len(_newdefs) <= 2:
                                _missing = []
                                for _nd in _newdefs:
                                    _calls = 0
                                    if _nd in _t2[_t2.find("def %s" % _nd):]:
                                        _after = _t2[_t2.find("def %s" % _nd):]
                                        _calls += len(_re9.findall(r"(?<![\w.])%s\s*\(" % _re9.escape(_nd), _after.split("\n", 1)[-1] if "\n" in _after else ""))
                                    if _calls == 0:
                                        _missing.append(_nd)
                                if _missing:
                                    return {"ok": False, "gate": "DEAD_CODE_GATE",
                                            "err": "Dodao si funkciju/e %s ali ih NIGDJE NE POZIVAS. "
                                                   "Ili ih pozovi na pravom mjestu, ili popravi postojeci kod "
                                                   "bez nove funkcije." % ", ".join(_missing[:3])}
                    except Exception:
                        pass
                    if _t2 == _before_txt:
                        return {"ok": False, "gate": "EDIT_NO_CHANGE",
                                "err": "The edit does not change the file (result is identical). Change the code differently"
                                       "ili provjeri da je OLD blok stvarno onaj koji treba."}
                    try:  # NO_MASK_GATE_V1 (2026-12-04, IBM django-12308 / Baker 2025)
                        # pytest.skip). This is a deterministic AST layer; default = warn, block on request.
                        _nm_mode = str(os.environ.get("GAMA_NO_MASK_GATE", "warn")).strip().lower()
                        if _nm_mode not in ("0", "false", "off", "no"):
                            import gama_no_mask as _GNM
                            # MISSING_IMPORT_GATE_V1 (proof 8365: re.sub without import re)
                            try:
                                import gama_missing_import as _GMI2
                                _mir = _GMI2.check(_t2, _pth, _t)
                                if not _mir.get("ok"):
                                    _mm = ", ".join(m["module"] for m in _mir["missing"])
                                    return {"ok": False, "gate": "missing_import",
                                            "err": "You use %s but it is not imported in the file — add an import or remove the call" % _mm[:80]}
                            except Exception:
                                pass
                            _nmr = _GNM.check_patch(_t, _t2, _pth)
                            if _nmr.get("n_high"):
                                _kinds = ", ".join(sorted({f["kind"] for f in _nmr["findings"] if f["severity"] == "high"}))
                                _msg = ("NO_MASK_GATE_V1: izmjena GUSI gresku umjesto da je rjesi (%s). "
                                        "To ne prolazi review. Ispravi UZROK." % _kinds)
                                if _nm_mode in ("block", "enforce", "1", "on", "yes"):
                                    return {"ok": False, "gate": "no_mask", "err": _msg,
                                            "findings": _nmr["findings"][:5]}
                                log("NO_MASK_GATE_V1: %s %s" % (_pth, _kinds))
                    except Exception as _nme:
                        log("NO_MASK_GATE_V1 skip: %s" % str(_nme)[:90])
                    try:  # APPROVE_GATE_V1
                        _need_ap2 = (_approve_sid_on(_CUR_SID_V.get())
                                     or bool((args or {}).get("require_approval")))
                        if _need_ap2:
                            if _perm_allow_or_none("fs_edit", args) is None:  # PERMISSIONS_ALLOW_V1
                                return _pending_add(_pth, _t, _t2, "fs_edit")
                    except Exception:
                        pass
                    _fc_chk = _fc_check_write(None, _pth)  # SWARM_FILE_CONFLICT_V1
                    with _FS_WRITE_LOCK:
                        try:
                            _now_txt = open(_pth, "rb").read().decode("utf-8", "surrogateescape")
                        except Exception:
                            _now_txt = None
                        if _now_txt is not None and _now_txt != _t:
                            return {"ok": False, "code": 409, "conflict": True,
                                    "err": "the file changed during the edit (concurrent write); read it again and retry"}
                        _ch = _ct_begin("fs_edit", [_pth])  # CHANGES_V1
                        try:
                            _fs_atomic_write(_pth, _t2.encode("utf-8", "surrogateescape"))  # FS_ATOMIC_WRITE_V1
                        except Exception:
                            _ct_end(_ch, False)
                            raise
                    _cman = _ct_end(_ch, True)
                    try:
                        _after_txt = open(_pth, "rb").read().decode("utf-8", "surrogateescape")
                        if _after_txt == _t:
                            return {"ok": False, "gate": "no_content_change",
                                    "err": "the edit did not change the file content (same bytes) —"
                                           "provjeri da OLD postoji TACNO kako je napisan"}
                    except Exception:
                        pass
                    _res = {"ok": True, "path": _pth, "replaced": _fr.get("replaced") or 1,
                            "change_id": (_cman or {}).get("id")}
                    try:
                        if _nmr.get("findings"):
                            _res["no_mask"] = [f["kind"] for f in _nmr["findings"]][:4]
                            if _nmr.get("n_high"):
                                _res["warn"] = ("NO_MASK_GATE: izmjena izgleda kao gasenje greske (%s). "
                                                "Ako test sada prolazi zbog ovoga, to NIJE popravka." %
                                                ", ".join(_res["no_mask"]))
                    except Exception:
                        pass
                    if _recover.get("how"):
                        _res["recovered"] = _recover
                        _res["note"] = ("OLD nije bio bajt-identican; primijenjeno na nivou '%s'. "
                                        "Sljedeci put kopiraj OLD tacno iz fajla." % _recover["how"].split("_")[-1])
                    try:  # DIFF_EVENT_V1
                        _dd = _emit_diff_event(_pth, _t, _t2)
                        if _dd:
                            _res["diff_lines"] = len(_dd.splitlines())
                    except Exception:
                        pass
                    try:
                        import gama_edit_quality as _GEQ
                        _cf = _GEQ.check_in_changed_func(_t, _old, _cur_user(), bool(args.get("replace_all")))
                        _res["edit_func"] = _cf.get("func")
                        if _cf.get("warn"):
                            _res["warn"] = _cf["warn"]
                            log("EDIT_IN_CHANGED_FUNC: %s %s" % (_pth, _cf["warn"][:160]), "warn")
                        try:
                            _eq_st = _eq_attempts_state(_CUR_SID_V.get() or "default")
                            _eq_st.append({"path": _pth, "test_outcome": _eq_test_outcome(_CUR_SID_V.get() or "default")})
                            if len(_eq_st) > 50:
                                del _eq_st[:-50]
                        except Exception:
                            pass
                    except Exception:
                        pass
                    if _profile_code():  # POST_WRITE_HINT_V1
                        _res["hint"] = ("Izmjena upisana. NE citaj ponovo isti fajl; odmah pokreni test_run, "
                                        "pa ispravi fs_edit ako padne.")
                    if _fr.get("match") != "exact":
                        _res["match"] = _fr.get("match")
                        _res["score"] = _fr.get("score")
                        _res["line"] = _fr.get("line")
                    try:
                        _fr = _fmt_after_write(_pth)  # FORMAT_ON_EDIT_V1
                        if _fr is not None:
                            _res["format"] = _fr
                            log("FORMAT_ON_EDIT_V1: %s formatter=%s changed=%s ms=%s" % (
                                _pth, _fr.get("formatter"), _fr.get("changed"), _fr.get("ms")))
                    except Exception:
                        pass
                    _fc_note_write(None, _pth)  # SWARM_FILE_CONFLICT_V1
                    _fc_attach_warning(_res, _fc_chk, _pth)
                    return _res
                if name == "fs_grep":
                    _pat = str(args.get("pattern") or "")
                    _root = _pth or _cwd_effective()
                    _inc = str(args.get("include") or "*")
                    _hits = []; _arp = os.path.abspath(_root); _fok = lambda _hp: bool(_hp) and ((os.path.abspath(str(_hp)) == _arp) if os.path.isfile(_arp) else (os.path.abspath(str(_hp)) == _arp or os.path.abspath(str(_hp)).startswith(_arp.rstrip(os.sep) + os.sep))) and (_fsf.fnmatch(str(_hp).replace("\\", "/").rsplit("/", 1)[-1], _inc) if (_inc and _inc != "*") else True) and (("bak" in (_inc or "").lower()) or (".bak" not in str(_hp).replace("\\", "/").rsplit("/", 1)[-1] and "/archive/" not in str(_hp).replace("\\", "/")))  # FS_GREP_FILTER_V1
                    _fts_hits = []
                    if _pat and "'" not in _pat and not _re.search(r'[\\^$.*+?(){}[\]|]', _pat):
                        try:
                            import gama_fts as _GFT
                            _fq = '"' + _pat.replace('"', '""') + '"'
                            for _fr in _GFT.search(_fq, limit=300, full=True):
                                (_fts_hits.append("%s:%s:%s" % (_fr.get("path", ""), _fr.get("line", ""), (_fr.get("content") or "").rstrip())) if _fok(_fr.get("path", "")) else None)  # FS_GREP_FILTER_V1
                        except Exception:
                            _fts_hits = []
                    if _fts_hits:
                        return {"ok": True, "count": len(_fts_hits), "hits": _fts_hits, "via": "fts", "truncated": len(_fts_hits) >= 300}
                    # GREP_RG_V1: native ripgrep (3-6x brzi od Python os.walk petlje).
                    try:
                        import subprocess as _spg
                        _argv = ["rg", "-n", "--no-heading", "--color", "never"]
                        if _inc and _inc != "*":
                            _argv += ["-g", _inc]
                        _argv += ["--", _pat, _root]
                        _p = _spg.run(_argv, capture_output=True, text=True, timeout=30)
                        if _p.returncode in (0, 1):
                            for _ln in (_p.stdout or "").splitlines()[:300]:
                                (_hits.append(_ln[:600]) if _fok(_ln.split(":", 2)[0]) else None)  # FS_GREP_FILTER_V1
                        else:
                            _hits = []
                    except Exception:
                        _hits = []
                    if _hits:
                        return {"ok": True, "count": len(_hits), "hits": _hits, "via": "rg", "truncated": len(_hits) >= 300}
                    _rx = _re.compile(_pat)
                    _files = [_root] if os.path.isfile(_root) else None
                    _trunc_g = False
                    _start_g = time.monotonic()
                    if _files is None:
                        _files = []
                        for _dp, _dn, _fn2 in os.walk(_root):
                            _dn[:] = [d for d in _dn if d not in (".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "out")]
                            if time.monotonic() - _start_g > 3:
                                _trunc_g = True; break
                            for _f3 in _fn2:
                                if _fsf.fnmatch(_f3, _inc) and _fok(os.path.join(_dp, _f3)):  # FS_GREP_FILTER_V1
                                    _files.append(os.path.join(_dp, _f3))
                                    if len(_files) >= 4000:
                                        _trunc_g = True; break
                            if _trunc_g: break
                    for _fp2 in _files[:4000]:
                        try:
                            with open(_fp2, "r", encoding="utf-8", errors="ignore") as _ff2:
                                for _i2, _ln2 in enumerate(_ff2, 1):
                                    if _rx.search(_ln2):
                                        _hits.append("%s:%d:%s" % (_fp2, _i2, _ln2.rstrip()[:300]))
                                        if len(_hits) >= 300:
                                            break
                        except Exception:
                            continue
                        if len(_hits) >= 300:
                            break
                    return {"ok": True, "count": len(_hits), "hits": _hits, "truncated": _trunc_g or len(_hits) >= 300}
                if name == "fs_move":
                    _src = str(args.get("src") or args.get("from") or args.get("path") or "").strip()
                    _dst = str(args.get("dst") or args.get("to") or args.get("dest") or "").strip()
                    if not _src or not _dst:
                        return {"ok": False, "err": "fs_move: trazi src i dst"}
                    _s_ok = _fs_ok(_src if os.path.isabs(_src) else os.path.join(_cwd_effective(), _src))
                    _d_ok = _fs_ok(_dst if os.path.isabs(_dst) else os.path.join(_cwd_effective(), _dst), create=True)
                    if not _s_ok or not _d_ok:
                        return {"ok": False, "code": 403, "err": "fs_move: path not allowed"}
                    if not os.path.exists(_s_ok):
                        return {"ok": False, "err": "fs_move: source does not exist: %s" % _s_ok}
                    import shutil as _sh
                    if os.path.isdir(_d_ok) and not os.path.exists(os.path.join(_d_ok, os.path.basename(_s_ok))):
                        _d_ok = os.path.join(_d_ok, os.path.basename(_s_ok))
                    _sh.move(_s_ok, _d_ok)
                    return {"ok": True, "from": _s_ok, "to": _d_ok}
                if name == "fs_copy":
                    _src = str(args.get("src") or args.get("from") or args.get("path") or "").strip()
                    _dst = str(args.get("dst") or args.get("to") or args.get("dest") or "").strip()
                    if not _src or not _dst:
                        return {"ok": False, "err": "fs_copy: trazi src i dst"}
                    _s_ok = _fs_ok(_src if os.path.isabs(_src) else os.path.join(_cwd_effective(), _src))
                    _d_ok = _fs_ok(_dst if os.path.isabs(_dst) else os.path.join(_cwd_effective(), _dst), create=True)
                    if not _s_ok or not _d_ok:
                        return {"ok": False, "code": 403, "err": "fs_copy: path not allowed"}
                    if not os.path.exists(_s_ok):
                        return {"ok": False, "err": "fs_copy: source does not exist: %s" % _s_ok}
                    # FS_COPY_GUARD_V1 (2026-12-01): odbij kopiju u vlastiti podfolder (beskonacna
                    # rekurzija/punjenje diska) i ogroman izvor (>512 MB).
                    _rs = os.path.realpath(_s_ok)
                    _rd = os.path.realpath(_d_ok)
                    if _rd == _rs or _rd.startswith(_rs.rstrip("/") + "/"):
                        return {"ok": False, "err": "fs_copy: destination is inside source (recursion)"}
                    _cap = int(os.environ.get("GAMA_FS_COPY_MAX_MB", "512")) * 1024 * 1024
                    _tot = 0
                    try:
                        if os.path.isdir(_rs):
                            for _dd, _dds, _ffs in os.walk(_rs):
                                _dds[:] = [_x for _x in _dds if _x not in ("node_modules", ".git", "__pycache__", ".venv")]
                                for _fz in _ffs:
                                    _tot += os.path.getsize(os.path.join(_dd, _fz))
                                    if _tot > _cap:
                                        break
                                if _tot > _cap:
                                    break
                        else:
                            _tot = os.path.getsize(_rs)
                    except Exception:
                        _tot = 0
                    if _tot > _cap:
                        return {"ok": False, "err": "fs_copy: source is too large (%d MB > %d MB)"
                                                   % (_tot // (1024 * 1024), _cap // (1024 * 1024))}
                    import shutil as _sh
                    if os.path.isdir(_s_ok):
                        _sh.copytree(_s_ok, _d_ok, dirs_exist_ok=True)
                    else:
                        if os.path.isdir(_d_ok):
                            _d_ok = os.path.join(_d_ok, os.path.basename(_s_ok))
                        _sh.copy2(_s_ok, _d_ok)
                    return {"ok": True, "from": _s_ok, "to": _d_ok}
                if name == "fs_delete":
                    _p = str(args.get("path") or args.get("file") or "").strip()
                    if not _p:
                        return {"ok": False, "err": "fs_delete: trazi path"}
                    _p_ok = _fs_ok(_p if os.path.isabs(_p) else os.path.join(_cwd_effective(), _p))
                    if not _p_ok:
                        return {"ok": False, "code": 403, "err": "fs_delete: path not allowed"}
                    if not os.path.exists(_p_ok):
                        return {"ok": True, "deleted": False, "path": _p_ok, "note": "does not exist"}
                    import shutil as _sh
                    if os.path.isdir(_p_ok):
                        if not (args.get("recursive") and args.get("confirm")):
                            return {"ok": False, "gated": True,
                                    "err": "fs_delete: folder trazi recursive=true i confirm=true"}
                        _sh.rmtree(_p_ok)
                    else:
                        os.remove(_p_ok)
                    return {"ok": True, "deleted": True, "path": _p_ok,
                            "verified": not os.path.exists(_p_ok)}
                if name == "fs_glob":
                    _pat2 = str(args.get("pattern") or "*")
                    _root2 = _pth or _cwd_effective()
                    _start2 = time.monotonic()
                    _out2 = []
                    _trunc2 = False
                    if "**" in _pat2:
                        _base_pat = _pat2.rsplit("/", 1)[-1] or "*"
                        for _dp2, _dn2, _fn2 in os.walk(_root2):
                            _dn2[:] = [d for d in _dn2 if d not in (".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "out", "lsp")]
                            if time.monotonic() - _start2 > 3:
                                _trunc2 = True; break
                            for _f2 in _fn2:
                                if _fsf.fnmatch(_f2, _base_pat):
                                    _out2.append(os.path.join(_dp2, _f2))
                                    if len(_out2) >= 500:
                                        _trunc2 = True; break
                            if _trunc2: break
                    else:
                        for _f2 in _fsg.iglob(os.path.join(_root2, _pat2), recursive=False):
                            if time.monotonic() - _start2 > 3:
                                _trunc2 = True; break
                            _out2.append(_f2)
                            if len(_out2) >= 500:
                                _trunc2 = True; break
                    _root_real_g = os.path.realpath(_root2)
                    _clean_g = []
                    for _fp_g in _out2:
                        try:
                            _rfp_g = os.path.realpath(_fp_g)
                            if (_rfp_g == _root_real_g or _rfp_g.startswith(_root_real_g + os.sep)) and _fs_ok(_fp_g):
                                _clean_g.append(_fp_g)
                        except Exception:
                            pass
                    return {"ok": True, "count": len(_clean_g), "files": _clean_g, "truncated": _trunc2}
            except Exception as _fse:
                return {"ok": False, "err": "fs %s: %s" % (name, str(_fse)[:200])}
        if name == "git":  # GIT_TOOL_V1
            return _git_tool(args)
        if name == "test_run":  # NATIVE_TOOLS_1_V1
            try:  # TEST_INTEGRITY_V1: tests must not be changed in order to "pass"
                _tic = _test_integrity_check(_cur_sid_any(), (args or {}).get("cwd"))
                if _tic.get("tampered"):
                    log("TEST_INTEGRITY_V1: izmijenjeni testovi: %s" % ", ".join(
                        os.path.basename(x) for x in _tic["tampered"][:4]), "warn")
            except Exception as _tic_e:
                log("TEST_INTEGRITY_V1 skip: %s" % str(_tic_e)[:80], "warn")
            _tr = _nt_test_run(args)
            try:  # TEST_RUN_LOG_V1 + TEST_RESULT_HINT_V1 (2026-10-24): observability + manje suvisnih test petlji
                _tr_cmd = str(_tr.get("cmd") or "")
                _tr_out = str(_tr.get("out") or _tr.get("err") or "")
                log("TEST_RUN_V1 cmd=%s ok=%s rc=%s ms=%s tests_ran=%s out=%s" % (
                    _tr_cmd[:160], bool(_tr.get("ok")), _tr.get("rc"), _tr.get("ms"),
                    bool(_tr.get("tests_ran")), _tr_out.replace("\n", " | ")[:300]))
                if _profile_code():
                    if _tr.get("ok") and _tr.get("tests_ran"):
                        _tr["hint"] = ("TEST SUITE PASSED (rc=0). Verifikacija je zadovoljena — NE pisi dodatne "
                                       "testove/skripte; zavrsi kratkim izvjestajem (fajl, komanda, rc).")
                    elif _tr.get("ok"):
                        _tr["hint"] = ("Compile/build OK. Ako zadatak ima semanticka pravila, provjeri ih sada "
                                       "(test_run sa svojim kratkim testom ili dev_run); ako je sve pokriveno, zavrsi.")
                    else:
                        _tr["hint"] = ("Test pao: procitaj 'out' i ispravi TACAN uzrok; ne ponavljaj istu komandu "
                                       "bez stvarne izmjene fajla.")
            except Exception:
                pass
            return _tr
        if name == "farm":  # FARM_TOOL_V1
            return _farm(args)
        if name == "worktree":
            return _nt_worktree(args)
        if name == "pdf_read":
            return _nt_pdf_read(args)
        if name == "xlsx_read":
            return _nt_xlsx_read(args)
        if name == "inspect_file":
            return _inspect_file(args)
        if name == "image_op":
            return _nt_image_op(args)
        if name == "apply_patch":
            return _nt_apply_patch(args)
        if name == "autofix":  # AUTOFIX_LOOP_V1
            return _nt_autofix(args)
        if name == "process":  # NATIVE_TOOLS_2_V1
            return _nt_process(args)
        if name == "todo_write":
            return _nt_todo_write(args)
        if name == "summarize_paths":
            return _nt_summarize_paths(args)
        if name == "chart":
            return _nt_chart(args)
        if name == "office_edit":
            return _nt_office_edit(args)
        if name == "session_recall":
            return _nt_session_recall(args)
        if name == "ask_user":  # NATIVE_TOOLS_3_V1
            return _nt3_ask_user(args)
        if name == "code_mode":
            return _nt3_code_mode(args)
        if name == "schedule":
            _sch = _nt3_schedule(args)
            try:
                if str((args or {}).get("action") or "") == "list" and isinstance(_sch, dict):
                    _jobs = _sch.get("jobs") or []
                    _sch = dict(_sch)
                    _sch["jobs"] = [{"name": j.get("name") or j.get("id"), "at": j.get("at"),
                                     "next_ts": j.get("next_ts"), "every_s": j.get("every_s"),
                                     "status": j.get("status")} for j in _jobs[:25]]
                    _sch["jobs_total"] = len(_jobs)
            except Exception:
                pass
            return _sch
        if name == "board":
            return _nt3_board(args)
        if name == "pdf_ops":
            return _nt3_pdf_ops(args)
        if name == "structured_output":  # NATIVE_TOOLS_4_V1
            return _nt4_structured_output(args)
        if name == "session_send":
            return _nt4_session_send(args)
        if name == "mcp_admin":
            return _nt4_mcp_admin(args)
        if name == "hc_computer_bg":
            return _nt4_hc_bg(args)
        if name == "br_vault":
            return _nt4_vault(args)
        if name == "pptx_create":  # NATIVE_TOOLS_5_V1
            return _nt5_pptx_create(args)
        if name == "docx_template":
            return _nt5_docx_template(args)
        if name == "email_search":
            return _nt5_email_search(args)
        if name == "hc_mobile":
            return _nt5_hc_mobile(args)
        if name == "sql_write":
            return _nt5_sql_write(args)
        if name == "pdf_forms":  # NATIVE_TOOLS_6_V1
            return _nt6_pdf_forms(args)
        if name == "calendar":
            return _nt6_calendar(args)
        if name == "contacts":
            return _nt6_contacts(args)
        if name == "rss_news":
            return _nt6_rss(args)
        if name == "sql_schema":
            return _nt6_sql_schema(args)
        if name == "image_gen":
            return _nt6_image_gen(args)
        if name == "dev_run":  # NATIVE_TOOLS_7_V1
            return _nt7_dev_run(args)
        if name == "plan_mode":  # PLAN_MODE_V2: tool-driven plan/act mode
            return _plan_mode_tool(harness, args)
        if name == "plan":
            return _nt7_plan(args)
        if name == "exit_plan":  # EXIT_PLAN_V1
            return _exit_plan(args)
        if name == "context_compact":
            return _nt7_context_compact(args)
        if name == "diagnostics_run":
            return _nt7_diagnostics(args)
        if name == "lsp_symbols":  # LSP_TOOLS_V1
            return _lsp_symbols(args)
        if name == "lsp_definition":
            return _lsp_definition(args)
        if name == "lsp_references":
            return _lsp_references(args)
        if name == "lsp_overview":
            return _lsp_overview(args)
        if name == "lsp_rename":  # CORE_C_V1 (write, gated, svi jezici)
            return _lsp_rename(args)
        if name == "lsp_hover":  # CORE_C_V1
            return _lsp_hover(args)
        if name == "lsp_servers":  # CORE_C_V1
            return _lsp_servers(args)
        if name == "vision":  # VISION_FILE_TOOL_V1
            _path = args.get("path") or args.get("image") or args.get("file") or ""
            _prompt = args.get("prompt") or args.get("q") or "Opisi detaljno sta vidis na ovoj slici na bosanskom jeziku."
            _b64 = args.get("b64") or ""
            if (not _b64) and (not _path) and args.get("host"):
                _hn = _canon_node_name(str(args.get("host")))
                _b64 = _hc_small_shot_b64(_hn, int(args.get("w") or 1280), int(args.get("q") or 70))
                if not _b64:
                    return {"ok": False, "err": "vision: no screenshot from %s" % _hn}
            if not _b64 and _path and os.path.exists(_path) and _fs_ok(_path):
                import base64 as _b64mod
                try:
                    with open(_path, "rb") as _imgf:
                        _b64 = _b64mod.b64encode(_imgf.read()).decode("ascii")
                except Exception as _e:
                    return {"ok": False, "err": "file read error: %s" % _e}
            if not _b64:
                return {"ok": False, "err": "no image or file does not exist: %s" % _path}
            _b64 = _shrink_b64(_b64)
            _local_only = str(os.environ.get("GAMA_VISION_LOCAL_ONLY", "")).strip().lower() in ("1", "true", "on", "yes")
            _cloud_first = str(os.environ.get("GAMA_VISION_CLOUD_FIRST", "")).strip().lower() in ("1", "true", "on", "yes")
            v = {} if (_local_only or not _cloud_first) else (vision_ask(_prompt, _b64, skip_gemini=False) or {})
            if not (v.get("ok") and _vision_text(v)):
                v = _vision_local_vl(_prompt, _b64) or {}
            if not (v.get("ok") and _vision_text(v)) or len(str(_vision_text(v) or "")) < 40:
                _vo = _vision_ollama(_prompt, _b64)
                if _vo and _vision_text(_vo):
                    v = _vo
            if not (v.get("ok") and _vision_text(v)):
                v = _vision_vast(_prompt, _b64, timeout=60) or vision_ask(_prompt, _b64, skip_gemini=True)
            _vtxt = _vision_text(v)
            try:
                _struct = bool(_re.match(r"^\s*[\[{]", str(_vtxt or ""))) or ("bbox_2d" in str(_vtxt or "")) or ("\"tool\"" in str(_vtxt or ""))
                if (not _vtxt) or _struct or len(str(_vtxt)) < 40:
                    _otxt = ""
                    if _path and os.path.isfile(str(_path)):
                        _oo = ocr_image(args.get("b64") or "", "bos+eng", 11)
                        if not _oo.get("ok"):
                            import base64 as _b64v
                            try:
                                with open(str(_path), "rb") as _vf:
                                    _ob = _b64v.b64encode(_vf.read()).decode("ascii")
                                _oo = ocr_image(_ob, "bos+eng", 11)
                            except Exception:
                                _oo = {}
                        _otxt = str((_oo or {}).get("text") or "").strip()
                    _lbl = ""
                    if _vtxt:
                        _mj = _re.search(r'"label"\s*:\s*"([^"]{3,200})"', str(_vtxt))
                        if _mj:
                            _lbl = _mj.group(1)
                    _parts = []
                    if _lbl:
                        _parts.append("Detektovano: %s." % _lbl)
                    if _otxt:
                        _parts.append("Tekst na ekranu: %s" % _re.sub(r"\s+", " ", _otxt)[:500])
                    if _otxt and _parts:
                        return {"ok": True, "description": " ".join(_parts), "via": "local-vl+ocr",
                                "ocr_chars": len(_otxt)}
            except Exception:
                pass
            try:
                if (not _vtxt) or _re.match(r"^\s*[\[{]", str(_vtxt or "")) or ("bbox" in str(_vtxt or "")) or len(str(_vtxt or "")) < 40:
                    _v2 = _vision_vast(_prompt, _b64, timeout=60) or vision_ask(_prompt, _b64, skip_gemini=False)
                    _t2 = _vision_text(_v2)
                    if _v2.get("ok") and _t2 and len(str(_t2)) > 20:
                        return {"ok": True, "description": _t2, "via": _v2.get("via") or "cluster_api"}
            except Exception:
                pass
            if v.get("ok") and _vtxt:
                try:
                    _wt = str(_vtxt)
                    if _re.match(r"^\s*[\[{]", _wt) or "bbox" in _wt:
                        _ml = _re.search(r'"label"\s*:\s*"([^"]{2,200})"', _wt)
                        _lab = _ml.group(1) if _ml else ""
                        _ot2 = ""
                        if _path and os.path.isfile(str(_path)):
                            import base64 as _b64v2
                            with open(str(_path), "rb") as _vf2:
                                _ot2 = ocr_image(_b64v2.b64encode(_vf2.read()).decode("ascii"), "bos+eng", 11).get("text") or ""
                        _desc = ("Na ekranu: %s" % _lab) if _lab else "Na slici je element interfejsa."
                        if _ot2:
                            _desc += " Tekst: " + _re.sub(r"\s+", " ", _ot2)[:300]
                        return {"ok": True, "description": _desc, "via": (v.get("via") or "local-vl") + "+label"}
                except Exception:
                    pass
                try:
                    log("VISION_OUT_V1 %s" % _vision_sanitize(_vtxt)[:80])
                except Exception:
                    pass
                return {"ok": True, "description": _vision_sanitize(_vtxt), "via": v.get("via")}
            return {"ok": False, "err": "vision empty or error", "detail": v.get("err")}
        if name == "see":
            res = None
            _sn = _canon_node_name(str(args.get("host") or args.get("node") or "localnode"))
            if not _is_local_target(_sn):
                b64 = _hc_small_shot_b64(_sn, int(args.get("w") or 1280), int(args.get("q") or 70))
            else:
                reg = _region_str(args.get("region"))
                res = hc("shot_region%s" % reg) if reg else hc("screenshot_b64")
                b64 = _extract_b64(res) or _extract_b64(hc("screenshot_b64"))
            if not b64:
                return {"ok": False, "err": "no snapshot", "hc": res}
            b64 = _shrink_b64(b64)
            _lk = str(os.environ.get("GAMA_VISION_LOCAL_ONLY", "")).strip().lower() in ("1", "true", "on", "yes")
            v = {} if _lk else (vision_ask("Kratko opisi sta je na ekranu (1-3 recenice).", b64, skip_gemini=False) or {})
            if not (v.get("ok") and _vision_text(v)):
                v = _vision_vast("Kratko opisi sta je na ekranu (1-3 recenice).", b64, timeout=60) or vision_ask("Kratko opisi sta je na ekranu (1-3 recenice).", b64, skip_gemini=True)
            _vtxt = _vision_text(v)
            if v.get("ok") and _vtxt:
                return {"ok": True, "description": _vision_sanitize(_vtxt)}
            return {"ok": False, "err": "vision empty or error", "detail": v.get("err")}
        if name == "ocr_text":
            _img = args.get("image") or args.get("path") or args.get("file")
            if _img and os.path.isfile(str(_img)) and _is_pdf_file(str(_img)):
                return ocr_pdf_router(str(_img), args.get("lang") or "bos+eng",
                                      int(args.get("psm") or 11),
                                      int(args.get("max_pages") or 5))
            if _img:
                _t0 = time.time()
                _o = ocr_image(_img, args.get("lang") or "bos+eng", int(args.get("psm") or 11))
                _ocr_ms = int((time.time() - _t0) * 1000)
                if _o.get("ok") and str(_o.get("text") or "").strip():
                    _sus, _q = False, {}
                    try:
                        import gama_ocr_router as _OR
                        _ispath = os.path.isfile(str(_img))
                        _q = _OR.quality(str(_img) if _ispath else None,
                                         None if _ispath else str(_img),
                                         lang=args.get("lang") or "bos+eng")
                        _sus = bool(_q.get("suspicious"))
                    except Exception:
                        _sus, _q = False, {}
                    if _sus:
                        try:
                            import base64 as _b64o
                            if os.path.isfile(str(_img)):
                                with open(str(_img), "rb") as _fh:
                                    _b64f2 = _b64o.b64encode(_fh.read()).decode()
                            else:
                                _b64f2 = str(_img)
                            _t1 = time.time()
                            _v = vision_ask("Prepiši sav vidljivi tekst sa slike, bez komentara.", _shrink_b64(_b64f2))
                            _vlm_ms = int((time.time() - _t1) * 1000)
                            _vt = _vision_text(_v)
                            if _v.get("ok") and _vt:
                                try:
                                    _OR.note("fallback", _ocr_ms, _vlm_ms, _q.get("conf"))
                                except Exception:
                                    pass
                                return {"ok": True, "text": _vt, "via": "ocr_lowconf_vision",
                                        "ocr_text": str(_o.get("text"))[:3000],
                                        "ocr_conf": _q.get("conf"), "ocr_reason": _q.get("reason"),
                                        "say": "Tekst sa slike (VLM fallback):\n" + _vt[:3000]}
                        except Exception:
                            pass
                    try:
                        _OR.note("vlm_fail" if _sus else "ocr", _ocr_ms, 0, _q.get("conf"))
                    except Exception:
                        pass
                    _o["say"] = "Tekst sa slike:\n" + str(_o.get("text"))[:3000]
                    return _o
                _b64f = ""
                try:
                    import base64 as _b64o
                    if os.path.isfile(str(_img)):
                        with open(str(_img), "rb") as _fh:
                            _b64f = _b64o.b64encode(_fh.read()).decode()
                    else:
                        _b64f = str(_img)
                except Exception:
                    _b64f = ""
                if _b64f:
                    _v = vision_ask("Prepiši sav vidljivi tekst sa slike, bez komentara.", _shrink_b64(_b64f))
                    _vt = _vision_text(_v)
                    if _v.get("ok") and _vt:
                        return {"ok": True, "text": _vt, "via": "vision_fallback"}
                return {"ok": False, "err": "OCR/vision empty or error", "detail": _o.get("err")}
            res = hc("ocr")
            if isinstance(res, dict) and res.get("ok") and (res.get("text") or res.get("raw") or res.get("items")):
                return res
            reg = _region_str(args.get("region"))
            b64 = _extract_b64(hc("shot_region%s" % reg) if reg else hc("screenshot_b64")) or _extract_b64(hc("screenshot_b64"))
            if not b64:
                return {"ok": False, "err": "no snapshot"}
            b64 = _shrink_b64(b64)
            v = vision_ask("Prepiši sav vidljivi tekst sa ekrana, bez komentara.", b64)
            _vtxt = _vision_text(v)
            if v.get("ok") and _vtxt:
                return {"ok": True, "text": _vtxt}
            return {"ok": False, "err": "OCR/vision empty or error", "detail": v.get("err")}
        if name == "click_target":
            try:
                import gama_click_target as _CT
                return _CT.run(str(args.get("machine") or ""), str(args.get("target") or ""),
                               bool(args.get("confirm")), bool(args.get("allow_workstation")))
            except Exception as _e:
                return {"ok": False, "err": "click_target: %s" % str(_e)[:160]}
        if name == "run_program":
            _srp = _self_restart_block(str(args.get("prog") or ""))  # SELF_RESTART_GUARD_V1
            if _srp:
                return {"ok": False, "blocked": "self_restart", "err": _srp}
            _p, _e = _hc_guard_prog(args.get("prog", ""))
            if _e:
                return _e
            return hc("run %s" % _p)
        if name in ("shell", "bash", "sh", "exec", "run"):
            _sw = _shell_write_parse(str((args or {}).get("cmd") or (args or {}).get("command") or ""))
            if _sw:
                try:
                    log("SHELL_WRITE_REDIRECT_V1: %s -> fs_write" % os.path.basename(_sw[0]))
                except Exception:
                    pass
                return _shell_write_do(_sw[0], _sw[1], _CUR_SID_V.get() or "")
        if name in ("shell", "bash", "sh", "exec"):   # SHELL_LOCAL_V1: native na hostu harnessa (ne MCP/HC)
            return _local_shell(str(args.get("cmd") or args.get("command") or args.get("script") or ""),
                                timeout=float(args.get("timeout") or 180),
                                cwd=(args.get("cwd") or args.get("workdir")))
        if name == "list_apps":
            return hc("apps")
        if name == "find_app":
            _n = (args.get("name") or args.get("q") or "").strip()
            _n, _e = _hc_guard_text(_n, maxlen=120)
            if _e:
                return _e
            _fa = hc("findapp %s" % _n)
            if isinstance(_fa, dict) and _fa.get("ok"):
                return _fa
            try:
                _ap = hc("apps")
                _lst = _ap.get("apps") if isinstance(_ap, dict) else []
                _hits = [x for x in (_lst or []) if _n.lower() in str(x).lower()] if _n else []
                if _hits:
                    return {"ok": True, "name": _n, "matches": _hits[:10], "via": "apps"}
            except Exception:
                pass
            return _fa
        if name == "screenshot":
            return hc("screenshot_b64")
        if name == "formfill":  # FORMFILL_BROKER_V1
            import requests as _rq
            _a = str((args or {}).get("action") or "health").strip().lower()
            _base = "http://127.0.0.1:8030"
            _get = {"health": "/health", "snapshot": "/snapshot", "egress": "/egress"}
            _post = {"open": "/open", "fill": "/fill", "click": "/click", "verify": "/verify",
                     "close": "/close", "upload": "/upload", "otp": "/otp"}
            try:
                if _a in _get:
                    _r = _rq.get(_base + _get[_a], timeout=90)
                elif _a in _post:
                    _body = {k: v for k, v in (args or {}).items() if k != "action" and v is not None}
                    _r = _rq.post(_base + _post[_a], json=_body, timeout=120)
                else:
                    return {"ok": False, "err": "unknown formfill action: %s" % _a}
                try:
                    _j = _r.json()
                except Exception:
                    _j = {"raw": _r.text[:500]}
                if isinstance(_j, dict):
                    _j.setdefault("ok", _r.ok)
                return _j if isinstance(_j, dict) else {"ok": _r.ok, "result": _j}
            except Exception as _e:
                return {"ok": False, "err": "formfill broker: %s" % str(_e)[:200]}
        if name == "web":  # WEB_CDP_V1
            try:
                _req = {k: v for k, v in (args or {}).items() if v not in (None, "")}
                _pr = subprocess.run([sys.executable, _cdp_script(), json.dumps(_req, ensure_ascii=False), "--inline"],
                                     capture_output=True, text=True, timeout=int((args or {}).get("timeout") or 120))
                _out = (_pr.stdout or "").strip()
                if not _out:
                    return {"ok": False, "err": "web: empty output", "stderr": (_pr.stderr or "")[-200:]}
                return json.loads(_out)
            except Exception as _e:
                return {"ok": False, "err": "web error: %s" % _e}
        if name == "hc":  # HC_TOOL_V1
            _h = (args.get("host") or args.get("machine") or args.get("node") or "").strip()
            _h = _canon_node_name(_h)
            _c = (args.get("cmd") or "").strip()
            if not _h or not _c:
                return {"ok": False, "err": "host (ili machine/node) i cmd obavezni"}
            if _is_local_target(_h):
                _wml = _re.match(r"(?i)^\s*(minimize|minimiziraj|minimize_window|maximize|maksimiziraj|maximize_window|focus|activate|aktiviraj|close|zatvori|close_window|restore|prikazi|open|otvori)\s+(.+)$", _c)
                if _wml:
                    _opl = {"minimiziraj": "minimize", "minimize_window": "minimize", "maksimiziraj": "maximize", "maximize_window": "maximize", "aktiviraj": "focus", "activate": "focus", "zatvori": "close", "close_window": "close", "prikazi": "restore", "otvori": "open"}.get(_wml.group(1).lower(), _wml.group(1).lower())
                    return _window_control(_opl, _wml.group(2).strip())
                return hc(_hc_shellify_local(_c), timeout=90)
            _fr = fleet_hc(_h, _c, timeout=120)
            try:
                if str(_c).strip().lower().startswith("apps"):
                    _fr = _hc_apps_enrich(_h, _fr)
            except Exception:
                pass
            return _fr
        if name == "ssh":
            # LOCAL_localnode_HC_V1: local targets (localnode/this/local/localhost) go to LOCAL HC, not SSH/id_sync.
            if _is_local_target(args.get("host", "")):
                r = hc("shell %s" % args.get("cmd", ""), timeout=60)
                return {"ok": bool(r.get("ok")), "host": args.get("host", ""), "via": "local-hc",
                        "stdout": r.get("out", r), "err": r.get("err", "")}
            if SSH is None:
                return {"ok": False, "err": "SSH modul nedostupan"}
            return SSH.exec(args.get("host", ""), args.get("cmd", ""), timeout=60)
        if name == "fanout":
            if SSH is None:
                return {"ok": False, "err": "SSH modul nedostupan"}
            return {"ok": True, "results": SSH.fanout(args.get("hosts") or [], args.get("cmd", ""), timeout=60)}
        if name == "hands":  # GAMA_HANDS_V1 / ALL_HANDS_V1
            if HANDS is None:
                return {"ok": False, "err": "gama_hands nedostupan"}
            return HANDS.run_tasks(args.get("tasks") or [], int(args.get("max_workers") or 16),
                                   prefer=args.get("prefer"))
        if name == "fanout_all":  # ALL_HANDS_V1
            if HANDS is None:
                return {"ok": False, "err": "gama_hands nedostupan"}
            return HANDS.fanout_all(args.get("prompt", ""), int(args.get("count") or 6),
                                    kinds=args.get("kinds"))
        if name == "fanout_smart":  # GAMA_HANDS_V1
            if HANDS is None:
                return {"ok": False, "err": "gama_hands nedostupan"}
            return HANDS.fanout_hc(args.get("cmd", ""), args.get("hosts"), int(args.get("max_workers") or 0))
        if name == "gama_ask":
            if requests is None:
                return {"ok": False, "err": "requests is not installed"}
            try:
                r = requests.post("http://127.0.0.1:7200/ask",
                                  json={"q": args.get("q", ""), "tok": str(os.environ.get("GAMA_HC_TOKEN") or CONFIG.get("hc_tok") or "")},
                                  headers={"X-Token": str(os.environ.get("GAMA_HC_TOKEN") or CONFIG.get("hc_tok") or "")}, timeout=30)
                r.raise_for_status()
                return r.json()
            except Exception as e:
                return {"ok": False, "err": "gama_ask: %s" % e}
        if name == "scroll":
            if args.get("win"):
                hc("activate %s" % args["win"])
                time.sleep(0.3)
            return hc("scroll %s" % args.get("amount", -3))
        if name == "double_click":
            return hc("double_click %s %s" % (args.get("x", 0), args.get("y", 0)))
        if name == "paste_text":
            if args.get("win"):
                hc("activate %s" % args["win"])
                time.sleep(0.3)
            return hc("paste_text %s" % args.get("text", ""))
        if name == "close_window":
            return _window_control("close", args.get("title", ""), args.get("node") or args.get("machine") or "")
        if name == "minimize_window":
            return _window_control("minimize", args.get("title", ""), args.get("node") or args.get("machine") or "")
        if name == "maximize_window":
            return _window_control("maximize", args.get("title", ""), args.get("node") or args.get("machine") or "")
        if name == "read_text":
            return hc("read_text %s" % args.get("win", ""))
        if name == "wait_app":
            return hc("wait_app %s %s" % (args.get("title", ""), args.get("seconds", 10)))
        if name == "say":
            import base64 as _b64
            txt = str(args.get("text", "")).replace("'", "''")
            ps = ("Add-Type -AssemblyName System.Speech; "
                  "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Speak('%s')" % txt)
            enc = _b64.b64encode(ps.encode("utf-16-le")).decode()
            return hc("shell powershell -NoProfile -EncodedCommand %s" % enc, timeout=90)
        if name == "multi_ask":
            return multi_ask(args.get("q", ""))
        if name == "wa_status":
            return wa_status()
        if name == "notify":
            _t=str(args.get("text") or "")
            _l=str(args.get("link") or "")
            if _l: _t += "\n"+_l
            # INBOX_V1 (F4): prag + dedup + quiet hours (nocu -> dnevni digest, ne odmah)
            try:
                import gama_inbox as _IB
                _lvl = args.get("level")
                _dec = _IB.should_send(_t, level=float(1.0 if _lvl is None else _lvl), urgent=bool(args.get("urgent")))
                if not _dec.get("send"):
                    return {"ok": True, "inbox": True, "reason": _dec.get("reason"),
                            "queued": _dec.get("reason") == "quiet_queued"}
                _ph = _dec.get("pending_hash")
            except Exception:
                _ph = None
            _wr = wa_send(CONFIG.get("wa_owner") or "", _t)
            try:  # DEDUP_AFTER_SEND_V1
                if isinstance(_wr, dict) and _wr.get("ok") and _ph:
                    _IB.mark_sent(_t, _ph)
            except Exception:
                pass
            return _wr
        if name == "inbox":
            try:
                import gama_inbox as _IB2
                return _IB2.digest(clear=bool(args.get("clear", False)))  # INBOX_NO_DESTRUCTIVE_READ_V1
            except Exception as _ie:
                return {"ok": False, "err": "inbox: %s" % str(_ie)[:120]}
        if name == "wa_send_file":
            return wa_send_file(args.get("path") or args.get("file") or args.get("fajl"), args.get("number"), args.get("caption"))
        if name == "wa_send":
            return wa_send(args.get("number") or args.get("to"), args.get("text"), sender=args.get("sender"))
        if name == "wa_read":
            return wa_read(args.get("number") or args.get("to"), int(args.get("limit") or 10))
        if name == "skill":
            if SM is None:
                return {"ok": False, "err": "skillmem nedostupan"}
            best = SM.skill_best(args.get("query", "") or args.get("q", ""), k=2)
            for it in best:
                try:
                    it["steps"] = SM.skill_body(it.get("name", ""))[:1500]
                except Exception:
                    pass
            return {"ok": bool(best), "matches": best}
        if name == "skill_load":
            return _nt8_skill_load(args)
        if name == "brain_ask":
            return brain_ask(args.get("q") or args.get("question"), (args.get("source") or "auto"))
        if name == "web_search":
            return web_search(args.get("q") or args.get("query") or args.get("q_text") or "", int(args.get("n") or 6))
        if name == "mail_draft":  # MAIL_DRAFT_V1: nacrt u out/ (.eml/.md), NIKAD SMTP
            return tool_mail_draft(args)
        if name == "mail":  # MAIL_ATT_V1
            _att = args.get("attachments") or args.get("pdf") or args.get("attachment")
            _atts = _att if isinstance(_att, list) else ([_att] if _att else [])
            _atts = [str(a) for a in _atts if a]
            _miss = [a for a in _atts if not os.path.exists(a)]
            if _miss:
                return {"ok": False, "err": "attachment does not exist: %s" % ", ".join(_miss)[:180]}
            return send_mail(args.get("to", ""), args.get("subject", ""), args.get("body", "") or "", _atts or None)
        if name == "tts":
            return tts_save(args.get("text", ""))
        if name == "expert":
            return expert(args.get("pitanje") or args.get("question") or "",
                          args.get("domena") or args.get("domain") or "",
                          args.get("persona") or "")
        if name == "image":
            _pr = args.get("prompt", "")
            if _cur_multi():
                return _local_img(_pr)
            try:
                _pi = _pollinations_image(_pr)
                if _pi.get("ok"):
                    _fp = _pi["path"]
                    return {"ok": True, "path": _fp, "file": _fp, "bytes": _pi.get("bytes"),
                            "via": "pollinations", "file_marker": "[FILE: %s]" % _fp,
                            "download": "/download?path=" + _fp,
                            "say": "Slika napravljena.\n[FILE: %s]" % _fp,
                            "trajectory": [{"tool": "image", "args": {"prompt": _pr[:80]}, "ok": True, "file": _fp}]}
                import subprocess as _spi
                _gm = None
                try:
                    _gm = _spi.run(["gama-media", "img", _pr, "--model", "pollinations", "--json"],
                                   capture_output=True, text=True, timeout=45)
                    if _gm.returncode != 0 or '"ok": true' not in (_gm.stdout or "").lower():
                        _gm = _spi.run(["gama-media", "img", _pr, "--model", "cf", "--json"],
                                       capture_output=True, text=True, timeout=60)
                except Exception:
                    _gm = None
                if _gm is not None and _gm.returncode == 0:
                    _gj = json.loads((_gm.stdout or "{}").strip().splitlines()[-1] or "{}")
                    if _gj.get("ok") and _gj.get("path") and os.path.isfile(str(_gj["path"])):
                        _fp = str(_gj["path"])
                        return {"ok": True, "path": _fp, "file": _fp, "bytes": _gj.get("bytes"),
                                "via": _gj.get("provider") or "gama-media",
                                "file_marker": "[FILE: %s]" % _fp,
                                "download": "/download?path=" + _fp,
                                "say": "Slika napravljena.\n[FILE: %s]" % _fp,
                                "trajectory": [{"tool": "image", "args": {"prompt": _pr[:80]}, "ok": True, "file": _fp}]}
            except Exception:
                pass
            try:
                load_mcp_tools()
                if "media" in _h_ctx.MCP_NAMES:
                    _mr = mcp_call("media", {"action": "gen", "params": {"prompt": _pr}})
                    _rel = ""
                    try:
                        _d = _mr if isinstance(_mr, dict) else {}
                        _rel = _d.get("file") or ((_d.get("result") or {}) if isinstance(_d.get("result"), dict) else {}).get("file") or ""
                    except Exception:
                        _rel = ""
                    if _rel:
                        _loc = _pull_remote("remote1", "workspace/" + _rel) or _pull_remote("remote1", _rel) or _pull_remote("vast", "workspace/" + _rel) or _pull_remote("vast", _rel)
                        if _loc:
                            return {"ok": True, "file": _loc, "file_marker": "[FILE: %s]" % _loc,
                                    "say": "Slika generisana.\n\n[FILE: %s]" % _loc, "download": "/download?path=" + _loc}
            except Exception:
                pass
            _ig = image_gen(_pr)
            if _ig.get("ok"):
                return _ig
            return media_image(_pr)
        if name == "video":
            _v = media_video(args.get("prompt", ""))
            if _v.get("ok") and _v.get("path"):
                _v["file"] = _v["path"]; _v["file_marker"] = "[FILE: %s]" % _v["path"]
                _v["download"] = "/download?path=" + _v["path"]
                _v["say"] = "Video napravljen.\n\n[FILE: %s]" % _v["path"]
            return _v
        if name == "qr":
            return media_qr(args.get("text", ""))
        if name == "doc":  # DOC_LOCAL_PREFER_V1: MCP 'doc' (remote1) does not make tables -> use our rich builder
            return make_doc(args.get("kind") or "docx", args.get("title"), args.get("paras"),
                            args.get("cols"), args.get("rows"), args.get("spec"), args.get("table"))
        if name == "make_doc":
            return make_doc(args.get("kind") or "docx", args.get("title"), args.get("paras"),
                            args.get("cols"), args.get("rows"), args.get("spec"), args.get("table"))
        if name == "ocr":
            _oimg = args.get("image") or args.get("path") or args.get("file") or ""
            if _oimg and os.path.isfile(str(_oimg)):
                import base64 as _b64o
                try:
                    with open(str(_oimg), "rb") as _of:
                        _oimg = _b64o.b64encode(_of.read()).decode("ascii")
                except Exception:
                    _oimg = ""
            _o = ocr_image(_oimg, args.get("lang") or "bos+eng", int(args.get("psm") or 11))
            if _o.get("ok") and _o.get("text"):
                _o["say"] = "Tekst sa slike:\n" + str(_o.get("text"))[:1500]
            return _o
        if name == "list_tools":
            return list_tools(args.get("category") or args.get("cat"))
        if name == "help":
            _ht = args.get("tool") or args.get("name")
            if not _ht:
                return {"ok": True, "count": len(_HANDLER_NAMES), "tools": sorted(_HANDLER_NAMES)}  # HELP_LIST_V1
            return help_tool(_ht)
        if name == "gama":
            return gama_call(args.get("tool") or args.get("name") or "", args.get("args") or {})
        if name == "ponuda":
            return _ponuda_execute(str(args.get("kupac") or ""), str(args.get("stavke") or ""), "")
        if name == "gama_script":
            return tool_gama_script(args.get("script", ""), args.get("args", ""), args.get("node") or "workstation")
        if name == "dag":
            return exec_dag(args.get("goal", ""))
        if name in ("claude", "opencode", "codex", "openhands", "dsh", "qwen", "gemini", "goose", "crush", "kilo", "grok", "pi"):
            return sister_agent(args.get("prompt") or args.get("q") or args.get("text") or "", prefer=name, model=args.get("model") or "")
        if name == "persona":
            try:
                import gama_persona_ondemand as _PA
                return _PA.ask(args.get("prompt") or args.get("q") or args.get("text") or "", args.get("ime") or args.get("persona") or None)
            except Exception as _pe:
                return {"ok": False, "err": "persona: %s" % str(_pe)[:150]}
        if name == "research":
            return tool_research(args.get("question") or args.get("prompt") or args.get("q") or args.get("text") or "")
        if name == "verify":  # NLI_VERIFY_TOOL_V1: anti-halucinacija gate (NLI + embeddings + LLM)
            _va = str(args.get("answer") or args.get("text") or args.get("odgovor") or "")
            _vs = args.get("sources") or args.get("izvori") or []
            if isinstance(_vs, str):
                try:
                    _vs = json.loads(_vs)
                except Exception:
                    _vs = [{"text": _vs}]
            _vdocs = [{"text": (x.get("text") if isinstance(x, dict) else str(x))} for x in (_vs or [])]
            try:
                import gama_research as _GRv
                _vcl = _GRv.claims(_va, _vdocs)
                if not _vcl and _va.strip():
                    # VERIFY_CLAIMS_FALLBACK_V1: claims() skips short sentences without [n] citations ->
                    _sents = [s.strip() for s in _re.split(r'(?<=[.!?])\s+', _va) if len(s.strip()) >= 12]
                    _vcl = [{"claim": s[:120], "cited": [], "supported": None, "gate": "no-cite"} for s in _sents[:8]]
                _vsup = sum(1 for c in _vcl if c.get("supported") is True)
                _vuns = sum(1 for c in _vcl if c.get("supported") is False)
                _vv = _GRv.verify("", _va, _vdocs)
                if not isinstance(_vv, dict) or "potvrdjeno" not in _vv:
                    _vv = {"potvrdjeno": _vsup, "nepotvrdjeno": _vuns, "source": "nli-hard"}
                try:
                    if not _vcl:
                        _vv = {"potvrdjeno": 0, "nepotvrdjeno": 0, "problemi": ["nema izdvojenih tvrdnji (kratke recenice bez [n] citata)"],
                               "source": "nli-empty"}
                    else:
                        _pv = int(_vv.get("potvrdjeno") or 0)
                        _nu = int(_vv.get("nepotvrdjeno") or 0)
                        _vv["potvrdjeno"] = min(_pv, _vsup) if _vsup else 0
                        _vv["nepotvrdjeno"] = min(_nu, len(_vcl) - _vv["potvrdjeno"])
                        if _vuns == 0 and _vsup == 0:
                            _pr = list(_vv.get("problemi") or [])
                            _pr.append("tvrdnje nemaju [n] citate — nisu provjerene")
                            _vv["problemi"] = _pr[:5]
                except Exception:
                    pass
                if _vcl and _vsup > 0:
                    _vverd = "confirmed"
                elif _vcl and _vuns > 0:
                    _vverd = "failed"
                else:
                    _vverd = "unverified"
                _vv["verdict"] = _vverd
                return {"ok": True, "supported": _vsup, "unsupported": _vuns, "claims": _vcl, "verification": _vv,
                        "verdict": _vverd, "unverified": (_vverd != "confirmed")}
            except Exception as _vе:
                return {"ok": False, "err": "verify: %s" % str(_vе)[:150]}
        if name == "crew":
            try:
                _n = int(str(args.get("n") or "4").strip() or "4")
            except Exception:
                _n = 4
            return tool_crew(args.get("goal") or args.get("prompt") or args.get("text") or "", _n)
        if name == "swarm":
            return swarm(args.get("goal", ""), int(args.get("agents", 8) or 8))
        if name == "code":
            return tool_code(args.get("prompt", ""), args.get("node", "server"), args.get("model", ""))
        if name == "file_get":
            return file_get(args.get("node", ""), args.get("path", ""))
        if name == "file_put":
            return file_put(args.get("node", ""), args.get("path", ""), args.get("content"), args.get("b64"))
        if name == "file_copy":
            return file_copy(args.get("src_node", ""), args.get("src_path", ""), args.get("dst_node", ""), args.get("dst_path", ""))
        if name == "file_list":
            return file_list(args.get("node", ""), args.get("path", "."))
        if name == "find":
            return tool_find(args.get("query", "") or args.get("q", "") or args.get("pattern", ""),
                             args.get("machine", "") or args.get("node", ""), args.get("ext", ""),
                             args.get("recent", 0), args.get("sort", "name"),
                             args.get("dir", "") or args.get("directory", ""), args.get("limit", 50))
        if name == "deep_search":
            return tool_deep_search(args.get("q", "") or args.get("query", "") or args.get("text", ""),
                                    args.get("mode", "auto"), args.get("k", 8))
        if name == "vertex":
            return tool_vertex(args.get("q", "") or args.get("prompt", "") or args.get("text", ""), args.get("model") or "google/gemini-3.8-flash")
        if name == "safe_calc":
            try:
                from gama_compute import safe_eval
                return {"ok": True, "value": safe_eval(args.get("expr") or args.get("expression") or "")}
            except Exception as e:
                return {"ok": False, "err": "safe_calc: %s" % str(e)[:180]}
        if name == "csv_aggregate":
            try:
                from gama_compute import csv_aggregate
                return {"ok": True, **csv_aggregate(args.get("csv") or args.get("text") or "", args.get("column") or "", args.get("op") or "sum")}
            except Exception as e:
                return {"ok": False, "err": "csv_aggregate: %s" % str(e)[:180]}
        if name == "motor":
            return tool_motor(args.get("q", "") or args.get("prompt", "") or args.get("text", ""), args.get("model") or "gama-agent:latest")
        if name == "harness":  # HARNESS_SELF_V1: 'harness' inside the harness = local agent (not HTTP self-call -> 400)
            return _run_agent_bounded(str(args.get("text") or args.get("q") or ""), "self_harness", 12, args.get("model"), timeout=int(os.environ.get("GAMA_CHAT_TIMEOUT", "3600")))
        if name == "self_heal":  # SELF_HEAL_TOOL_V1
            import gama_watchdog as _w
            return {"ok": True, "healed": _w.heal() or [], "info": "self-heal izvrsen"}
        if name == "nadzor":  # NADZOR_TOOL_V1
            import gama_watchdog as _w
            _p = _w.problems()
            return {"ok": True, "problemi": _p, "broj": len(_p), "stanje": "OK" if not _p else "ALARM"}
        if name == "aeo":  # AEO_TOOL_V1
            try:
                import gama_aeo_monitor as _a
            except Exception:
                return {"ok": False, "err": "aeo monitor nije dostupan u ovom buildu"}
            _p = _a.check()
            return {"ok": True, "problemi": _p, "broj": len(_p)}
        if name == "consolidate":  # CONSOLIDATE_TOOL_V1
            import io as _io, contextlib as _cl
            import gama_consolidate as _c
            _buf = _io.StringIO()
            with _cl.redirect_stdout(_buf):
                _c.main()
            return {"ok": True, "out": _buf.getvalue().strip()}
        if name == "listen":
            import base64 as _b64
            secs = int(args.get("seconds", 5) or 5)
            ps = ("Add-Type -AssemblyName System.Speech; "
                  "$r=New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
                  "$r.SetInputToDefaultAudioDevice(); "
                  "$g=New-Object System.Speech.Recognition.DictationGrammar; $r.LoadGrammar($g); "
                  "$res=$r.Recognize([TimeSpan]::FromSeconds(%d)); if($res){$res.Text}" % secs)
            enc = _b64.b64encode(ps.encode("utf-16-le")).decode()
            return hc("shell powershell -NoProfile -EncodedCommand %s" % enc, timeout=secs + 30)
        if name == "rerank":  # RERANK_NATIVE_V1 (2026-10-15): native rerank at /rerank (MCP was calling /v1 -> 404)
            _q = args.get("query", "")
            _docs = args.get("docs") or args.get("documents") or []
            try:
                _flat = [d.get("text") if isinstance(d, dict) else str(d) for d in _docs]  # RERANK_SHAPE_V1
                _r = requests.post("http://127.0.0.1:8391/rerank", json={"query": _q, "docs": _flat, "top": int(args.get("k") or len(_flat) or 5)}, timeout=30)
                _r.raise_for_status()
                _rj = _r.json()
                if not isinstance(_rj, dict) or not any(k in _rj for k in ("order", "scores", "results")):
                    return {"ok": False, "err": "rerank: unexpected response", "raw": str(_rj)[:160]}
                return {"ok": True, "rerank": _rj, "via": "native"}
            except Exception as _e:
                return {"ok": False, "err": "rerank: %s" % str(_e)[:120]}
        if name == "poly_scan":
            try:
                _pp = args.get("path") or args.get("file") or ""
                if not _pp:
                    return {"ok": False, "err": "poly_scan: path je obavezan"}
                from gama_dsc.poly.report import analyze as _poly_analyze
                _pr = _poly_analyze(str(_pp))
                return {"ok": True, **_pr}
            except Exception as _pe:
                return {"ok": False, "err": "poly_scan: %s" % str(_pe)[:180]}
        if name in ("shard_health","shard_open","shard_exec","shard_suspend","shard_resume","shard_fork"):
            try:
                _tok=open("workspace/.gama-nodev4-hc-token").read().strip()
                _base="http://127.0.0.1:7148"
                _h={"X-Token":_tok,"Content-Type":"application/json"}
                if name=="shard_health":
                    _r=requests.get(_base+"/health",headers=_h,timeout=10)
                elif name=="shard_open":
                    _r=requests.post(_base+"/v1/workspaces/open",headers=_h,json={"key":args.get("key")},timeout=30)
                elif name=="shard_exec":
                    _r=requests.post(_base+"/v1/workspaces/%s/exec"%args.get("key"),headers=_h,json={"cmd":args.get("cmd"),"timeout":args.get("timeout",20)},timeout=60)
                elif name=="shard_suspend":
                    _r=requests.post(_base+"/v1/workspaces/%s/suspend"%args.get("key"),headers=_h,json={},timeout=60)
                elif name=="shard_resume":
                    _r=requests.post(_base+"/v1/workspaces/%s/resume"%args.get("key"),headers=_h,json={},timeout=60)
                else:
                    _r=requests.post(_base+"/v1/workspaces/%s/fork"%args.get("key"),headers=_h,json={"key":args.get("new_key")},timeout=60)
                if _r.status_code>=400:
                    return {"ok":False,"err":"shard %s HTTP %s"%(_r.status_code,_r.text[:180])}
                return {"ok":True,**_r.json(),"via":"shard-mvp"}
            except Exception as _se:
                return {"ok":False,"err":"shard: %s"%str(_se)[:180]}
        if name == "graph_query":
            return graph_query(args.get("q") or "", int(args.get("k") or 8))
        if name == "machine_info":
            return machine_info(args.get("name") or args.get("host") or "")
        if name == "fleet_status":
            return fleet_status()
        if name == "fleet":
            _fto = str((args or {}).get("to") or (args or {}).get("node") or (args or {}).get("machine") or (args or {}).get("host") or "").strip()
            _fcmd = str((args or {}).get("cmd") or "who").strip()
            if _fto:
                return fleet_hc(_canon_node_name(_fto), _fcmd)
            if _fcmd.lower() in ("", "who", "status", "nodes", "remote"):
                return fleet_status()
            return fleet_all(_fcmd)
        if name == "send_file":
            _req = args.get("path")
            if _req:
                _rp = _find_local_file(_req) or (_req if os.path.exists(_req) else None); _rp = None if (_rp and (_fs_deny_name(_rp) or any(_rp == _a or _rp.startswith(_a + "/") for _a in _FS_DENY_ABS))) else _rp
                if not _rp:
                    return {"ok": False, "err": "file does not exist: %s" % _req}
                return _export_to(args.get("node") or "workstation", _rp)
            _p = _LAST_FILE[0]
            if (not _p or not os.path.exists(_p)) and not _cur_sid_now():
                _d=os.path.join(DATA_DIR, "out")
                try:
                    _fs=sorted([os.path.join(_d,f) for f in os.listdir(_d)], key=os.path.getmtime, reverse=True); _p=_fs[0] if _fs else None
                except Exception: _p=None
            if not _p: return {"ok":False,"err":"no file to send"}
            return _export_to(args.get("node") or "workstation", _p)
        if name in ("mail", "wa_send", "wa_send_file", "send_file"):  # MAIL_EXPLICIT_ONLY_V1
            try:
                _u = str(_cur_user() or "")
                if not _re.search(r"(?i)\b(posalji|po[sš]alji|send|proslijedi|prosledi|forward)\b", _u):
                    log("MAIL_EXPLICIT_ONLY_V1: blokiran %s bez izricite naredbe" % name, "warn")
                    return {"ok": False, "needs_confirm": True, "tool": name,
                            "err": "MAIL_EXPLICIT_ONLY: you did not explicitly say 'send'. Prepare a draft (mail_draft)"
                                   "ili reci 'posalji' pa cu poslati."}
            except Exception:
                pass
        if name == "kalkul":
            return kalkul(args.get("cijena"), args.get("rabat"), args.get("pdv", 17), args.get("vpc"), args.get("cijena_sa_pdv"))
        if name in ("zbroj", "calculator"):
            return zbroj(args.get("expr") or args.get("expression") or args.get("q") or "")
        if name == "make_pdf":
            return make_pdf(args.get("title"), args.get("paras"), args.get("path") or args.get("docx"),
                            args.get("cols"), args.get("rows"), args.get("table"))
        if name == "transcribe":
            return transcribe(args.get("path"), args.get("b64"), args.get("lang") or "bs")
        if name == "web_fetch":
            return web_fetch(args.get("url") or args.get("q") or "", int(args.get("limit") or 6000))
        if name in ("repomap", "gama_repomap"):  # REPOMAP2_V1: alias gama_repomap
            return repomap(args.get("path"), args.get("query") or "", int(args.get("max_files") or 20),
                           int(args.get("budget") or 4000))
        if name == "sandbox":
            _nv = args.get("net")
            _net = _nv in (True, 1) or str(_nv).strip().lower() in ("1", "true", "yes", "on")  # NET_STRICT_V1
            _cmd = str(args.get("cmd") or "")
            return sandbox_run(_cmd, args.get("image") or "python:3.12-slim", _net, node=args.get("node") or "localnode")
        if name == "checkpoint":
            return checkpoint_create(args.get("label") or "")
        if name == "free_api":
            _a=str(args.get("api") or "").strip()
            if not _a or _a == "list":
                return free_api_list(args.get("cat"))
            return free_api(_a, args.get("params") or {})
        if name == "sister":
            _task = str(args.get("task") or args.get("prompt") or args.get("text") or "").strip()
            if not _task:
                return {"ok": False, "err": "sister: treba task"}
            _ag = str(args.get("agent") or "").strip().lower()
            _ags_raw = args.get("agents")
            _ags = []
            if isinstance(_ags_raw, list):
                _ags = [str(x).strip().lower() for x in _ags_raw if str(x).strip()]
            elif isinstance(_ags_raw, str) and _ags_raw.strip():
                _ags = [x.strip().lower() for x in _re.split(r"[,;\s]+|\bi\b", _ags_raw) if x.strip()]
            if not _ags and isinstance(args.get("agent"), list):
                _ags = [str(x).strip().lower() for x in args.get("agent") if str(x).strip()]
            if not _ags and not _ag and ("claude" in _task.lower()) and ("codex" in _task.lower()):
                _ags = ["claude", "codex"]
            if len(_ags) > 1:
                try:
                    from concurrent.futures import ThreadPoolExecutor as _TPE
                    def _one_sis(_nm):
                        try:
                            if _nm == "claude":
                                _rr = claude_ask(_task, timeout=80)
                            elif _nm == "codex":
                                _rr = tool_codex(_task, timeout=int(os.environ.get("GAMA_CODEX_TMO", "150") or 150))
                            elif _nm == "qwen":
                                _rr = _cli_sister("qwen", _task)
                            else:
                                _rr = sister_agent(_task, prefer=_nm)
                            _tx = str((_rr or {}).get("out") or (_rr or {}).get("answer") or (_rr or {}).get("say") or (_rr or {}).get("text") or "").strip()
                            return {"engine": _nm, "ok": bool((_rr or {}).get("ok") and _tx), "out": _tx[:4000],
                                    "err": str((_rr or {}).get("err") or "")[:200]}
                        except Exception as _se:
                            return {"engine": _nm, "ok": False, "out": "", "err": str(_se)[:160]}
                    with _TPE(max_workers=min(4, len(_ags))) as _ex:
                        _res = list(_ex.map(_one_sis, _ags))
                    _okany = any(x.get("ok") for x in _res)
                    _lines = []
                    for _x in _res:
                        if _x.get("ok"):
                            _lines.append("%s: %s" % (_x["engine"], _x["out"]))
                        else:
                            _lines.append("%s (nedostupan): %s" % (_x["engine"], _x.get("err") or "bez odgovora"))
                    return {"ok": _okany, "engine": "multi:" + ",".join(_ags), "results": _res,
                            "out": "\n\n".join(_lines)[:8000], "say": "\n\n".join(_lines)[:8000]}
                except Exception as _me:
                    return {"ok": False, "err": "sister multi: %s" % str(_me)[:160]}
            _kd = str(args.get("kind") or "").strip().lower() or ("" if _ag else _sister_kind(_task))
            if _ag == "openhands" or _kd == "openhands":
                _r = tool_openhands(_task, background=True)
                _rok = bool(isinstance(_r, dict) and _r.get("ok") is not False and not _r.get("denied"))
                return {"ok": _rok, "engine": "openhands", "background": True,
                        "err": (None if _rok else (_r.get("err") if isinstance(_r, dict) else "openhands nije pokrenut")),
                        "say": (_r.get("say") if isinstance(_r, dict) else None)}
            return sister_agent(_task, prefer=_ag or "opencode", model=args.get("model") or "", kind=_kd)
        if name == "opencode_free":  # OPENCODE_FREE_V1
            return tool_opencode_free(args.get("q") or args.get("text") or args.get("prompt") or "",
                                      args.get("model") or "mimo-v2.6-flash-free")
        try:
            load_mcp_tools()
        except Exception:
            pass
        if name in _h_ctx.MCP_NAMES:
            return mcp_call(name, args)
        try:
            mm = _mcp_mgr()
            if mm and name in mm.tool_map:
                return mm.call(name, args)
        except Exception:
            pass
        return {"ok": False, "err": "unknown tool: %s" % name}
    except Exception as e:
        return {"ok": False, "err": "exec_tool error: %s" % e}

