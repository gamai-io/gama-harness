"""Extracted from gama_harness (_run_agent_core) into gama_core.agent.run_agent_core; live harness context resolved at call time."""
try:  # CANCEL_TOKEN_V1
    from gama_core.agent.cancel_token import token_for as _ct_token_for, reset_sid as _ct_reset_sid
except Exception:
    _ct_token_for = _ct_reset_sid = None


def _run_agent_core(harness, text, sid=None, max_steps=30, model=None):
    _h_ctx = harness
    CONFIG = _h_ctx.CONFIG
    DATA_DIR = _h_ctx.DATA_DIR
    DB_SCHEMA_HINT_V1 = _h_ctx.DB_SCHEMA_HINT_V1
    EYES_CTX = _h_ctx.EYES_CTX
    FASTPATH_OFF = _h_ctx.FASTPATH_OFF
    HANDS = _h_ctx.HANDS
    IS_SELF_localnode = _h_ctx.IS_SELF_localnode
    PLUGIN_TOOLS = _h_ctx.PLUGIN_TOOLS
    PRODUCT_ALLOWED_TOOLS = _h_ctx.PRODUCT_ALLOWED_TOOLS
    RES = _h_ctx.RES
    SM = _h_ctx.SM
    WORKDIR = _h_ctx.WORKDIR
    _ACTION_RE = _h_ctx._ACTION_RE
    _ALIAS_TOOLS = _h_ctx._ALIAS_TOOLS
    _AUDIT_TOOLS = _h_ctx._AUDIT_TOOLS
    _CATASTROPHIC_RE = _h_ctx._CATASTROPHIC_RE
    _CHAT_HIST_CTX = _h_ctx._CHAT_HIST_CTX
    _CODE_PROSE_RE = _h_ctx._CODE_PROSE_RE
    _CODE_VERIFY_TL = _h_ctx._CODE_VERIFY_TL
    _CONTRACT_LOCK = _h_ctx._CONTRACT_LOCK
    _CONTRACT_TRIES = _h_ctx._CONTRACT_TRIES
    _CTX = _h_ctx._CTX
    _CUR_DECISION_V = _h_ctx._CUR_DECISION_V
    _CUR_MULTI_V = _h_ctx._CUR_MULTI_V
    _CUR_SID_V = _h_ctx._CUR_SID_V
    _CUR_TOKEN_V = _h_ctx._CUR_TOKEN_V
    _CUR_USER = _h_ctx._CUR_USER
    _CUR_USER_V = _h_ctx._CUR_USER_V
    _DECIDE_CACHE = _h_ctx._DECIDE_CACHE
    _DELIV_EXT_RE = _h_ctx._DELIV_EXT_RE
    _EVID_TLS = _h_ctx._EVID_TLS
    _GAMAOS_DIR = _h_ctx._GAMAOS_DIR
    _GAMA_AGENTS_DIR = _h_ctx._GAMA_AGENTS_DIR
    _GI = _h_ctx._GI
    _GVERIFY = _h_ctx._GVERIFY
    _LAST_MODEL_TL = _h_ctx._LAST_MODEL_TL
    _LOOP_CAP = _h_ctx._LOOP_CAP
    _MCPM = _h_ctx._MCPM
    _MEDIA_REQ_V = _h_ctx._MEDIA_REQ_V
    _MULTI_CTX = _h_ctx._MULTI_CTX
    _MUTATING = _h_ctx._MUTATING
    _NO_LIMIT_RE = _h_ctx._NO_LIMIT_RE
    _PF_MISS = _h_ctx._PF_MISS
    _PONUDA_NEG = _h_ctx._PONUDA_NEG
    _PUBLIC_BLOCKED_TOOLS = _h_ctx._PUBLIC_BLOCKED_TOOLS
    _PUBMEM = _h_ctx._PUBMEM
    _REASON_BY_SID = _h_ctx._REASON_BY_SID
    _REASON_LOCK = _h_ctx._REASON_LOCK
    _REGISTRY = _h_ctx._REGISTRY
    _REPRO_SEEN = _h_ctx._REPRO_SEEN
    _RE_TEST_CMD = _h_ctx._RE_TEST_CMD
    _SELFHEAL = _h_ctx._SELFHEAL
    _SELF_HOSTNAME = _h_ctx._SELF_HOSTNAME
    _SESS_DENY_RE = _h_ctx._SESS_DENY_RE
    _SGEN_TLS = _h_ctx._SGEN_TLS
    _SHOT_ASK_RE = _h_ctx._SHOT_ASK_RE
    _SHOT_DESC_RE = _h_ctx._SHOT_DESC_RE
    _SID_LOCK_TS = _h_ctx._SID_LOCK_TS
    _TEST_EDIT_OK = _h_ctx._TEST_EDIT_OK
    _TIER_MODEL = _h_ctx._TIER_MODEL
    _TL_FAST = _h_ctx._TL_FAST
    _TOOLRAG_CORE = _h_ctx._TOOLRAG_CORE
    _TOOLS_ACTION_EXTRA = _h_ctx._TOOLS_ACTION_EXTRA
    _TOOLS_CODE = _h_ctx._TOOLS_CODE
    _TOOLS_CORE = _h_ctx._TOOLS_CORE
    _TOOL_CACHE = _h_ctx._TOOL_CACHE
    _TOOL_CACHE_G = _h_ctx._TOOL_CACHE_G
    _TOOL_CACHE_TTL = _h_ctx._TOOL_CACHE_TTL
    _TOOL_ERR_LOCK = _h_ctx._TOOL_ERR_LOCK
    _TOOL_ERR_STATS = _h_ctx._TOOL_ERR_STATS
    _TOOL_MODE_LISTS = _h_ctx._TOOL_MODE_LISTS
    _TRAG = _h_ctx._TRAG
    _VAGUE_ACTION_RE = _h_ctx._VAGUE_ACTION_RE
    _VERIFY_MUT_TOOLS = _h_ctx._VERIFY_MUT_TOOLS
    _agent_first = _h_ctx._agent_first
    _agents_touch = _h_ctx._agents_touch
    _ambig_action_clarify = _h_ctx._ambig_action_clarify
    _apply_tool_limit = _h_ctx._apply_tool_limit
    _arg_gate = _h_ctx._arg_gate
    _artifact_note = _h_ctx._artifact_note
    _artifacts_for = _h_ctx._artifacts_for
    _audit = _h_ctx._audit
    _auto_verify_traj_entry = _h_ctx._auto_verify_traj_entry
    _baseline_gate_start = _h_ctx._baseline_gate_start
    _biz_fp_allowed = _h_ctx._biz_fp_allowed
    _biz_schema_digest = _h_ctx._biz_schema_digest
    _brain_hdr = _h_ctx._brain_hdr
    _brain_recall = _h_ctx._brain_recall
    _brain_url = _h_ctx._brain_url
    _budget_begin = _h_ctx._budget_begin
    _budget_exceeded = _h_ctx._budget_exceeded
    _budget_precheck = _h_ctx._budget_precheck
    _business_signal = _h_ctx._business_signal
    _cache_prefix_reorder = _h_ctx._cache_prefix_reorder
    _can_write_tools = _h_ctx._can_write_tools
    _canon_node_name = _h_ctx._canon_node_name
    _cc_note = _h_ctx._cc_note
    _cc_should_try = _h_ctx._cc_should_try
    _chat_only = _h_ctx._chat_only
    _chat_only_answer_bad = _h_ctx._chat_only_answer_bad
    _chat_sys_prompt = _h_ctx._chat_sys_prompt
    _citation_gate = _h_ctx._citation_gate
    _ck_save = _h_ctx._ck_save
    _claimed_symbols_missing = _h_ctx._claimed_symbols_missing
    _cli_contract = _h_ctx._cli_contract
    _cli_sister = _h_ctx._cli_sister
    _cm_strip_receipts = _h_ctx._cm_strip_receipts
    _code_like = _h_ctx._code_like
    _code_preread_block = _h_ctx._code_preread_block
    _code_project_dir = _h_ctx._code_project_dir
    _code_repo_map = _h_ctx._code_repo_map
    _code_single_wanted = _h_ctx._code_single_wanted
    _code_steps_limit = _h_ctx._code_steps_limit
    _code_test_cmd = _h_ctx._code_test_cmd
    _code_toolset = _h_ctx._code_toolset
    _code_verify_run = _h_ctx._code_verify_run
    _codegen_should = _h_ctx._codegen_should
    _content_ok = _h_ctx._content_ok
    _continue_if_cut = _h_ctx._continue_if_cut
    _contract_compile_and_set = _h_ctx._contract_compile_and_set
    _contract_guard = _h_ctx._contract_guard
    _conv_memory_block = _h_ctx._conv_memory_block
    _core_eligible = _h_ctx._core_eligible
    _core_needs_tools = _h_ctx._core_needs_tools
    _cost_blocked = _h_ctx._cost_blocked
    _cost_usd_for = _h_ctx._cost_usd_for
    _ctx_dependent = _h_ctx._ctx_dependent
    _ctx_pct_get = getattr(_h_ctx, '_ctx_pct_get', None)
    _ctx_tail = _h_ctx._ctx_tail
    _cur_sid_now = _h_ctx._cur_sid_now
    _cur_user = _h_ctx._cur_user
    _cwd_effective = _h_ctx._cwd_effective
    _daily_blocked = _h_ctx._daily_blocked
    _db_from_text = _h_ctx._db_from_text
    _deadline_hit = _h_ctx._deadline_hit
    _dec_available = _h_ctx._dec_available
    _dec_note_fail = _h_ctx._dec_note_fail
    _dec_note_ok = _h_ctx._dec_note_ok
    _decision_url = _h_ctx._decision_url
    _deep_b64 = _h_ctx._deep_b64
    _deferred_enabled = _h_ctx._deferred_enabled
    _delete_intent = _h_ctx._delete_intent
    _deliverable_missing = _h_ctx._deliverable_missing
    _deliverables_done = _h_ctx._deliverables_done
    _describe_node_windows = _h_ctx._describe_node_windows
    _drawing_read = _h_ctx._drawing_read
    _drop_summary_msgs = _h_ctx._drop_summary_msgs
    _early_zapamti_capture = _h_ctx._early_zapamti_capture
    _emit_stop_event = _h_ctx._emit_stop_event
    _emit_text = _h_ctx._emit_text
    _empty_args_autofill = _h_ctx._empty_args_autofill
    _eq_attempts_state = _h_ctx._eq_attempts_state
    _eq_record_test = _h_ctx._eq_record_test
    _ev_can_repair = _h_ctx._ev_can_repair
    _evidence_verify = _h_ctx._evidence_verify
    _exec_tool_timed = _h_ctx._exec_tool_timed
    _explore_pack = _h_ctx._explore_pack
    _ext_prefixes_for = _h_ctx._ext_prefixes_for
    _external_defs = _h_ctx._external_defs
    _external_profile = _h_ctx._external_profile
    _extract_b64 = _h_ctx._extract_b64
    _extract_qwen3_xml = _h_ctx._extract_qwen3_xml
    _extract_text_toolcalls = _h_ctx._extract_text_toolcalls
    _failed_test_after_last_green = _h_ctx._failed_test_after_last_green
    _failstreak_fallback = _h_ctx._failstreak_fallback
    _fast_gui = _h_ctx._fast_gui
    _fast_winop = _h_ctx._fast_winop
    _fastpath_explicit_off = _h_ctx._fastpath_explicit_off
    _fastpath_off = _h_ctx._fastpath_off
    _final_test_verify = _h_ctx._final_test_verify
    _fix_typos = _h_ctx._fix_typos
    _folda = _h_ctx._folda
    _freeze_clear = _h_ctx._freeze_clear
    _freeze_set = _h_ctx._freeze_set
    _fresh_mem_grep = _h_ctx._fresh_mem_grep
    _gamacode_web_url = _h_ctx._gamacode_web_url
    _garbled = _h_ctx._garbled
    _gen_direct_blocked = _h_ctx._gen_direct_blocked
    _general_biz_action = _h_ctx._general_biz_action
    _get_cur_decision = _h_ctx._get_cur_decision
    _get_cur_text = _h_ctx._get_cur_text
    _global_fact_add = _h_ctx._global_fact_add
    _grant_set = _h_ctx._grant_set
    _green_after_last_write = _h_ctx._green_after_last_write
    _harbor_bridge_active = _h_ctx._harbor_bridge_active
    _hard_facts = _h_ctx._hard_facts
    _hist_append_pair = _h_ctx._hist_append_pair
    _hist_for_agent = _h_ctx._hist_for_agent
    _hist_for_model = _h_ctx._hist_for_model
    _hist_on_stop = _h_ctx._hist_on_stop
    _hist_record = _h_ctx._hist_record
    _hist_sig = _h_ctx._hist_sig
    _hist_store_utext = _h_ctx._hist_store_utext
    _hook_stop_clear = _h_ctx._hook_stop_clear
    _hook_stop_get = _h_ctx._hook_stop_get
    _hybrid_fallback = _h_ctx._hybrid_fallback
    _info_question = _h_ctx._info_question
    _intent_allow_write = _h_ctx._intent_allow_write
    _intent_allows = _h_ctx._intent_allows
    _intent_filter_tools = _h_ctx._intent_filter_tools
    _intent_get = _h_ctx._intent_get
    _intent_kind = _h_ctx._intent_kind
    _intent_needs_repo = _h_ctx._intent_needs_repo
    _intent_set = _h_ctx._intent_set
    _is_action_narration = _h_ctx._is_action_narration
    _is_code_task = _h_ctx._is_code_task
    _is_data_question = _h_ctx._is_data_question
    _is_followup = _h_ctx._is_followup
    _is_owner_token = _h_ctx._is_owner_token
    _is_ref_question = _h_ctx._is_ref_question
    _is_sysfact = _h_ctx._is_sysfact
    _journal_reset = _h_ctx._journal_reset
    _jr_tail = _h_ctx._jr_tail
    _lang_of_text = _h_ctx._lang_of_text
    _last_test_set = _h_ctx._last_test_set
    _lean_direct_qa = _h_ctx._lean_direct_qa
    _lean_prompt_block = _h_ctx._lean_prompt_block
    _lean_tool_name = _h_ctx._lean_tool_name
    _lean_tools_enabled = _h_ctx._lean_tools_enabled
    _llm_chat_core = _h_ctx._llm_chat_core
    _llm_ctx_get = _h_ctx._llm_ctx_get
    _llm_ctx_set = _h_ctx._llm_ctx_set
    _llm_ctx_set_tl = _h_ctx._llm_ctx_set_tl
    _llm_fix_intent = _h_ctx._llm_fix_intent
    _local_sql = _h_ctx._local_sql
    _logic_det_verify = _h_ctx._logic_det_verify
    _logic_need_check = _h_ctx._logic_need_check
    _logic_solve = _h_ctx._logic_solve
    _logic_verdict = _h_ctx._logic_verdict
    _looks_compound = _h_ctx._looks_compound
    _mcp_is_mgr = _h_ctx._mcp_is_mgr
    _memory_pack = _h_ctx._memory_pack
    _mm_apply_to_messages = _h_ctx._mm_apply_to_messages
    _model_canonical = _h_ctx._model_canonical
    _model_cheap = _h_ctx._model_cheap
    _model_failure_transient = _h_ctx._model_failure_transient
    _model_override_get = _h_ctx._model_override_get
    _ms_mem_allowed = _h_ctx._ms_mem_allowed
    _named_remote_node = _h_ctx._named_remote_node
    _naturalize_motor = _h_ctx._naturalize_motor
    _no_limit = _h_ctx._no_limit
    _no_progress_env_int = _h_ctx._no_progress_env_int
    _no_progress_update = _h_ctx._no_progress_update
    _numbers_from_tools_check = _h_ctx._numbers_from_tools_check
    _open_url = _h_ctx._open_url
    _orchestrate_intent = _h_ctx._orchestrate_intent
    _otp_mask = _h_ctx._otp_mask
    _owner_active = _h_ctx._owner_active
    _parallel_ro_maybe = _h_ctx._parallel_ro_maybe
    _parse_args = _h_ctx._parse_args
    _perf_mark = _h_ctx._perf_mark
    _phase_tick = _h_ctx._phase_tick
    _plan_is_complex = _h_ctx._plan_is_complex
    _plan_n_wanted = _h_ctx._plan_n_wanted
    _ponuda_compare_req = _h_ctx._ponuda_compare_req
    _ponuda_drop_ctx = _h_ctx._ponuda_drop_ctx
    _ponuda_drop_req = _h_ctx._ponuda_drop_req
    _ponuda_plan = _h_ctx._ponuda_plan
    _ponuda_pronoun_ctx = _h_ctx._ponuda_pronoun_ctx
    _pre_budget_left = _h_ctx._pre_budget_left
    _prefetch_files = _h_ctx._prefetch_files
    _product_desktop = _h_ctx._product_desktop
    _profile = _h_ctx._profile
    _profile_business = _h_ctx._profile_business
    _profile_code = _h_ctx._profile_code
    _profile_filter_tools = _h_ctx._profile_filter_tools
    _profile_full = _h_ctx._profile_full
    _prompt_snapshot_apply = _h_ctx._prompt_snapshot_apply
    _prune_tools = _h_ctx._prune_tools
    _pull_remote = _h_ctx._pull_remote
    _quick_csv_sum = _h_ctx._quick_csv_sum
    _quick_file_count = _h_ctx._quick_file_count
    _quick_file_create = _h_ctx._quick_file_create
    _re = _h_ctx._re
    _read_has = _h_ctx._read_has
    _read_mark = _h_ctx._read_mark
    _read_tier_filter_tools = _h_ctx._read_tier_filter_tools
    _ref_global_newest = _h_ctx._ref_global_newest
    _ref_session_value = _h_ctx._ref_session_value
    _relocate_artifact = _h_ctx._relocate_artifact
    _repo_from_text = _h_ctx._repo_from_text
    _repo_locate = _h_ctx._repo_locate
    _repo_restore = _h_ctx._repo_restore
    _repo_snap = _h_ctx._repo_snap
    _repomap2 = _h_ctx._repomap2
    _req_checklist_missing = _h_ctx._req_checklist_missing
    _req_model_get = _h_ctx._req_model_get
    _req_model_set = _h_ctx._req_model_set
    _required_tool_names = _h_ctx._required_tool_names
    _review_det_answer = _h_ctx._review_det_answer
    _review_det_enabled = _h_ctx._review_det_enabled
    _review_det_run = _h_ctx._review_det_run
    _review_intent = _h_ctx._review_intent
    _rf_baseline = _h_ctx._rf_baseline
    _rf_check = _h_ctx._rf_check
    _rf_mark_bad = _h_ctx._rf_mark_bad
    _rf_norm_err = _h_ctx._rf_norm_err
    _rid_get = _h_ctx._rid_get
    _route_v2 = _h_ctx._route_v2
    _run_agent_capped = _h_ctx._run_agent_capped
    _run_ponuda_fast = _h_ctx._run_ponuda_fast
    _sane_model = _h_ctx._sane_model
    _sanitize_tool_msgs = _h_ctx._sanitize_tool_msgs
    _say_align_ok = _h_ctx._say_align_ok
    _sc_is_time_date = _h_ctx._sc_is_time_date
    _secret_scrub = _h_ctx._secret_scrub
    _select_tools_for_prompt = _h_ctx._select_tools_for_prompt
    _select_tools_progressive = _h_ctx._select_tools_progressive
    _self_review_code = _h_ctx._self_review_code
    _selfrev_set = _h_ctx._selfrev_set
    _sess_deque = _h_ctx._sess_deque
    _session_budget_exceeded = _h_ctx._session_budget_exceeded
    _set_cur_decision = _h_ctx._set_cur_decision
    _set_cur_text = _h_ctx._set_cur_text
    _shell_wrote = _h_ctx._shell_wrote
    _shot_describe_fast = _h_ctx._shot_describe_fast
    _sid_fact_add = _h_ctx._sid_fact_add
    _sid_fact_get = _h_ctx._sid_fact_get
    _sid_last_dir_set = _h_ctx._sid_last_dir_set
    _single_intent = _h_ctx._single_intent
    _skeleton_make = _h_ctx._skeleton_make
    _skill_best_bounded = _h_ctx._skill_best_bounded
    _steer_take = _h_ctx._steer_take
    _stop_flagged = _h_ctx._stop_flagged
    _stop_gen_get = _h_ctx._stop_gen_get
    _strip_greeting = _h_ctx._strip_greeting
    _structured_shortcircuit = _h_ctx._structured_shortcircuit
    _stub_note = _h_ctx._stub_note
    _superadmin = _h_ctx._superadmin
    _sys_prompt = _h_ctx._sys_prompt
    _tail_async = _h_ctx._tail_async
    _task_state_save = _h_ctx._task_state_save
    _test_anchor_pack = _h_ctx._test_anchor_pack
    _test_fail_digest = _h_ctx._test_fail_digest
    _tests_edit_requested = _h_ctx._tests_edit_requested
    _tests_for = _h_ctx._tests_for
    _tests_for_path = _h_ctx._tests_for_path
    _text_files_proof = _h_ctx._text_files_proof
    _tl_schema_bytes_of = _h_ctx._tl_schema_bytes_of
    _todo_read = _h_ctx._todo_read
    _tool_args_gate = _h_ctx._tool_args_gate
    _tool_canon = _h_ctx._tool_canon
    _tool_gget = _h_ctx._tool_gget
    _tool_gkey = _h_ctx._tool_gkey
    _tool_gput = _h_ctx._tool_gput
    _tool_limit_n = _h_ctx._tool_limit_n
    _tool_mode_current = _h_ctx._tool_mode_current
    _tool_mode_filter = _h_ctx._tool_mode_filter
    _tool_tmo = _h_ctx._tool_tmo
    _toolcall_model = _h_ctx._toolcall_model
    _toolset_allowed = _h_ctx._toolset_allowed
    _toolset_current = _h_ctx._toolset_current
    _toolset_union = _h_ctx._toolset_union
    _trace = _h_ctx._trace
    _trace_digest = _h_ctx._trace_digest
    _truncate = _h_ctx._truncate
    _turn_reason_get = _h_ctx._turn_reason_get
    _typo_fix = _h_ctx._typo_fix
    _ui_phase = _h_ctx._ui_phase
    _ui_status = _h_ctx._ui_status
    _ui_tool_call = _h_ctx._ui_tool_call
    _ui_tool_result = _h_ctx._ui_tool_result
    _unknown_host_guard = _h_ctx._unknown_host_guard
    _untrusted_tool_content = _h_ctx._untrusted_tool_content
    _web_answer = _h_ctx._web_answer
    _word_range_fix = _h_ctx._word_range_fix
    _work_note_add = _h_ctx._work_note_add
    _work_notes_reset = _h_ctx._work_notes_reset
    _working_set = _h_ctx._working_set
    _written_files = _h_ctx._written_files
    _wt_active = _h_ctx._wt_active
    _x5_on = _h_ctx._x5_on
    all_tools = _h_ctx.all_tools
    brain_ask = _h_ctx.brain_ask
    brain_map = _h_ctx.brain_map
    bulk_ask = _h_ctx.bulk_ask
    business_router = _h_ctx.business_router
    cheap_ok = _h_ctx.cheap_ok
    checkpoint_create = _h_ctx.checkpoint_create
    claude_ask = _h_ctx.claude_ask
    db_count = _h_ctx.db_count
    emit_event = _h_ctx.emit_event
    emit_gama = _h_ctx.emit_gama
    eval_intent_guard = _h_ctx.eval_intent_guard
    exec_dag = _h_ctx.exec_dag
    exec_tool = _h_ctx.exec_tool
    fastpath_unified = _h_ctx.fastpath_unified
    file_copy = _h_ctx.file_copy
    file_get = _h_ctx.file_get
    file_list = _h_ctx.file_list
    fleet_hc = _h_ctx.fleet_hc
    fleet_status = _h_ctx.fleet_status
    fleet_summary = _h_ctx.fleet_summary
    hashlib = _h_ctx.hashlib
    json = _h_ctx.json
    llm_chat = _h_ctx.llm_chat
    llm_chat_stream = _h_ctx.llm_chat_stream
    log = _h_ctx.log
    math_answer = _h_ctx.math_answer
    node_hits = _h_ctx.node_hits
    os = _h_ctx.os
    re = _h_ctx.re
    remember_scoped = _h_ctx.remember_scoped
    remote_KNOWLEDGE_V1 = _h_ctx.remote_KNOWLEDGE_V1
    requests = _h_ctx.requests
    resolve_model = _h_ctx.resolve_model
    self_answer = _h_ctx.self_answer
    sister_agent = _h_ctx.sister_agent
    stop_requested = _h_ctx.stop_requested
    swarm = _h_ctx.swarm
    sys = _h_ctx.sys
    threading = _h_ctx.threading
    time = _h_ctx.time
    tool_codex = _h_ctx.tool_codex
    tool_crew = _h_ctx.tool_crew
    tool_openhands = _h_ctx.tool_openhands
    tool_research = _h_ctx.tool_research
    tool_subagent_batch = _h_ctx.tool_subagent_batch
    try_fast_analytics = _h_ctx.try_fast_analytics
    try_fast_baze = _h_ctx.try_fast_baze
    try_fast_binary_check = _h_ctx.try_fast_binary_check
    try_fast_budget_qty = _h_ctx.try_fast_budget_qty
    try_fast_budget_set = _h_ctx.try_fast_budget_set
    try_fast_changelog = _h_ctx.try_fast_changelog
    try_fast_cijena = _h_ctx.try_fast_cijena
    try_fast_codegen = _h_ctx.try_fast_codegen
    try_fast_compare_prices = _h_ctx.try_fast_compare_prices
    try_fast_context_calc = _h_ctx.try_fast_context_calc
    try_fast_count_text = _h_ctx.try_fast_count_text
    try_fast_counts = _h_ctx.try_fast_counts
    try_fast_creative = _h_ctx.try_fast_creative
    try_fast_crew = _h_ctx.try_fast_crew
    try_fast_date_diff = _h_ctx.try_fast_date_diff
    try_fast_doc = _h_ctx.try_fast_doc
    try_fast_doc_create = _h_ctx.try_fast_doc_create
    try_fast_explain = _h_ctx.try_fast_explain
    try_fast_export = _h_ctx.try_fast_export
    try_fast_file = _h_ctx.try_fast_file
    try_fast_file_count = _h_ctx.try_fast_file_count
    try_fast_file_delete = _h_ctx.try_fast_file_delete
    try_fast_file_edit = _h_ctx.try_fast_file_edit
    try_fast_file_io = _h_ctx.try_fast_file_io
    try_fast_file_linecount = _h_ctx.try_fast_file_linecount
    try_fast_file_pattern_count = _h_ctx.try_fast_file_pattern_count
    try_fast_file_stats = _h_ctx.try_fast_file_stats
    try_fast_files_count = _h_ctx.try_fast_files_count
    try_fast_freeapi = _h_ctx.try_fast_freeapi
    try_fast_git_commit = _h_ctx.try_fast_git_commit
    try_fast_git_summary = _h_ctx.try_fast_git_summary
    try_fast_git_which_commit = _h_ctx.try_fast_git_which_commit
    try_fast_gui = _h_ctx.try_fast_gui
    try_fast_hands = _h_ctx.try_fast_hands
    try_fast_image = _h_ctx.try_fast_image
    try_fast_injection = _h_ctx.try_fast_injection
    try_fast_internal_knowledge = _h_ctx.try_fast_internal_knowledge
    try_fast_json_validate = _h_ctx.try_fast_json_validate
    try_fast_log_tail = _h_ctx.try_fast_log_tail
    try_fast_mail = _h_ctx.try_fast_mail
    try_fast_math_check = _h_ctx.try_fast_math_check
    try_fast_memory = _h_ctx.try_fast_memory
    try_fast_needs_input = _h_ctx.try_fast_needs_input
    try_fast_node_online = _h_ctx.try_fast_node_online
    try_fast_notion = _h_ctx.try_fast_notion
    try_fast_open_url = _h_ctx.try_fast_open_url
    try_fast_page_title = _h_ctx.try_fast_page_title
    try_fast_pct = _h_ctx.try_fast_pct
    try_fast_pdf = _h_ctx.try_fast_pdf
    try_fast_pdv = _h_ctx.try_fast_pdv
    try_fast_ponuda = _h_ctx.try_fast_ponuda
    try_fast_ponuda_compare = _h_ctx.try_fast_ponuda_compare
    try_fast_ponuda_info = _h_ctx.try_fast_ponuda_info
    try_fast_price_change_ask = _h_ctx.try_fast_price_change_ask
    try_fast_price_lookup = _h_ctx.try_fast_price_lookup
    try_fast_prodaja_sazetak = _h_ctx.try_fast_prodaja_sazetak
    try_fast_prose = _h_ctx.try_fast_prose
    try_fast_qr = _h_ctx.try_fast_qr
    try_fast_rabat_ctx = _h_ctx.try_fast_rabat_ctx
    try_fast_ram_question = _h_ctx.try_fast_ram_question
    try_fast_read_text = _h_ctx.try_fast_read_text
    try_fast_recall_empty = _h_ctx.try_fast_recall_empty
    try_fast_recap = _h_ctx.try_fast_recap
    try_fast_refactor = _h_ctx.try_fast_refactor
    try_fast_remote = _h_ctx.try_fast_remote
    try_fast_repomap = _h_ctx.try_fast_repomap
    try_fast_research = _h_ctx.try_fast_research
    try_fast_schedule_add = _h_ctx.try_fast_schedule_add
    try_fast_schedule_list = _h_ctx.try_fast_schedule_list
    try_fast_screen_request = _h_ctx.try_fast_screen_request
    try_fast_secret_path = _h_ctx.try_fast_secret_path
    try_fast_send_file = _h_ctx.try_fast_send_file
    try_fast_session_send = _h_ctx.try_fast_session_send
    try_fast_shot = _h_ctx.try_fast_shot
    try_fast_sid_fact = _h_ctx.try_fast_sid_fact
    try_fast_sistem = _h_ctx.try_fast_sistem
    try_fast_symbol_lookup = _h_ctx.try_fast_symbol_lookup
    try_fast_translate = _h_ctx.try_fast_translate
    try_fast_vast_models = _h_ctx.try_fast_vast_models
    try_fast_vision_local = _h_ctx.try_fast_vision_local
    try_fast_voice_note = _h_ctx.try_fast_voice_note
    try_fast_web = _h_ctx.try_fast_web
    try_fast_znakovi = _h_ctx.try_fast_znakovi
    urllib = _h_ctx.urllib
    web_search = _h_ctx.web_search
    __file__ = _h_ctx.__file__
    _rt0 = time.time()
    _ct_sid = str(sid or "")

    def _ct_cancelled():
        try:
            if _ct_token_for is None:
                return False
            return bool(_ct_token_for(_ct_sid).is_cancelled())
        except Exception:
            return False

    def _ct_reason():
        try:
            if _ct_token_for is None:
                return ""
            return str(getattr(_ct_token_for(_ct_sid), "reason", "") or "")
        except Exception:
            return ""

    def _ct_stop_payload(_step, _traj):
        _rsn = _ct_reason()
        _msg = "Otkazano (cancelled)"
        if _rsn and _rsn != "stopped":
            _msg += ": " + _rsn
        _msg += "."
        return {"ok": False, "say": _msg, "steps": _step, "trajectory": _traj,
                "stopped": True, "cancelled": True, "engine": "cancelled",
                "reason": _rsn or "cancelled"}

    try:
        if _ct_reset_sid is not None:
            _ct_stopped0 = False
            try:
                _ct_stopped0 = bool(stop_requested(sid) or _stop_flagged(sid))
            except Exception:
                _ct_stopped0 = False
            if not _ct_stopped0:
                _ct_reset_sid(_ct_sid)
            elif _ct_token_for is not None:
                try:
                    _ct_token_for(_ct_sid).cancel("stopped")
                except Exception:
                    pass
    except Exception:
        pass
    try:
        _work_notes_reset(sid)  # WORK_NOTES_V1
    except Exception:
        pass
    text = text if isinstance(text, str) else str(text)
    try:  # INTENT_LAYER_V1
        _intent_set(text, sid)
    except Exception:
        pass
    try:
        import gama_evidence as _GEi
        _ip = _intent_get(sid)
        _er0 = ""
        if _intent_allows("write_force", text=text, sid=sid):
            try:
                _er0 = _repo_from_text(str(text or "")) or ""
            except Exception:
                _er0 = ""
            if not _er0:
                try:
                    _cpd = _code_project_dir(str(text or ""))
                    if _cpd and os.path.isdir(_cpd) and os.path.abspath(_cpd) != os.path.abspath(WORKDIR):
                        _er0 = _cpd
                except Exception:
                    _er0 = ""
        _eb0 = _GEi.get(sid) or _GEi.new_turn(sid, _secret_scrub(str(text or "")), _ip, repo=_er0)
        _GEi.set_intent(sid, _ip, text)
        if _er0 and os.path.isdir(_er0) and _intent_allows("write_force", text=text, sid=sid):
            _bd = _GEi.ensure_base(sid, _er0)
            if _bd:
                log("EVIDENCE_BASE_V1: repo=%s base=%s sid=%s" % (_er0, _bd, str(sid or "")[:40]))
    except Exception as _e0:
        log("EVIDENCE_BASE_V1 skip: %s" % str(_e0)[:90])
    # QUICK_DET_V1: trivial forms go deterministic (0 LLM), like in opencode.
    if not _external_profile():  # PUBLIC_LLM_ONLY_V1
        _q1 = _quick_file_create(text)
        if _q1:
            return _q1
        _q2 = _quick_file_count(text)
        if _q2:
            return _q2
        _q3 = _quick_csv_sum(text)
        if _q3:
            return _q3
    try:
        if _is_data_question(text) and not _external_profile():
            max_steps = min(int(max_steps or 10), 10)
    except Exception:
        pass
    _ctr_core = _contract_compile_and_set(text, sid)
    _skel = _skeleton_make(text, _ctr_core or {}, sid)
    if _skel:
        _TL_FAST.pending_skeleton = ("SKELETON: vec napravljeni minimalni fajlovi: %s. "
                                     "DOPUNI ih sadrzajem (ne pravi nove putanje)." %
                                     ", ".join(os.path.basename(x) for x in _skel[:4]))
    try:
        _cap_now = 40   # CODE_CAP_V4: 30 cut multi-step code/research tasks; only code tasks are capped
        # SWE_REPO_CAP_V3: short issue descriptions (e.g. 328 chars) are still repo-level tasks.
        if (_re.search(r"(?i)(/swe_lite/|popravi\s+issue|base_commit|fail_to_pass|pass_to_pass)", str(text or ""))
                or (len(str(text or "")) > 800
                    and _re.search(r"(?i)(\bissue\b|\brepo\b)", str(text or "")))):
            _cap_now = 60
        try:
            _ik_cap = str(_intent_kind(sid) or "")
        except Exception:
            _ik_cap = ""
        _code_cap = bool(_ik_cap in ("code_fix", "code_read")
                         or _re.search(r"(?i)(/tmp/|workspace/|\.py\b|pytest|test_|popravi|refaktor|preimenuj)", str(text or "")))
        if _ik_cap in ("research", "question", "compare"):
            _code_cap = False
        if _code_cap:
            max_steps = _code_steps_limit(max_steps, _cap_now)
            log("CODE_STEPS_CAP_V1: max_steps=%d (cap_now=%d)" % (max_steps, _cap_now))
    except Exception:
        pass
    try:
        _set_cur_text(text)
        _EVID_TLS.src = []
    except Exception:
        pass
    try:  # HOOK_EFFECTS_V1: cist stop_loop flag na pocetku zahtjeva
        _hook_stop_clear(sid)
    except Exception:
        pass
    if _profile() == "general":
        try:
            if (not _external_profile()) and _general_biz_action(text):
                return {"ok": False, "say": "General profil ne obrađuje poslovne podatke (ponude, kupce, fakture, zalihe) ni internu bazu. "
                                            "Za poslovni tok koristi X-Gama-Profile: business.",
                        "steps": 0, "fastpath": "general_guard", "trajectory": []}
        except Exception:
            pass
    _CUR_USER[0] = text
    try:
        _TEST_EDIT_OK[str(sid or "")] = _tests_edit_requested(str(text or ""))
    except Exception:
        pass
    # SUBAGENT_PARALLEL_PREROUTE_V1 (21.12.2026): explicit "give me 4 parallel subagents ..."
    # -> immediately subagent_batch with N tasks (the model could read files itself and skip delegation,
    # pa odgovoriti "nisam pokrenuo subagente").
    try:
        _preroute_ok = (_toolset_current() is None) and (not _fastpath_explicit_off()) and _toolset_allowed("subagent_batch")
        _msb = _re.search(r"(?i)\b([2-8])\s+(?:paraleln\w*\s+)?(?:podagenta|subagenta|agenta)\b", str(text or "")) if _preroute_ok else None
        _msb_imp = _re.search(r"(?i)\b(?:daj\w*|posalji|po[sš]alji|pokreni|pitaj|napravi|ubaci|angazuj|treba\s+mi|paralelno|uporedi|istrazi|analiziraj)\b", str(text or ""))
        if _msb and _msb_imp:
            _msb_n = int(_msb.group(1))
            _msb_roles = [
                ("istrazivac", "Ispitaj cinjenice, fajlove i dokaze; navedi konkretne nalaze i reference."),
                ("kriticar", "Trazi rizike, greske, rupe i kontraargumente; budi konkretan."),
                ("planer", "Predlozi najkraci izvodljiv plan ili implementaciju sa koracima i provjerama."),
                ("verifikator", "Provjeri tvrdnje, testiraj ili nadji dokaze; reci sta nije potvrdjeno."),
                ("alternativa", "Predlozi alternativni pristup i uporedi ga sa ociglednim."),
                ("optimizator", "Fokusiraj se na brzinu, cijenu, paralelizam i konkretna poboljsanja."),
                ("sigurnost", "Fokusiraj se na sigurnost, dozvole i granice sistema."),
                ("saizetak", "Napravi kratak sazetak i preporuku."),
            ]
            _msb_tasks = []
            for _mi in range(1, _msb_n + 1):
                _mrole, _mrdesc = _msb_roles[(_mi - 1) % len(_msb_roles)]
                _msb_tasks.append({"task": ("Ti si subagent #%d (%s). %s\nKorisnicki zahtjev: %s\nDaj svoj kratak, konkretan odgovor (max 3 recenice / 3 bulleta). Odgovori direktno." % (_mi, _mrole, _mrdesc, str(text or "")[:1400])), "max_steps": 6})
            _msb_res = tool_subagent_batch({"tasks": _msb_tasks, "max_steps": 5})
            _msb_ok = [x for x in (_msb_res.get("results") or []) if x.get("ok") and str(x.get("say") or "").strip()]
            _msb_all = _msb_res.get("results") or []
            if _msb_ok:
                _msb_lines = []
                for _mi, _mx in enumerate(_msb_all, 1):
                    _mrole_n = (_msb_roles[(_mi - 1) % len(_msb_roles)][0] if '_msb_roles' in locals() else "subagent")
                    if _mx.get("ok") and str(_mx.get("say") or "").strip():
                        _msb_lines.append("%d. [%s] %s" % (_mi, _mrole_n, str(_mx.get("say") or "").strip()[:1000]))
                    else:
                        _msb_lines.append("%d. [%s] (subagent nedostupan: %s)" % (_mi, _mrole_n, str(_mx.get("err") or "bez odgovora")[:120]))
                _msb_say = "%d paralelna subagenta (odgovori):\n\n%s" % (_msb_n, "\n\n".join(_msb_lines))
                log("SUBAGENT_PARALLEL_PREROUTE_V1: n=%d ok=%d" % (_msb_n, len(_msb_ok)))
                return {"ok": True, "say": _msb_say, "steps": len(_msb_ok), "engine": "agent",
                        "fastpath": "subagent_parallel", "delegated": True,
                        "trajectory": [{"tool": "subagent_batch", "args": {"n": _msb_n, "tasks": [t["task"][:80] for t in _msb_tasks]}, "ok": True}]}
            log("SUBAGENT_PARALLEL_PREROUTE_V1: batch bez odgovora (%s) -> agent loop" % str(_msb_res.get("err") or "")[:80], "warn")
    except Exception as _msbe:
        log("SUBAGENT_PARALLEL_PREROUTE_V1 skip: %s" % str(_msbe)[:100], "warn")
    try:
        _msr_t = str(text or "") if ((not _external_profile()) and (_toolset_current() is None) and (not _fastpath_explicit_off()) and _toolset_allowed("sister")) else ""
        _msr_names = []
        for _nm0 in ("claude", "codex", "antigravity"):
            _rx0 = r"(?i)\b(?:antigravity|agy)\b" if _nm0 == "antigravity" else (r"(?i)\b%s\b" % _nm0)
            if re.search(_rx0, _msr_t):
                _msr_names.append(_nm0)
        _explicit_tool = bool(re.search(
            r"(?i)(alat\w*[\s`'\"]{0,6}sister|sister[\s`'\"]{0,6}alat|tool\s+[`'\"]?sister|"
            r"koristi\s+(?:svoj\s+)?alat\w*\s+[`'\"]?sister|pozovi\s+alat\w*\s+[`'\"]?sister|"
            r"preko\s+alata\s+[`'\"]?sister)", _msr_t))
        if (_msr_names and not _explicit_tool
                and re.search(r"(?i)\b(?:pitaj\w*|upitaj\w*|posalji|po[sš]alji|nek\w*|kazu|ka[zž]u|vrati|review|pregled\w*|misli\w*|sestre)\b", _msr_t)
                and not re.search(r"(?i)\b(?:napravi|napis\w*|popravi|izmijeni|dodaj|obri[sš]i|kreiraj|implementiraj)\b\s+\S+", _msr_t)):
            # SESTRE_CODE_CONTEXT_V1 (21.12.2026): Claude/Codex CLI can be on another host
            # (remote1) i ne vide workspace/out/... — zalijepi kod iz pomenutog foldera.
            _msr_q = _msr_t
            try:
                _mt0 = _msr_t
                _mx = re.search(r"(?is)\b(?:pitaj\w*|upitaj\w*)\s+(?:sestre\s+)?(?:claude|codex|antigravity|agy|gemini|claude\s*,\s*codex[^:]{0,50}?)\s*(?:,\s*(?:claude|codex|antigravity|agy|gemini))*(?:\s+(?:i|and)\s+(?:claude|codex|antigravity|agy|gemini))?\s+da\s+(.+)$", _mt0)
                if not _mx:
                    _mx = re.search(r"(?is)\b(?:pitaj\w*|upitaj\w*)\s+(?:sestre\s+)?(?:claude|codex|antigravity|agy)[^:]{0,60}:\s*(.+)$", _mt0)
                if _mx:
                    _msr_q = _mx.group(1).strip()
                _msr_q = re.sub(r"(?is)\.?\s*(?:vrati|posalji|po[sš]alji|daj)\s+mi\s+(?:sva\s+tri|oba|sve|svaki|svaka|njihove)\s+odgovor\w*\.?\s*$", "", _msr_q).strip()
                if _msr_q:
                    _msr_q = ("Odgovori direktno i samostalno na zadatak ispod. NE pitaj druge agente, "
                              "NE spominji sestre i NE pokreci alate ako nije potrebno.\n\nZADATAK: " + _msr_q)
            except Exception:
                _msr_q = _msr_t
            try:
                _mp = re.search(r"(/(?:opt|root|tmp|home)/[A-Za-z0-9_./-]+/?)", _msr_t)
                if _mp and os.path.isdir(_mp.group(1)):
                    _cpath = _mp.group(1)
                    _cfiles = []
                    _ctotal = 0
                    for _cr, _cd, _cf in os.walk(_cpath):
                        _cd[:] = [d for d in _cd if d not in (".git", "__pycache__", "node_modules", ".venv")]
                        for _cfn in sorted(_cf):
                            if not _cfn.endswith((".py", ".js", ".ts", ".sh", ".md")):
                                continue
                            try:
                                _ct = open(os.path.join(_cr, _cfn), "r", encoding="utf-8", errors="replace").read()
                            except Exception:
                                continue
                            _cfiles.append("--- %s ---\n%s" % (_cfn, _ct[:2200]))
                            _ctotal += len(_cfiles[-1])
                            if _ctotal > 5200:
                                break
                        if _ctotal > 5200:
                            break
                    if _cfiles:
                        _msr_q = ("Kratko (max 6 linija, bez koda) reci TACNO 2 stvari koje bi popravio na ovom kodu/servisu. "
                                  "Odgovori direktno, ne pitaj nikoga i ne spominji druge agente.\n\nKod:\n" + "\n\n".join(_cfiles)[:5600])
            except Exception:
                _msr_q = _msr_t
            def _msr_one(_nm):
                if _nm == "claude":
                    _rr = claude_ask(_msr_q, timeout=110)
                elif _nm == "antigravity":
                    _rr = _cli_sister("antigravity", _msr_q,
                                      timeout=int(os.environ.get("GAMA_SISTERS_PREROUTE_TMO", "160") or 160))
                else:
                    _rr = tool_codex(_msr_q, timeout=int(os.environ.get("GAMA_SISTERS_PREROUTE_TMO", "160") or 160))
                _tx = str((_rr or {}).get("out") or (_rr or {}).get("answer") or (_rr or {}).get("say") or (_rr or {}).get("text") or "").strip()
                if _nm == "codex" and not (_rr or {}).get("ok"):
                    try:
                        # gives a short review clearly marked as a substitute (not falsely as Codex).
                        try:
                            _lrf = llm_chat([{"role": "system", "content": "Ti si drugi reviewer (Codex zamjena). Kratko (max 6 linija, bez koda) navedi TACNO 2 stvari koje bi popravio na datom kodu. Odgovori direktno."},
                                             {"role": "user", "content": _msr_q}], tools=None, timeout=60)
                            _qtx = str((((_lrf or {}).get("message") or {}).get("content")) or "").strip()
                        except Exception:
                            _qtx = ""
                        if _qtx:
                            return {"engine": "codex", "ok": True, "out": _qtx[:3000], "fallback": "DeepSeek (Codex CLI nedostupan)",
                                    "err": "codex nedostupan (%s)" % str((_rr or {}).get("err") or "")[:80]}
                    except Exception:
                        pass
                return {"engine": _nm, "ok": bool((_rr or {}).get("ok") and _tx), "out": _tx[:3000], "err": str((_rr or {}).get("err") or "")[:200]}
            import concurrent.futures as _cfs
            import contextvars as _cvs
            _msr_res = {}
            with _cfs.ThreadPoolExecutor(max_workers=2) as _exs:
                _futs = {}
                for _nm in _msr_names:
                    _ctx_s = _cvs.copy_context()
                    _futs[_exs.submit(_ctx_s.run, _msr_one, _nm)] = _nm
                for _f in _cfs.as_completed(_futs, timeout=200):
                    _nm = _futs[_f]
                    try:
                        _msr_res[_nm] = _f.result()
                    except Exception as _se:
                        _msr_res[_nm] = {"engine": _nm, "ok": False, "out": "", "err": str(_se)[:160]}
            _msr_lines = []
            _msr_labels = {"claude": "Claude", "codex": "Codex", "antigravity": "Antigravity"}
            for _nm in _msr_names:
                _x = _msr_res.get(_nm) or {}
                if _x.get("ok"):
                    _lbl = _msr_labels.get(_nm, _nm.capitalize())
                    if _x.get("fallback"):
                        _lbl += " (zamjena %s)" % _x.get("fallback")
                    _msr_lines.append("%s:\n%s" % (_lbl, _x.get("out")))
                else:
                    _msr_lines.append("%s (nedostupan): %s" % (_msr_labels.get(_nm, _nm.capitalize()), _x.get("err") or "bez odgovora"))
            _msr_ok = any((_msr_res.get(_n) or {}).get("ok") for _n in _msr_names)
            if _msr_ok:
                _msr_say = "\n\n".join(_msr_lines)[:7000]
                log("SISTERS_PARALLEL_PREROUTE_V1: %s" % " ".join(
                    "%s=%s" % (_n, bool((_msr_res.get(_n) or {}).get("ok"))) for _n in _msr_names))
                return {"ok": True, "say": _msr_say, "steps": len(_msr_names), "engine": "agent", "delegated": True,
                        "fastpath": "sisters_parallel",
                        "trajectory": [{"tool": _n, "ok": bool((_msr_res.get(_n) or {}).get("ok"))} for _n in _msr_names]}
            log("SISTERS_PARALLEL_PREROUTE_V1: nijedna sestra nije odgovorila -> agent loop", "warn")
    except Exception as _msre:
        log("SISTERS_PARALLEL_PREROUTE_V1 skip: %s" % str(_msre)[:120], "warn")
    try:  # ORCHESTRATE_V1: svjez fastpath flag; orchestrate iskljucuje precice
        if getattr(_TL_FAST, "off", None) is not True:
            _TL_FAST.off = None
        if _orchestrate_intent(text):
            _TL_FAST.off = True
            log("ORCHESTRATE_V1: fastpaths OFF (agent plan)")
    except Exception:
        pass
    try:
        _lg0 = _lang_of_text(text, sid)
        try:
            import gama_lang as _GLg
        except Exception:
            _GLg = None
        if (not _external_profile()) and _re.match(r"(?i)^\s*(zdravo|cao|\u0107ao|hej|ej|dobar\s+dan|dobro\s+jutro|dobra\s+ve[c\u010d]er|halo|alo|hello|hi|hey|good\s+(?:morning|afternoon|evening)|greetings|yo)\s*[!.,?]*\s*$", text):
            return {"ok": True, "say": (_GLg.t(_lg0, "greet") if _GLg else "Zdravo! Tu sam — reci šta treba."), "steps": 0,
                    "engine": "greet", "fastpath": "greet", "trajectory": []}
        if (not _external_profile()) and _re.match(r"(?i)^\s*(hvala|hvala\s+ti|puno\s+hvala|hvala\s+puno|thanks|thank\s+you|thx|cheers|ok\s+hvala|super\s+hvala|much\s+appreciated)\s*[!.,?]*\s*$", text):
            return {"ok": True, "say": (_GLg.t(_lg0, "thanks") if _GLg else "Nema na čemu! Ako trebaš još nešto, tu sam."), "steps": 0,
                    "engine": "greet", "fastpath": "thanks", "trajectory": []}
        # BARE_KRENI_V1 (2026-12-14, audit AUD4: "de kreni" is 28.9 s, ok=false and HC nodeb calc)
        if (not _external_profile()) and (_re.match(r"(?i)^\s*(de\s+|ajde\s+|hajde\s+|amo\s+)?(kreni|po[c\u010d]ni|pocni|start|go|begin)\s*[!.,?]*\s*$", text) or _re.match(r"(?i)^\s*(let'?s\s+go|lets\s+go)\s*[!.,?]*\s*$", text)):
            return {"ok": True, "say": (_GLg.t(_lg0, "start_empty") if _GLg else "Šta da uradim? Reci konkretan zadatak (npr. koji fajl, koji grad, koji iznos)."),
                    "steps": 0, "engine": "clarify", "fastpath": "kreni_empty", "trajectory": []}
    except Exception:
        pass
    if not _external_profile():
        try:
            _cc0 = try_fast_context_calc(text)
            if _cc0:
                log("FASTPATH math_ctx")
                return _cc0
        except Exception:
            pass
        try:
            _cmp0 = try_fast_compare_prices(text)
            if _cmp0:
                log("FASTPATH compare_prices")
                return _cmp0
        except Exception:
            pass
    try:
        if _toolset_current() is not None:
            _TL_FAST.off = True
    except Exception:
        pass
    # BH_DECISION_L0_V1 (2026-11-13): 3-Gate Pre-Routing, Risk Assessment & DecisionEnvelope (<2ms, 0 LLM turnova).
    _l0_env = None
    try:
        import gama_decision_l0 as _D0
        if _D0.enabled() and not _external_profile():
            _l0_env = _D0.decide_request(
                text,
                sid=str(sid or "default"),
                profile=_profile(),
                hist_len=len(_sess_deque(sid)),
            )
            _l0_env["user_text"] = str(text or "")
            _set_cur_decision(_l0_env, sid=sid)  # GATE3_THREAD_V1: SID fallback za worker thread
            if _l0_env.get("verdict") == "deny" and not _profile_full():
                _rr0 = float(_l0_env.get("risk") or 0.95)
                log("BH_DECISION_L0_V1: blokiran (%s, risk %.2f)" % (_l0_env.get("reason"), _rr0))
                try:
                    import gama_evidence as _EV_D0
                    _eid0 = _EV_D0.record(
                        "risk",
                        {"risk": _rr0, "engine": "block", "decision_id": _l0_env.get("decision_id"), "decision_hash": _l0_env.get("decision_hash")},
                        tool="bh_decision_l0",
                        ok=False,
                        verdict="blocked",
                        sid=sid or "",
                        input_data=text,
                    )
                except Exception:
                    _eid0 = ""
                return {
                    "ok": False,
                    "say": "Cannot execute that task (dangerous/destructive action).",
                    "steps": 0,
                    "engine": "block",
                    "evidence_id": _eid0,
                    "decision_id": _l0_env.get("decision_id"),
                    "decision_hash": _l0_env.get("decision_hash"),
                    "trajectory": [{"tool": "route", "args": {"engine": "block", "risk": _rr0, "decision_id": _l0_env.get("decision_id")}, "ok": True}],
                }
    except Exception as _d0e:
        try:
            log("BH_DECISION_L0_V1 skip: %s" % str(_d0e)[:140])
        except Exception:
            pass
    try:
        if str(os.environ.get("GAMA_CODE_MODE", "0")).strip().lower() in ("1", "true", "yes", "on"):
            import gama_code_mode as _CM
            _cm_env = _CUR_DECISION_V.get() or {}
            _cm_tier = str((_cm_env or {}).get("tier") or "").upper()
            _cm_need = int(str(os.environ.get("GAMA_CODE_MODE_MIN_STEPS", "3")))
            _cm_text = str(text or "")
            # "first/then/at the end" NO LONGER triggers (it was swallowing analytics tasks -> "(executed)").
            _cm_multi = False
            try:
                if _intent_allows("code_work", text=_cm_text):
                    _cm_multi = True
            except Exception:
                pass
            if (not _cm_multi) or len(_cm_text) < 30:
                _cm_multi = False
            if _codegen_should(_cm_text):
                _cm_multi = False  # CODEGEN_PRIOR_V1: funkcija/klasa -> verified codegen, ne code_mode
            if _cm_multi and _cm_tier in ("READ", "DRAFT", "SEND", "IRREVERSIBLE") and _cm_tier not in ("SEND", "IRREVERSIBLE"):
                _cm_tools = all_tools()[:40]
                _cm_names = {str((t.get("function") or {}).get("name") or "") for t in _cm_tools}
                _cm_callbacks = None
                try:  # CODE_MODE_CALLBACKS_V1 (batch194): opt-in agent()/llm() helpers
                    from gama_core.agent.code_mode_callbacks import callbacks_for_harness as _cm_cbs
                    _cm_callbacks = _cm_cbs(_h_ctx)
                except Exception:
                    _cm_callbacks = None
                _cm_msgs = _CM.build_messages(text, _cm_tools, callbacks=_cm_callbacks)
                _cm_r = llm_chat(_cm_msgs, tools=None, timeout=45, temperature=0.0)
                _cm_code = ((_cm_r or {}).get("message") or {}).get("content") or ""
                try:
                    _cm_code = _CM.clean_code(_cm_code)
                except Exception:
                    _cm_code = _cm_code.strip()
                # CODE_SANITIZE_V1 (2026-11-24): model zna ubaciti box-drawing/smart quotes -> SyntaxError
                try:
                    _cm_code = "".join(ch for ch in _cm_code if not (0x2500 <= ord(ch) <= 0x257F))
                    _cm_code = (_cm_code.replace("\u201c", '"').replace("\u201d", '"')
                                .replace("\u2018", "'").replace("\u2019", "'")
                                .replace("\u00a0", " ").replace("\u200b", ""))
                except Exception:
                    pass
                _cm_out = _CM.run(_cm_code, _cm_names,
                                  lambda _n, _a: exec_tool(_n, _a),
                                  tools=_cm_tools, callbacks=_cm_callbacks)
                _cm_txt = str(_cm_out.get("output") or "").strip()
                _cm_calls = [c for c in (_cm_out.get("calls") or []) if isinstance(c, dict)]
                _cm_allblk = bool(_cm_calls) and all(c.get("blocked") for c in _cm_calls)
                _cm_errtxt = (("blocked': 'sigil" in _cm_txt) or ("policy deny" in _cm_txt)
                              or bool(_re.search(r"(?:_ref=|_sha256=|_paged=|^ok=(?:True|False),)", _cm_txt)))
                if _cm_allblk or _cm_errtxt:
                    log("CODE_MODE_BLOCKED_FALLBACK_V1: blk=%s errtxt=%s -> agent loop" % (_cm_allblk, _cm_errtxt))
                elif _cm_out.get("ok") and _cm_out.get("calls") and _cm_txt and _cm_txt != "(izvrseno)":
                    try:
                        _cm_txt = _cm_strip_receipts(_cm_txt)
                        _cm_txt = _re.sub(r"'(node|cwd|cached|attempts|verified)': [^,}]+,\s*", "", _cm_txt)
                        _cm_txt = _re.sub(r"'_ts': [0-9.]+,?", "", _cm_txt)
                        _cm_txt = _re.sub(r",\s*\)", ")", _cm_txt)
                        _cm_txt = _re.sub(r"\n{3,}", "\n\n", _cm_txt).strip() or "(izvrseno)"
                    except Exception:
                        pass
                    log("CODE_MODE_V1: %d poziva, %s ms" % (len(_cm_out["calls"]), _cm_out.get("ms")))
                    return {"ok": True, "say": _cm_txt or "(izvrseno)",
                            "steps": len(_cm_out["calls"]), "engine": "code_mode",
                            "trajectory": _cm_out["calls"]}
                log("CODE_MODE_V1 fallback: %s" % str(_cm_out.get("err"))[:120])
    except Exception as _cme:
        try:
            log("CODE_MODE_V1 skip: %s" % str(_cme)[:120])
        except Exception:
            pass
    # SHADOW_HOOK_V1 (2026-11-15): read-only observability (ne mijenja tok), async embed.
    try:
        if (not _external_profile()) and str(os.environ.get("GAMA_SHADOW", "1")).strip().lower() not in ("0", "false", "off", "no"):
            import gama_shadow as _SH
            _SH.shadow_hook(text, sid=str(sid or ""))
    except Exception:
        pass
    # STRUCTURED_SHORTCIRCUIT_V1 (2026-11-14): deterministic response without a single LLM token.
    # SC_CANARY_RAMP_V1 (2026-11-15): postepeno ukljucivanje — GAMA_SC_RAMP=0..100 (default 100).
    try:
        _ramp = int(str(os.environ.get("GAMA_SC_RAMP", "100")).strip() or "100")
    except Exception:
        _ramp = 100
    try:
        try:
            _early_zapamti_capture(text, sid)
        except Exception:
            pass
        _sc_candidate = _structured_shortcircuit(text) if ((not _fastpath_off()) or _sc_is_time_date(text)) else None  # ALL_FASTPATH_GATE_V1
        if isinstance(_sc_candidate, dict) and _sc_candidate.get("ok"):
            _go = True
            if 0 <= _ramp < 100:
                import hashlib as _hlr
                _bucket = int(_hlr.sha256((str(sid or "") + "|" + _sc_candidate.get("shortcircuit", "")).encode()).hexdigest()[:4], 16) % 100
                _go = _bucket < _ramp
            if _go:
                return _sc_candidate
            try:
                log("SC_CANARY_RAMP: preskocen %s (ramp=%d%%)" % (_sc_candidate.get("shortcircuit"), _ramp))
            except Exception:
                pass
    except Exception as _sce0:
        try:
            log("STRUCTURED_SHORTCIRCUIT_V1 skip: %s" % str(_sce0)[:120], "warn")
        except Exception:
            pass
    # VAST_MODELS_EARLY_V1: live Vast state must beat chat-only/introspect.
    try:
        _vm0 = try_fast_vast_models(text) if not _fastpath_off() else None
        if _vm0 is not None:
            log("FASTPATH vast_models early")
            return _vm0
    except Exception as _vme0:
        try: log("VAST_MODELS_EARLY greska: %s" % _vme0)
        except Exception: pass
    # READ_FASTPATH_V1: safe explicit file reads do not need an LLM/tool-format retry.
    try:
        _rf = try_fast_read_text(text) if not _fastpath_off() else None
        if _rf is not None:
            log("FASTPATH read_file")
            return _rf
    except Exception as _rfe:
        try: log("READ_FASTPATH greska: %s" % _rfe)
        except Exception: pass
    try:  # EVAL_INTENT_GUARD_V1 (2026-11-11): ciljani guardovi za eval padove
        _eg = eval_intent_guard(text, sid) if not _fastpath_off() else None
        if _eg:
            log("EVAL_INTENT_GUARD: " + str(_eg.get("fastpath")))
            return _eg
    except Exception as _ege:
        log("EVAL_INTENT_GUARD greska: %s" % str(_ege)[:160], "warn")
    try:  # CODETASK_NO_FASTPATH_V1
        _TL_FAST.cur_text = str(text or "")
    except Exception:
        pass
    # CHAT_LLM_ONLY_EARLY_V1: conversation before ANY deterministic fastpath.
    try:
        if (not _agent_first()) and _chat_only(text) and not (_re.match(r"^\s*(nastavi|continue|nastavi od|gde si stao|gdje si stao)\b", str(text), _re.I) and _jr_tail(sid, 1)):
            _hist0 = _sess_deque(sid)
            _cm0 = [{"role": "system", "content": _chat_sys_prompt(text)}]
            try:  # RESUME_V1 (chat grana)
                if _re.match(r"^\s*(nastavi|continue|nastavi od|gde si stao|gdje si stao)\b", str(text), _re.I):
                    _jt0 = _jr_tail(sid, 8)
                    if _jt0:
                        _cm0.append({"role": "system", "content": "NASTAVAK (zadnji koraci iz ove sesije; NE ponavljaj zavrsene):\n" + _jt0})
                        log("RESUME_V1: sid=%s lines=%d" % (str(sid)[:40], _jt0.count("\n") + 1))
            except Exception:
                pass
            try:
                _sf0 = _sid_fact_get(sid)
                if _sf0:
                    _cm0.append({"role": "system", "content": "SESIJSKI PODACI (korisnik je rekao da zapamtis; ovo su cinjenice ove sesije; koristi ih tacno, ne odbijaj i ne trazi alate za njih; ako ima vise verzija, NAJNOVIJI je vazeci a stariji je historija): " + " | ".join(_sf0[-30:])})
            except Exception:
                pass
            # MEMORY_PACK_IN_CHAT_V1 (2026-12-14, nalaz T_MEMORY_CODE: chat-only grane nikad
            try:
                _mp_c0 = _memory_pack(str(text), sid=sid)
                if _mp_c0:
                    _cm0.insert(1, {"role": "system", "content": _mp_c0})
            except Exception:
                pass
            for _hm0 in _hist_for_model(sid, keep=None, max_chars=4000):
                _cm0.append(_hm0)
            _cm0.append({"role": "user", "content": str(text)})
            def _co0(_d):
                try:
                    emit_event({"type": "gama_text", "text": _d})
                except Exception:
                    pass
            _cr0 = llm_chat_stream(_cm0, timeout=int(os.environ.get("GAMA_CHAT_ONLY_TIMEOUT", "45")), on_content=_co0)
            _cs0 = ((_cr0.get("message") or {}).get("content") or "").strip()
            if (not _agent_first()) and _cs0 and not _is_code_task(text) and not _is_sysfact(text) and not _chat_only_answer_bad(_cs0) and not (len(_cs0) <= 160 and (_re.search(r"[:：]\s*$", _cs0) or _re.search(r"(provjeravam|pokre[cć]em|sacekaj|sačekaj|preko\s+`?run`?)", _cs0, _re.I))):
                try:
                    _hu0 = _hist_store_utext(sid, text)
                    if not (_hist0 and str(_hist0[-1].get("role") or "") == "user"
                            and _hist_sig(_hist0[-1].get("content")) == _hist_sig(_hu0)):
                        _hist0.append({"role": "user", "content": _hu0})
                    _hist0.append({"role": "assistant", "content": _cs0})
                except Exception:
                    pass
                log("CHAT_LLM_ONLY_EARLY_V1 chars=%d via=%s" % (len(_cs0), _cr0.get("via")))
                return {"ok": True, "say": _cs0, "steps": 1, "engine": "chat", "via": _cr0.get("via"), "trajectory": []}
    except Exception as _ce0:
        try: log("CHAT_LLM_ONLY_EARLY_V1 skip: %s" % str(_ce0)[:140])
        except Exception: pass
    try:
        _CUR_USER_V.set(text)
        _CUR_SID_V.set(sid)
        if (not _external_profile()) and _NO_LIMIT_RE.search(str(text or "")):
            _grant_set(sid)

    except Exception:
        pass
    try:
        _MULTI_CTX[0] = bool(not _single_intent(text))
        _CUR_MULTI_V.set(bool(_MULTI_CTX[0]))
    except Exception:
        _MULTI_CTX[0] = False  # ACTION_GATE_V1: kontekst trenutnog zahtjeva
    try:
        if _profile_full() or _product_desktop():
            raise StopIteration
        import gama_router2 as _R2f
        _rf = _R2f.classify(text)
        if _rf.get("engine") == "block":
            _rr = float(_rf.get("risk") or 0.0)
            log("RISK_GATE_FIRST_V2: blokiran (risk %.2f)" % _rr)
            try:
                import gama_evidence as _EV0
                _eid = _EV0.record("risk", {"risk": _rr, "engine": "block"}, tool="router2",
                                   ok=False, verdict="blocked", sid=sid or "", input_data=text)
            except Exception:
                _eid = ""
            return {"ok": False, "say": "Cannot execute that task (dangerous/destructive action).",
                    "steps": 0, "engine": "block", "evidence_id": _eid,
                    "trajectory": [{"tool": "route", "args": {"engine": "block", "risk": _rr}, "ok": True}]}
    except Exception:
        pass
    try:
        if _toolset_current():
            _TL_FAST.off = True
            log("TOOLSET_V1: fastpathovi iskljuceni za ovaj zahtjev (allowlist aktivan)")
    except Exception:
        pass
    try:
        _ss = try_fast_session_send(text) if not _fastpath_off() else None
        if _ss:
            log("SESSION_SEND_FP_V1: %s" % ("ok" if _ss.get("ok") else "fail"))
            return _ss
    except Exception as _sse:
        log("SESSION_SEND_FP_V1 greska: %s" % _sse, "error")
    try:
        _scl = try_fast_schedule_list(text) if not _fastpath_off() else None
        if _scl:
            log("SCHEDULE_LIST_FP_V1: count=%s" % str(_scl.get("say", ""))[:60])
            return _scl
    except Exception as _scle:
        log("SCHEDULE_LIST_FP_V1 greska: %s" % _scle, "error")
    try:
        _sca = try_fast_schedule_add(text) if not _fastpath_off() else None
        if _sca:
            log("SCHEDULE_ADD_FP_V1: %s" % ("ok" if _sca.get("ok") else "fail"))
            return _sca
    except Exception as _scae:
        log("SCHEDULE_ADD_FP_V1 greska: %s" % _scae, "error")
    # ROUTER_V2 (2026-10-15): precise fastpath FIRST (without false triggering)
    try:
        try:
            _fu = None if (_chat_only(text) or _fastpath_off()) else fastpath_unified(text, sid)
            if _fu:
                log("FASTPATH_UNIFIED: " + str(_fu.get("fastpath") or _fu.get("engine")))
                return _fu
        except Exception as _fue:
            log("FASTPATH_UNIFIED greska: " + str(_fue), "error")
        try:
            _rv = _route_v2(text) if (_single_intent(text) and not _fastpath_off()) else None
        except Exception:
            _rv = None
        if _rv:
            log("ROUTER_V2: " + str(_rv.get("fastpath") or _rv.get("engine")))
            return _rv
    except Exception:
        pass
    try:
        _rp = _re.sub(r"^\s*koristi\s+\w+\s+alat\s*:\s*", "", str(text), flags=_re.I)
        _rl = str(_typo_fix(text)).lower()
        if (_toolset_current() is None and not _fastpath_off()
                and _single_intent(text)
                and _re.search(r"\b(kup(ac|aca|c|ci)|korisnik\w*)", _rl)
                and _re.search(r"\b(koliko|broj|count)\b", _rl)
                and _re.search(r"\b(appdb|appdb2|appdb3|appdb4|sql|baz\w*)", _rl)):
            _sr = _local_sql("SELECT COUNT(*) c FROM customers", _db_from_text(text))
            if _sr and _sr.get("ok") and _sr.get("rows"):
                return {"ok": True, "say": "Kupaca u %s: %s" % (_db_from_text(text), _sr["rows"][0][0]),
                        "steps": 1, "fastpath": "sql_count", "engine": "sql_count",
                        "verified": True,
                        "trajectory": [{"tool": "sql", "ok": True,
                                        "args": {"query": "SELECT COUNT(*) c FROM customers"}}]}
            return {"ok": False, "say": "SQL trenutno nedostupan (kupci).", "err": "sql_unavailable", "steps": 1, "fastpath": "sql_count"}
        if _single_intent(text) and _toolset_current() is None and not _fastpath_off():
            for _rfn in (try_fast_sistem, try_fast_doc, try_fast_ponuda_info, try_fast_price_change_ask, try_fast_ponuda):
                try:
                    _rr = _rfn(_rp)
                except Exception:
                    _rr = None
                if _rr and _rr.get("ok"):
                    log("FASTPATH_TOP %s" % getattr(_rfn, "__name__", "?"))
                    return _rr
    except Exception:
        pass
    try:
        _tf = _fix_typos(text)
        if _tf != text:
            log("TYPO_FIX_V1: %s -> %s" % (text[:40], _tf[:40]))
            text = _tf
        if len(text) <= 56 and _garbled(text):
            _lf = _llm_fix_intent(text)
            if _lf != text:
                log("LLM_FIX_INTENT_V1: %s -> %s" % (text[:40], _lf[:40]))
                text = _lf
    except Exception:
        pass
    try:
        if (not _fastpath_off()) and (_toolset_current() is None) and _SHOT_DESC_RE.search(str(text)) and _SHOT_ASK_RE.search(str(text)) \
           and not _re.search(r"(samo\s+snim|samo\s+slik|bez\s+opisa)", str(text), _re.I):
            _sd = _shot_describe_fast(text)
            log("SHOT_DESC_CAP_V1: %s" % ("ok" if _sd.get("ok") else "fail"))
            return _sd
    except Exception as _sde:
        log("SHOT_DESC_CAP_V1 greska: %s" % _sde, "error")
    _RES_MODE = None
    try:
        _mm = _re.match(r"^\s*(fast|deep|brzo|dubinski|duboko)\s*[:]\s*(.+)$", str(text), _re.I)
        if _mm:
            _RES_MODE = "deep" if _mm.group(1).lower() in ("deep", "dubinski", "duboko") else "fast"
            text = _mm.group(2).strip()
            log("RES_MODE_SWITCH_V1: mode=%s" % _RES_MODE)
    except Exception:
        pass
    try:
        _c1 = str(text).strip(); _cl = _c1.lower()
        if (not _fastpath_off()) and (_toolset_current() is None) and _c1 and len(_cl) <= 90 and _re.match(r"^(fleet|remote|hc|inventory|inventar|who|screenshot|skrinsjot|shot|provjeri remote|ko je online|status remote|gama\s+(who|nodes|fleet|remote)\b)", _cl):
            _nds = node_hits(_c1); _nd = _nds[0] if _nds else ""
            if ("inventar" in _cl) or ("inventory" in _cl):
                _r = exec_tool("hc", {"host": _nd, "cmd": "inventory"}) if _nd else (fleet_status() or {})
                log("FAST_CMD_V1: inventory " + str(_nd))
                _rok = bool(isinstance(_r, dict) and _r.get("ok") is not False and not _r.get("denied"))
                return {"ok": _rok, "say": "Inventory " + (_nd or "remote") + ":" + chr(10) + json.dumps(_r, ensure_ascii=False)[:900], "steps": 1, "engine": "fast-cmd"}
            if (("screenshot" in _cl) or ("skrinsjot" in _cl) or ("shot" in _cl)) and _nd:
                _b64 = ""
                try:
                    _b64 = _deep_b64(exec_tool("hc", {"host": _nd, "cmd": "screenshot_b64"}))
                except Exception:
                    _b64 = ""
                log("FAST_CMD_V1: shot " + str(_nd))
                if _b64:
                    try:
                        import base64 as _bm
                        _p = os.path.join(DATA_DIR, "out", "shot_%s.png" % _nd)
                        with open(_p, "wb") as _f:
                            _f.write(_bm.b64decode(_b64))
                        if os.path.getsize(_p) > 1000:
                            return {"ok": True, "say": "Skrinsjot ekrana: **%s**\n[FILE: %s]" % (_nd, _p), "steps": 1, "engine": "fast-cmd", "file": _p}
                    except Exception:
                        pass
                return {"ok": False, "say": "Screenshot from **%s** failed (node unavailable/blocked \u2014 e.g. ESET on dispatcher)." % _nd, "err": "screenshot_failed", "steps": 1, "engine": "fast-cmd"}
            if ((not _nd) and (_cl.split()[0] in ("who", "fleet", "remote", "hc") or _re.match(r"^gama\s+(who|nodes|fleet|remote)\b", _cl))) or ("remote" in _cl) or ("online" in _cl) or ("status remote" in _cl):
                _fs = fleet_status() or {}; _res = _fs.get("cvorovi") or _fs.get("results") or _fs.get("nodes") or {}
                _act = _fs.get("active") or [k for k, v in _res.items() if isinstance(v, dict) and not v.get("offline")]
                _on = [k for k, v in _res.items() if isinstance(v, dict) and v.get("ok")]
                _show = _on if len(_on) >= 5 else (_act or list(_res.keys()))
                _fl = _fs.get("fails") or []
                log("FAST_CMD_V1: fleet_status " + str(len(_on)))
                return {"ok": True, "say": "remote: " + str(_fs.get("online", len(_on))) + "/" + str(_fs.get("ukupno", len(_act))) + " online: " + ", ".join(_show) + ("  |  offline: " + ", ".join(_fl) if _fl else ""), "steps": 1, "engine": "fast-cmd", "trajectory": [{"tool": "fleet_status", "ok": True}]}
    except Exception as _ce:
        log("FAST_CMD_V1 greska: " + str(_ce), "error")
    try:
        for _rfn in ((try_fast_sistem, try_fast_doc) if not _fastpath_off() else ()):
            try:
                _rr = _rfn(text)
            except Exception:
                _rr = None
            if _rr and _rr.get("ok"):
                log("FASTPATH %s (raw)" % getattr(_rfn, "__name__", "?"))
                return _rr
    except Exception:
        pass
    try:
        _tr = try_fast_translate(text) if not _fastpath_off() else None
        if _tr and _tr.get("ok"):
            log("FASTPATH try_fast_translate to=%s via=%s" % (_tr.get("to"), _tr.get("via")))
            return dict(_tr, steps=1)
    except Exception as _tre:
        log("try_fast_translate greska: %s" % _tre, "error")
    try:
        _fal = str(text).strip().lower()
        if (not _fastpath_off()) and len(_fal) <= 140 and _re.search(r"(fleet|remote|remote)", _fal) and _re.search(r"(agent|agenti|subagent|subagenti|pusti|lista|listu)", _fal):
            _fs = fleet_status() or {}
            _res = _fs.get("cvorovi") or _fs.get("results") or _fs.get("nodes") or {}
            _on = [k for k, v in _res.items() if isinstance(v, dict) and v.get("ok")]
            _fl = _fs.get("fails") or []
            _n_on = _fs.get("online", len(_on))
            _n_all = _fs.get("ukupno", len(_res))
            _say = "remote: %s/%s online \u2014 %s" % (_n_on, _n_all, ", ".join(_on) if _on else "nema")
            if _fl:
                _say += "; fails: " + ", ".join(_fl)
            log("FLEET_AGENTS_FP_V1 online=%s/%s" % (_n_on, _n_all))
            return {"ok": True, "say": _say, "steps": 1, "engine": "fast-cmd", "fastpath": "fleet_agents"}
    except Exception as _fae:
        log("FLEET_AGENTS_FP_V1 greska: " + str(_fae), "error")
    # AGENTS_LIST_CAP_V1 (2026-10-21, T_sys #10): hard deadline 18s; never oc_ask/LLM (was 199s).
    try:
        _agl = str(text).strip().lower()
        if (not _fastpath_off()) and len(_agl) <= 120 and _re.search(r"\b(koji|koja|koje|koliko|lista|listu|pokazi|prikazi)\b", _agl) and _re.search(r"\b(agenti|agente|agenata|agent|sestre|sestara|subagente|subagenata)\b", _agl):
            import threading as _atl
            _abox = {}

            def _awork():
                try:
                    _bm = brain_map() or {}
                    _sis = [n for n, v in (_bm.get("sisters") or {}).items() if v]
                    _fs2 = fleet_status() or {}
                    _abox["r"] = (_sis, _fs2)
                except Exception as _e:
                    _abox["e"] = str(_e)[:120]

            _at = _atl.Thread(target=_awork, daemon=True)
            _at.start()
            _at.join(18.0)
            if _at.is_alive() or _abox.get("e") or not _abox.get("r"):
                import shutil as _sh2
                _sis = [n for n in ("opencode", "claude", "codex", "dsh", "openhands", "gemini",
                                    "qwen", "kilo", "crush", "goose", "grok", "vertex-gen") if _sh2.which(n)]
                log("AGENTS_LIST_CAP_V1: fallback static (timeout/err)")
                return {"ok": True, "steps": 1, "engine": "fast-cmd", "fastpath": "agents_list_static",
                        "say": "Agents (sisters): %s. Fleet: check aborted after 18s — say 'status remote' for the exact count." % (", ".join(_sis) or "nijedna CLI sestra nije instalirana")}
            _sis, _fs2 = _abox["r"]
            _res2 = _fs2.get("cvorovi") or _fs2.get("results") or _fs2.get("nodes") or {}
            _on2 = [k for k, v in _res2.items() if isinstance(v, dict) and v.get("ok")]
            _say2 = "Agenti (sestre): %s. remote: %s/%s online \u2014 %s" % (
                ", ".join(_sis) if _sis else "nijedna CLI sestra nije instalirana",
                _fs2.get("online", len(_on2)), _fs2.get("ukupno", len(_res2)), ", ".join(_on2))
            log("AGENTS_LIST_FP_V1 sisters=%d online=%d" % (len(_sis), len(_on2)))
            return {"ok": True, "say": _say2, "steps": 1, "engine": "fast-cmd", "fastpath": "agents_list"}
    except Exception as _age:
        log("AGENTS_LIST_FP_V1 greska: " + str(_age), "error")
    try:
        _snl = _folda(str(text).lower())
        _sn_local = _re.search(
            r"(/[A-Za-z0-9_.\-]+){2,}"
            r"|\.(py|js|ts|jsx|tsx|md|json|ya?ml|txt|csv|pdf|xls|xlsx|doc|docx|go|rs|c|h|cpp|java|sql|sh|html)\b"
            r"|\b(procita|procitaj|zapis|napravi|promijeni|uredi|obrisi|preimenuj|test|pytest|grep|fajl|datotek|direktorij|folder|repo|skripta|kod|kodni)\w*"
            r"|\bsta radi\S*\b|\bobjasni\S*\b", _snl)
        _sn_news = _re.search(r"(novitet|novost|novosti|ima\s+novo|nove\s+\w{0,12}\s+(?:skill|mcp|plugin|alat)|"
                              r"najnovije\s+\w{0,12}\s+(?:skill|mcp|plugin|alat)|latest\s+(?:mcp|skill|agent|plugin))", _snl)
        _sn_topic = _re.search(r"(skill|mcp|model\s+context|vjest|plugin|alat|tool)", _snl)
        if (not _external_profile()) and (_toolset_current() is None) and _sn_news and _sn_topic and not _sn_local:
            _cache = vars(harness).setdefault("_SN_NEWS_CACHE", {"t": 0.0, "v": None})
            if _cache.get("v") and (time.time() - float(_cache.get("t") or 0)) < 600:
                _sn = _cache["v"]
            else:
                _queries = ["new MCP servers 2026", "Model Context Protocol news 2026", "new AI agent skills SKILL.md 2026"]
                _hits, _seen, _traj = [], set(), []
                for _q in _queries:
                    try:
                        _wr = web_search(_q, 5)
                        _traj.append({"tool": "web_search", "args": {"q": _q}, "ok": bool(isinstance(_wr, dict) and _wr.get("ok"))})
                        for _it in ((_wr or {}).get("results") or []):
                            _u = str(_it.get("url") or "")
                            if not _u or _u in _seen:
                                continue
                            _seen.add(_u)
                            _hits.append({"url": _u, "title": str(_it.get("title") or "")[:160],
                                          "snippet": str(_it.get("snippet") or "")[:320], "src": _it.get("src") or "web"})
                    except Exception as _we:
                        _traj.append({"tool": "web_search", "args": {"q": _q}, "ok": False, "err": str(_we)[:120]})
                _mcp_n = _mcp_t = 0
                try:
                    _mg = _MCPM[0]
                    if _mcp_is_mgr(_mg):
                        _mst = _mg.status() or {}
                        _mcp_n = len(_mst)
                        _mcp_t = sum(int((v or {}).get("tools") or 0) for v in _mst.values() if isinstance(v, dict))
                except Exception:
                    pass
                _skills_n = 0
                try:
                    _skill_dirs = []
                    for _base in ("~/.agents/skills", "~/.config/opencode/skills", "~/.claude/skills"):
                        for _root, _dirs, _files in os.walk(os.path.expanduser(_base), followlinks=True):
                            if "SKILL.md" in _files:
                                _skill_dirs.append(os.path.realpath(_root))
                    _skills_n = len(set(_skill_dirs))
                except Exception:
                    pass
                _lines = []
                if _hits:
                    _lines.append("Noviteti sa weba:")
                    for _h in _hits[:8]:
                        _lines.append("- %s — %s\n  %s" % (_h["title"] or _h["url"], _h["url"], _h["snippet"]))
                else:
                    _lines.append("Web pretraga nije vratila rezultate (pokušao sam 3 upita).")
                _lines.append("")
                _lines.append("Lokalno stanje: **%d skillova**, **%d MCP servera**, **%d MCP alata**." % (_skills_n, _mcp_n, _mcp_t))
                _lines.append("Izvori: web_search (Serper/DDG fallback) + lokalni inventar.")
                _sn = {"ok": True, "say": "\n".join(_lines), "steps": len(_traj) + 1, "engine": "research",
                       "fastpath": "skills_mcp_news", "verified": bool(_hits), "trajectory": _traj,
                       "skills": _skills_n, "mcp_servers": _mcp_n, "mcp_tools": _mcp_t}
                _cache.update({"t": time.time(), "v": _sn})
            log("SKILLS_MCP_NEWS_FP_V1 hits=%d skills=%s mcp=%s" % (len(_sn.get("trajectory") or []), _sn.get("skills"), _sn.get("mcp_servers")))
            return _sn
    except Exception as _sne:
        log("SKILLS_MCP_NEWS_FP_V1 greska: %s" % str(_sne)[:160], "warning")
    # FAST_CHAT_V2 (2026-10-14): short conversation -> ONE LLM call (no plan-first / tool-loop)
    try:
        _lt = str(text).strip().lower()
        _has_hist = len(_sess_deque(sid)) > 0
        _is_cont = _has_hist and ((len(_lt) <= 12) or bool(_re.fullmatch(r"(ok|da|ne|nastavi|dalje|g)[\s!.]*", _lt)))
        _fc_histn = len(_sess_deque(sid))
        if ((not _agent_first()) and _fc_histn <= 2 and os.environ.get("GAMA_FAST_CHAT", "1") == "1" and not _re.search(r"(flot|ma[sš]in|[cč]vor|link|vo[dđ]a|memorij|kiss|sistem|gamacode|gamai|server|[cć]vor|skill|vje[sš]t|person|kupc|cijen|baz|alat|provajd|provider|token|ko si|identitet|benchmark|plugin|mo[z\u017e]e|nastavi|local|sshca|efp|cluster|remote1|certifik|cert\b|hc\b|hcd\b|changelog|a[z\u017e]urir)", _lt) and 0 < len(_lt) <= 60 and not _re.search(
                r"(sql|baza|kupac|artikl|ponud|faktur|ra[c\u010d]un|mail|email|po[s\u0161]alj|napravi|kreiraj|otvori|pokreni|dokument|word|excel|pdf|slik|video|glazb|prevedi|izvje|dodaj|unesi|obri[s\u0161]i|instaliraj|provjeri|koliko|koristi|alata|alati|fleet|\bhc\b|shell|\brun\b|skript|python|dag|swarm|rabat|popust|marz|mar\u017e|pdv|kurs|procenat|posto|kalkul)",
                _lt)):
            _fc_sys = ("Ti si GAMACODE, GAMA vo\u0111a. Odgovaraj kratko, toplo, na bosanskom (ijekavica, latinica). CINJENICE o nasem sistemu (ne izmisljaj drugo): mi smo gamAI/GAMACODE (ne the company javno); glavni link je " + _gamacode_web_url() + " ; remote (cvorovi): workstation, server, nodeb, kuca, remote1, nodel3, localnode, vast, gcp, moto, noderd (+tablet). Za tacan broj online pozovi fleet_status. NEMOJ izmisljati linkove (gamacode.com NE postoji).")
            if not _profile_business():  # GAMA_PROFILE_V1: short conversation in code/general profile without business context
                _fc_sys = _sys_prompt()
            _fc_msgs = [{"role": "system", "content": _fc_sys}]
            try:
                for _hm in _hist_for_model(sid, keep=None, max_chars=1200):  # CTX_HIST_V1
                    _fc_msgs.append(_hm)
            except Exception:
                pass
            if _is_cont:  # short follow-up: no greeting, continue from the last topic
                _fc_msgs.append({"role": "system", "content": "NASTAVAK RAZGOVORA: korisnik pise kratko ('%s'). NE pozdravljaj ponovo i ne predstavljaj se. ZABRANJENO je zapoceti sa 'Tu sam', 'Zdravo', 'Cao', 'Hej', 'Dobar dan'. Odgovori kratko (1-2 recenice), nadovezi se na zadnju temu iz historije i konkretno nastavi; ako je zadatak zavrsen, predlozi sljedeci konkretan korak (ne pitaj prazno 'sta dalje')." % str(text).strip()[:40]})
            _fc_msgs.append({"role": "user", "content": text})
            _budget_begin()
            _sbfc = _session_budget_exceeded(sid)
            if _sbfc:
                try:
                    log("SESSION_BUDGET_V1: fast-chat prekid sid=%s cost=%.6f limit=%.6f" % (
                        str(sid)[:60], _sbfc.get("session_cost_usd") or 0, _sbfc.get("limit") or 0))
                except Exception:
                    pass
                _sbfc.update({"say": "Stopped due to session budget (%.6f USD > %.6f USD in the last 24h)." % (
                    _sbfc.get("session_cost_usd") or 0, _sbfc.get("limit") or 0),
                    "steps": 1, "engine": "fast-chat", "trajectory": []})
                return _sbfc
            def _fc_on(_d):
                try:
                    emit_event({"type": "gama_text", "text": _d})
                except Exception:
                    pass
            _fc = llm_chat_stream(_fc_msgs, timeout=25, on_content=_fc_on)
            if not _fc.get("ok"):
                _fc = llm_chat(_fc_msgs, timeout=25)
            _bxfc = _budget_exceeded()
            if _bxfc:
                try:
                    log("BUDGET_CAP_V1: fast-chat prekid (%s) spent=%.6f USD limit=%.6f tokens=%d/%d" % (
                        _bxfc.get("budget"), _bxfc.get("spent_usd") or 0, _bxfc.get("limit_usd") or 0,
                        _bxfc.get("tokens") or 0, _bxfc.get("limit_tokens") or 0))
                except Exception:
                    pass
                _bxfc.update({"say": "Stopped due to budget (%.6f USD > %.6f USD, tokens %d/%d)." % (
                    _bxfc.get("spent_usd") or 0, _bxfc.get("limit_usd") or 0,
                    _bxfc.get("tokens") or 0, _bxfc.get("limit_tokens") or 0),
                    "steps": 1, "engine": "fast-chat", "trajectory": []})
                return _bxfc
            if _fc.get("ok"):
                _say = ((_fc.get("message") or {}).get("content") or "").strip()
                if _say:
                    _badfc = bool(_re.search(r'(?is)"tool_calls"\s*:|^\s*(run|hc\s|gama\s|bash\s|curl\s|python3?\s)|\[FILE:', _say))
                    if _badfc:
                        log("FAST_CHAT_QUALITY_V1: odbijen odgovor (tool-call/komanda u tekstu)")
                    else:
                        if _is_cont:
                            _say = _strip_greeting(_say)
                        log("FAST_CHAT_V2: 1 poziv via=%s hist=%d cont=%s" % (_fc.get("via"), len(_fc_msgs) - 2, _is_cont))
                        return {"ok": True, "say": _say, "steps": 1, "engine": "fast-chat", "via": _fc.get("via")}
    except Exception:
        pass
    _model = _TIER_MODEL.get(str(model).lower(), model) if model else None
    try:  # CODE_MODEL_V1 (2026-11-24): kod zadaci idu na jaci model (v4-pro); chat ostaje flash.
        _ovr_cm = None
        try:
            _ovr_cm = _model_override_get()
        except Exception:
            _ovr_cm = None
        if (not model or str(model).strip().lower() in ("auto", "default", "none")) and _code_like(text) and not _ovr_cm:  # MODEL_OVERRIDE_WINS_CODE_MODEL_V1
            _cmdl = str(os.environ.get("GAMA_CODE_MODEL", "") or "").strip()
            if not _cmdl:
                # CODE_MODEL_FAST_V1: prosti zadaci -> chat (1-2s/korak), slozeni -> pro
                _hard = bool(_re.search(r"(?i)(refaktor|refactor|arhitekt|migraci|multi|cijel|repo|endpoint|\bapi\b|optimiz|perform|paralel|distribu)", str(text)))
                _nfiles = len(_re.findall(r"/\S+\.(?:py|js|ts|tsx|jsx|go|rs|java|rb|php|cs|c|cpp|h|sql|sh)\b|\b[\w./-]+\.(?:py|js|ts|tsx|go|rs|java|rb|php|cs|c|cpp|h|sql|sh)\b", str(text)))
                # CODE_MODEL_THINK_V1 (2026-12-13): simple code tasks were going to
                # deepseek-chat = NON-THINKING. A/B (AB_THINKING.md): thinking 9/10 vs 5/10.
                _cmdl = _sane_model("deepseek/deepseek-flash")
                try:  # PROVIDER_PIN_V1: postuj GAMA_PROV_ALLOWED (npr. deepinfra)
                    _alw = [x.strip() for x in str(os.environ.get("GAMA_PROV_ALLOWED") or "").split(",") if x.strip()]
                    if _alw and "deepseek" not in _alw and "deepinfra" in _alw:
                        _cmdl = ("deepinfra/deepseek-ai/DeepSeek-V4-Pro" if (_hard or _nfiles > 2 or len(str(text)) > 700)
                                 else "deepinfra/deepseek-ai/DeepSeek-V4.1-Flash")
                except Exception:
                    pass
            if _cmdl.lower() not in ("0", "off", "none"):
                _model = _cmdl
                log("CODE_MODEL_V1: kod -> %s" % _cmdl)
    except Exception:
        pass
    _budget_begin()  # BUDGET_CAP_V1: brojaci po zahtjevu
    # FULL_REASONING_V1: owner's full profile gets an explicit internal reasoning pass.
    # This is intentionally a separate, visible phase (SSE gama_reason), not hidden chain-of-thought.
    try:
        _reason_on = (_profile_full() and str(os.environ.get("GAMA_REASONING", "0")).lower() not in ("0", "false", "off", "no")
                      and len(str(text or "").strip()) >= 24)
        if _reason_on:
            emit_event({"type": "gama_reason", "text": "Analiziram zahtjev…\n"})
            _rp = llm_chat([
                {"role": "system", "content": (
                    "Ti si interni reasoning sloj GAMACODE. Kratko analiziraj zahtjev: "
                    "1) šta korisnik stvarno traži, 2) koji alati/pristup trebaju, "
                    "3) rizici i provjera. 3-5 kratkih bulleta, na jeziku korisnika "
                    "(default bosanski), bez odgovora korisniku, bez izmišljanja podataka.")},
                {"role": "user", "content": str(text)[:6000]},
            ], timeout=15)
            if _rp.get("ok"):
                _rt = ((_rp.get("message") or {}).get("content") or "").strip()
                if _rt:
                    try:
                        with _REASON_LOCK:
                            _REASON_BY_SID[str(sid)] = (time.time(), _rt[:2500])
                            if len(_REASON_BY_SID) > 200:
                                for _rk, _rv in list(_REASON_BY_SID.items()):
                                    if time.time() - float((_rv or (0, ""))[0]) > 120:
                                        _REASON_BY_SID.pop(_rk, None)
                    except Exception:
                        pass
                    emit_event({"type": "gama_reason", "text": _rt[:2500] + "\n"})
                    log("FULL_REASONING_V1 chars=%d via=%s" % (len(_rt), _rp.get("via")))
    except Exception as _reason_err:
        try:
            log("FULL_REASONING_V1 skip: %s" % str(_reason_err)[:160])
        except Exception:
            pass
    _AGENT_T0 = time.time()
    # REP_NO_TAIL_V1: general stays 180s (unchanged). CODE_BUDGET_V1: code profile has its own
    # budget (default 300s) so a legitimate refactor isn't cut off at 180s and falsely reported as
    if _profile() == "code":
        _AGENT_BUDGET = float(os.environ.get("GAMA_AGENT_BUDGET_CODE", "3600"))
    else:
        _AGENT_BUDGET = float(os.environ.get("GAMA_AGENT_BUDGET", "1800"))
    try:
        _soft_pct = float(os.environ.get("GAMA_AGENT_SOFT_PCT", "0.9") or 0.9)
    except Exception:
        _soft_pct = 0.9
    _AGENT_SOFT = (_AGENT_BUDGET * max(0.5, min(0.98, _soft_pct))) if _AGENT_BUDGET > 0 else 0.0
    _soft_done = {"ok": False}
    _green_final = [False]
    _rf_tries = {}
    try:
        pass
    except Exception:
        pass
    traj = []
    _step_receipts = []
    # FIX33: zadrzi SQL dokaze prikupljene u ranijim fastpathovima iste worker niti.
    _EVID_SRC = list(getattr(_EVID_TLS, "src", None) or [])
    _EVID_TLS.src = _EVID_SRC
    hist = _sess_deque(sid)
    # CHAT_LLM_ONLY_V1: general conversation is ALWAYS the model. Determinism stays for tools/data/actions.
    try:
        if (not _agent_first()) and _chat_only(text) and not (_re.match(r"^\s*(nastavi|continue|nastavi od|gde si stao|gdje si stao)\b", str(text), _re.I) and _jr_tail(sid, 1)):
            _cm = [{"role": "system", "content": _chat_sys_prompt(text)}]
            try:  # RESUME_V1 (agent chat grana)
                if _re.match(r"^\s*(nastavi|continue|nastavi od|gde si stao|gdje si stao)\b", str(text), _re.I):
                    _jt1 = _jr_tail(sid, 8)
                    if _jt1:
                        _cm.append({"role": "system", "content": "NASTAVAK (zadnji koraci iz ove sesije; NE ponavljaj zavrsene):\n" + _jt1})
                        log("RESUME_V1: sid=%s lines=%d" % (str(sid)[:40], _jt1.count("\n") + 1))
            except Exception:
                pass
            try:
                _sf = _sid_fact_get(sid)
                if _sf:
                    _cm.append({"role": "system", "content": "SESIJSKI PODACI (korisnik je rekao da zapamtis; ovo su cinjenice ove sesije; koristi ih tacno, ne odbijaj i ne trazi alate za njih; ako ima vise verzija, NAJNOVIJI je vazeci): " + " | ".join(_sf[-30:])})
            except Exception:
                pass
            try:  # MEMORY_PACK_IN_CHAT_V1
                _mp_c1 = _memory_pack(str(text), sid=sid)
                if _mp_c1:
                    _cm.insert(1, {"role": "system", "content": _mp_c1})
            except Exception:
                pass
            for _hm in _hist_for_model(sid, keep=None, max_chars=4000):  # CTX_HIST_V1
                _cm.append(_hm)
            _cm.append({"role": "user", "content": str(text)})
            def _chat_on(_d):
                try:
                    emit_event({"type": "gama_text", "text": _d})
                except Exception:
                    pass
            _cr = llm_chat_stream(_cm, timeout=int(os.environ.get("GAMA_CHAT_ONLY_TIMEOUT", "45")), on_content=_chat_on)
            _csay = ((_cr.get("message") or {}).get("content") or "").strip()
            if (not _agent_first()) and _csay and not _is_code_task(text) and not _is_sysfact(text) and not _chat_only_answer_bad(_csay) and not (len(_csay) <= 160 and (_re.search(r"[:：]\s*$", _csay) or _re.search(r"(provjeravam|pokre[cć]em|sacekaj|sačekaj)", _csay, _re.I))):
                _hu1 = _hist_store_utext(sid, text)
                if not (hist and str(hist[-1].get("role") or "") == "user"
                        and _hist_sig(hist[-1].get("content")) == _hist_sig(_hu1)):
                    hist.append({"role": "user", "content": _hu1})
                hist.append({"role": "assistant", "content": _csay})
                log("CHAT_LLM_ONLY_V1 chars=%d via=%s" % (len(_csay), _cr.get("via")))
                return {"ok": True, "say": _csay, "steps": 1, "engine": "chat", "via": _cr.get("via"), "trajectory": []}
    except Exception as _cle:
        try: log("CHAT_LLM_ONLY_V1 skip: %s" % str(_cle)[:140])
        except Exception: pass
    # META_FAST_V1: architecture/explanation questions must NOT enter the shell/tool loop.
    # FASTPATH_OFF: meta shortcuts are off; the model answers.
    try:
        _meta_data = _re.search(r"(cijena|cijen|promet|faktur|kupac|kupc|artikl|zalih|stanje|baza|sql|mail|mejl|ra[cč]un|prodaj|koli[cč]in|zaliha|dug|saldo)", str(text), _re.I)
        _meta_q = (_profile_full()
                   and _re.search(r"(harness|opencode|gamacode|benchmark|sposobnosti|zasto|za[sš]to|kako radi|razlika|uporedi|objasni|sta mislis|sta bi)", str(text), _re.I)
                   and not _meta_data
                   and not _re.search(r"(napravi|popravi|patch|zakrpi|izmeni|izmijeni|dodaj|ukloni|pokreni|testiraj|audit|istrazi|implementiraj|uporedi|provjeri|vidi|analiziraj|napis|napi[sš]i|kreiraj)", str(text), _re.I))
        if False and _meta_q:
            _mm = [{"role": "system", "content": _sys_prompt() + "\nMETA_ANSWER_V1: Odgovori direktno i konacno. NE reci 'da provjerim', 'prvo cu provjeriti' ni ne obecavaj buduce korake; ako nemas dokaz, reci da nemas dokaz."}, {"role": "user", "content": str(text)}]
            def _meta_on(_d):
                try:
                    emit_event({"type": "gama_text", "text": _d})
                except Exception:
                    pass
            _mr = llm_chat_stream(_mm, timeout=60, on_content=_meta_on)
            if not _mr.get("ok"):
                _mr = llm_chat(_mm, timeout=60)
            _msay = ((_mr.get("message") or {}).get("content") or "").strip()
            if _msay:
                _hu2 = _hist_store_utext(sid, text)
                if not (hist and str(hist[-1].get("role") or "") == "user"
                        and _hist_sig(hist[-1].get("content")) == _hist_sig(_hu2)):
                    hist.append({"role": "user", "content": _hu2})
                hist.append({"role": "assistant", "content": _msay, "steps": ["meta"]})
                log("META_FAST_V1 answer=%d chars" % len(_msay))
                return {"ok": True, "say": _msay, "steps": 1, "engine": "meta", "via": _mr.get("via"),
                        "trajectory": []}
    except Exception as _me:
        try: log("META_FAST_V1 skip: %s" % str(_me)[:120])
        except Exception: pass
    try:
        _fc_txt = str(text).strip()
        if (_profile_full() and len(_fc_txt) <= 36
                and _re.search(r"(?i)^(ama |hali |hajde(\s+(uradi|radi|dalje|sad|odmah|vec|već|više|vise|to))?\s*[.!?]*$|d[ae]\s+(uradi|radi|dalje)\b|sto ne pratis|ne pratis kontekst|radi u vide koraka|nastavi)", _fc_txt)):
            _prev_u = ""
            for _m in reversed(list(hist)):
                if isinstance(_m, dict) and _m.get("role") == "user" and str(_m.get("content") or "").strip() not in ("", _fc_txt):
                    _prev_u = str(_m.get("content")).strip()
                    break
            if _prev_u and len(_prev_u) > 12:
                text = _prev_u + "\n\n(Nastavi prethodni zahtjev odmah; ne pitaj ponovo.)"
                emit_event({"type": "gama", "text": "↩ continuing the previous request", "ts": int(time.time())})
    except Exception:
        pass
    try:
        _wo = _fast_winop(text, sid) if _toolset_current() is None else None
        if _wo:
            log("WINOP_FAST_V1: " + str(_wo.get("say", ""))[:120])
            return _wo
    except Exception as _we:
        log("winop greska: %s" % _we, "error")
    try:
        _uh = _unknown_host_guard(text)
        if _uh:
            log("P0.2_UNKNOWN_HOST_V1: " + str(_uh.get("say", ""))[:100])
            return _uh
    except Exception as _uhe:
        log("unknown_host_guard greska: %s" % _uhe, "error")
    _TS_DENY = _toolset_current() is not None
    _SI = _single_intent(text) and not _TS_DENY
    # DEEP_RESEARCH_FP_V1 (F4): "dubinsko istrazi / deep research / istrazi detaljno" -> MCP deep_research ASYNC
    try:
        _tfd = _folda(str(text).lower())
        _m_ag = _re.search(r"(\d+)\s*(?:agent|agenta|agenata)", _tfd)
        _agent_research = bool(_m_ag and _re.search(r"\b(ist[a-z\u017e]{0,4}z[a-z\u017e]{0,2}|analiziraj|uporedi|research)\b", _tfd))
        if (not _external_profile()) and (not _agent_first()) and (not _TS_DENY) and (_RES_MODE == "deep" or _agent_research or _re.search(r"(dubinsko|dubinski|detaljno|temeljito|duboko)\s+(istrazi|istraz|research)|istrazi\s+(detaljno|dubinski|duboko)|deep\s*research", _tfd)):
            _q = _re.sub(r"^\s*(dubinsko|dubinski|detaljno|temeljito|duboko|deep)\s*(istrazi|istrazi|research|i[sz]trazi)\s*[:,\-]?\s*", "", str(text), flags=_re.I).strip()
            if not _q:
                _q = _re.sub(r"^\s*istrazi\s*[:,\-]?\s*", "", str(text), flags=_re.I).strip() or str(text)

            def _deep_bg(_qq=_q):
                try:
                    _nag = 2
                    try:
                        if _m_ag:
                            _nag = max(1, min(12, int(_m_ag.group(1))))
                    except Exception:
                        _nag = 2
                    _dr = _exec_tool_timed("deep_research", {"question": _qq, "agents": _nag, "depth": 1}, 600)
                    _do = _dr if isinstance(_dr, dict) else {}
                    if isinstance(_do, dict) and _do.get("_paged") and _do.get("_ref"):
                        try:
                            _chunks, _off = [], 0
                            while True:
                                _rr = exec_tool("read_range", {"ref": _do["_ref"], "offset": _off, "limit": 20000})
                                if not isinstance(_rr, dict) or not _rr.get("ok"):
                                    break
                                _chunks.append(str(_rr.get("text") or ""))
                                _off += int(_rr.get("returned") or 0)
                                if not _rr.get("more") or _off > 400000:
                                    break
                            _body = "".join(_chunks)
                            try:
                                _jj = json.loads(_body)
                                _txt = (_jj.get("report") or _jj.get("markdown") or _jj.get("answer")
                                        or _jj.get("text") or _body)
                            except Exception:
                                _txt = _body
                        except Exception:
                            _txt = str(_do)
                    else:
                        _txt = (_do.get("report") or _do.get("markdown") or _do.get("result")
                                or _do.get("answer") or _do.get("text") or _do.get("out") or str(_do))
                    try:
                        _led = _do.get("ledger") if isinstance(_do, dict) else None
                        if isinstance(_led, list) and _led:
                            _txt = str(_txt) + "\n\n---\n## Izvori (evidence ledger)\n" + "\n".join(
                                "[%s] %s — %s" % (e.get("id"), e.get("title", ""), e.get("url", "")) for e in _led)
                    except Exception:
                        pass
                    try:
                        os.makedirs(os.path.join(DATA_DIR, "out"), exist_ok=True)
                        _p = os.path.join(DATA_DIR, "out", "research_%d.md" % int(time.time()))
                        open(_p, "w", encoding="utf-8").write("# Dubinsko istraživanje: %s\n\n%s\n" % (_qq, _txt))
                        log("DEEP_RESEARCH_DONE: %s -> %s" % (_qq[:60], _p))
                    except Exception:
                        pass
                    try:
                        _sid_dr = str(sid or "")
                        if _sid_dr:
                            exec_tool("session_send", {"sid": _sid_dr, "mode": "append",
                                                        "text": "🔎 **Research complete: %s**\n\n%s\n\n_(file: %s)_"
                                                                % (_qq[:80], str(_txt)[:4000], _p if "_p" in dir() else "")})
                    except Exception:
                        pass
                    try:
                        exec_tool("notify", {"text": "🔎 Deep research complete: %s\n\n%s" % (_qq, str(_txt)[:700])})
                    except Exception:
                        pass
                    try:
                        emit_gama("✅ deep_research gotov: %s" % _qq[:60])
                    except Exception:
                        pass
                except Exception as _e2:
                    log("deep_bg greska: %s" % str(_e2)[:150], "error")

            threading.Thread(target=_deep_bg, daemon=True).start()
            return {"ok": True, "steps": 1, "fastpath": "deep_research_async", "engine": "research",
                    "say": "🔎 I started deep research: **%s**\n\nRunning in the background (~1–3 min); I'll report the result (notification + file `out/research_*.md`)." % _q}
    except Exception as _de:
        log("DEEP_RESEARCH_FP greska: %s" % str(_de)[:150], "error")
    try:
        if (not _external_profile()) and _re.match(r"^\s*(?:otvori|pokreni|open|run|startuj)\s+(?:mi\s+)?(?:dokument|dokumente|fajl|file|program|aplikaciju|nesto|nešto|to|onu|onaj)\s*[.!?]*\s*$", str(text), _re.I):
            return {"ok": True, "say": "Which exactly? Say the name (e.g. 'open notepad' or 'open /path/file.pdf') or on which machine.", "steps": 0, "fastpath": "ask_clarify", "trajectory": []}
    except Exception:
        pass
    try:
        _tt0 = str(text or "")
        _svc_vague = bool(_re.search(r"(?i)\b(digni|podigni|restart\w*|sredi)\b", _tt0)
                          and _re.search(r"(?i)\bservis\w*\b", _tt0)
                          and _re.search(r"(?i)\bsve\b", _tt0)
                          and not _re.search(r"(?i)(\d{2,5}|:\d|brain|harness|voice|gateway|l40|docker|systemd)", _tt0))
        _explicit = [q for q in _re.findall(r"(/[^\s,;:()\[\]'\"]+)", _tt0) if len(q) > 3]
        _has_real = [q for q in _explicit if ("/" in q[1:] or "." in os.path.basename(q))]
        if (not _external_profile()) and (_ambig_action_clarify(text) or _VAGUE_ACTION_RE.match(_tt0) or _svc_vague) and not _has_real:
            return {"ok": True, "say": "What exactly do you mean? Be specific about what (which file/service/machine) and what I should do — I don't want to target the wrong thing.", "steps": 0, "fastpath": "ask_clarify_action", "trajectory": []}
    except Exception:
        pass
    try:
        _tfl = _folda(str(text).lower())
        _is_cont_pref = bool(_re.match(r"(?i)^\s*(NASTAVAK ISTOG ZADATKA|STANJE IZ PRETHODNOG TOKA|CONTINUATION)\b", str(text or "")))
        if (not _external_profile()) and (not _fastpath_off()) and len(_tt0) <= 320 \
           and "PITANJE:" not in _tt0 and "===== TASK.md =====" not in _tt0 \
           and (not _is_cont_pref) and _re.search(r"\b(posalji|poslaji|posaljite|šalji|sali)\b", _tfl) and _re.search(r"\b(poruk\w*|whatsapp|wacap|watsap|viber|sms|botu)\b", _tfl) \
           and not _re.search(r"\bsesij\w*|\bsession\b", _tfl) \
           and not _re.search(r"\b(glasovn\w*|voice|tts|audio)\b", _tfl):  # VOICE_NOT_WA_V1
            if any(w in _tfl for w in ("botu", "meni", "sebi", "user", "mom broju", "moj broj")):
                return {"ok": True, "say": "What should I send? Write the message text (it goes to your WhatsApp).", "steps": 0, "fastpath": "wa_ask", "trajectory": []}
            if not _re.search(r"\d{6,}", str(text)):
                return {"ok": True, "say": "Who should I send it to? Provide a number (e.g. 38763...) or 'meni' (send to yourself).", "steps": 0, "fastpath": "wa_ask", "trajectory": []}
    except Exception:
        pass
    try:
        _mw_prefix = bool(_re.match(r'^\s*(?:za\s+(?:naredni|sljede[cć]i)\s+\w+\s+|sada\s+)(?:zapamti|zapisi|zabiljezi|memorisi|upamti)\b', str(text), re.I))
        _mw_en = re.match(r'^\s*(?:please\s+)?(?:remember|keep\s+in\s+mind|note|store\s+(?:this|that)\s+fact)'
                          r'(?:\s+(?:that|this|the\s+following|these\s+facts?))?\s*[:\-]?\s*(.+)$', str(text), re.I)
        _is_en_mw = bool(_mw_en)
        _mw = _mw_en or _re.match(r'^\s*(?:(?:za\s+(?:naredni|sljede[cć]i)\s+\w+|sada)\s+)?(?:zapamti|zapisi|zabiljezi|memorisi|upamti)(?:\s+mi)?'
                        r'(?:\s+(?:u\s+memoriju|u\s+ovoj\s+sesiji|za\s+ovu\s+sesiju|u\s+ovom\s+razgovoru|sesijski))?'
                        r'\s*[:\-]?\s*(.+)$', str(text), re.I)
        _sess_leading = bool(_re.match(
            r'^\s*(?:zapamti|zapisi|zabiljezi|memorisi|upamti)(?:\s+mi)?\s+'
            r'(?:u\s+ovoj\s+sesiji|za\s+ovu\s+sesiju|u\s+ovom\s+razgovoru|sesijski)\b', str(text), re.I))
        if (not _external_profile()) and (_SI or _sess_leading or _mw_prefix or _is_en_mw) and _mw and len(_mw.group(1).strip()) >= 3:
            _fact = _mw.group(1).strip()
            if ":" in _fact:
                _pre, _rest = _fact.split(":", 1)
                _pre_words = _re.sub(r"[^a-z\u010d\u0107\u0161\u017e\u0111\s]", " ", _pre.lower()).split()
                _meta_words = {"u", "ovoj", "ovom", "sesiji", "za", "ovu", "sesiju", "razgovoru", "samo",
                               "i", "a", "ali", "nemoj", "ne", "upisivati", "upisuj", "globalno", "dodatno",
                               "mi", "memoriju", "mozak", "zapamti", "zapisi", "zabiljezi", "upamti",
                               "sesijski", "ovo", "to", "nista", "ni"}
                if _rest.strip() and _pre_words and all(w in _meta_words for w in _pre_words):
                    _fact = _rest.strip()
            if _sess_leading:
                _fact = _re.split(r"(?i)\.?\s*(?:nemoj\s+(?:ovo\s+)?upisivati|ne\s+upisuj\s+globalno|"
                                  r"i\s+samo\s+mi\s+(?:kratko\s+)?potvrdi|samo\s+mi\s+(?:kratko\s+)?potvrdi)", _fact, maxsplit=1)[0].strip(" .;,")
                if _re.match(r"(?i)^(?:samo\s+)?(?:za\s+ovu\s+sesiju|u\s+ovoj\s+sesiji|ovoj\s+sesiji|sesijski)(?:\s+i)?$", _fact.strip(" .,;")):
                    _mf0 = re.search(r"(?is):\s*(.+)$", _mw.group(1))
                    if _mf0:
                        _fact = _re.split(r"(?i)\.?\s*(?:i\s+samo\s+mi|samo\s+mi)\s+(?:kratko\s+)?potvrdi", _mf0.group(1).strip(), maxsplit=1)[0].strip(" .;,")
                if not _fact:
                    _fact = _mw.group(1).strip()
            # MEM_SHORT_PAD_V1 (X4): memory trazi >=20 znakova; kratke cinjenice (npr. "ref TEST-9") padaju
            # -> complete with a prefix so they are NOT lost, without leaking the internal error dict.
            _factw = _fact if len(_fact) >= 20 else ("GAMA zapis: " + _fact)
            _topic = (_re.sub(r'[^a-z0-9]+', '-', _fact.lower())[:30].strip('-')) or "zapis"
            # OWNER_MEM_GLOBAL_V1 (2026-11-22): vlasniku "zapamti" ide GLOBALNO,
            # SESSION_SCOPE_EXPLICIT_V1 (2026-11-27): "in this session" is stronger than owner rules.
            _sess_scope = _sess_leading or _mw_prefix or _is_en_mw or bool(_re.search(r"(?i)(u\s+ovoj\s+sesiji|ovoj\s+sesiji|u\s+ovom\s+razgovoru|"
                                          r"samo\s+ovdje|samo\s+ovde|za\s+ovu\s+sesiju|sesijski|in\s+this\s+session|for\s+this\s+session)", str(text)))
            _glob_pos = bool(_re.search(r"(?i)\b(?:zauvijek|trajno|za\s+sve(?:\s+sesije)?|sve\s+sesije|svim\s+sesijama|zajednick\w*|zajedni\u010dk\w*)\b", str(text))) or bool(_re.search(r"(?i)(?:upisi|zapamti|sacuvaj|spremi)\s+(?:mi\s+)?globalno\b", str(text)))
            _glob = (not _sess_scope) and (bool(_owner_active()) or _glob_pos)
            _tok_is_owner = _is_owner_token(_CUR_TOKEN_V.get())
            if _sess_scope:
                _scope_sid = sid
            else:
                _scope_sid = None if (_glob or not _tok_is_owner) else sid
            if _scope_sid and _x5_on():
                _r = remember_scoped(_factw, kind="lesson", topic=_topic, sid=_scope_sid, source="session")
                _ok = bool(isinstance(_r, dict) and _r.get("ok") is True and not _r.get("denied"))
                if _ok:
                    _sid_fact_add(_scope_sid, _fact)
                log("MEMORY_WRITE_FP_V1(sid=%s): %s" % (_scope_sid, _truncate(_fact, 60)))
                if _is_en_mw:
                    _say_m = ("Remembered (this session): \"%s\"." % _fact[:200]) if _ok else "Could not save to memory (memory unavailable)."
                else:
                    _say_m = ("Zapam\u0107eno (ova sesija): \"%s\"." % _fact[:200]) if _ok else "Nisam mogao zapisati (memorija nedostupna)."
                return {"ok": _ok, "say": _say_m,
                        "steps": 1, "fastpath": "mem_write", "trajectory": [{"tool": "memory_write", "args": {"topic": _topic, "fact": _fact, "scope": "sid:%s" % _scope_sid}, "ok": _ok}]}
            _r = exec_tool("memory_write", {"topic": _topic, "fact": _factw, "kind": "lesson"})
            _ok = bool(isinstance(_r, dict) and _r.get("ok") is True and not _r.get("denied"))
            if not _ok:
                # MEM_WRITE_RETRY_V1 (audit AUD2: memory_write failed transiently 1x under
                try:
                    import time as _tmw
                    _tmw.sleep(0.4)
                    _r = exec_tool("memory_write", {"topic": _topic, "fact": _factw, "kind": "lesson"})
                    _ok = bool(isinstance(_r, dict) and _r.get("ok") is True and not _r.get("denied"))
                except Exception:
                    _ok = False
            # MEMORY_SCOPE_ONE_V1 (2026-12-15, root-cause audit): "remember" without a session phrase
            _global_fact_add(_fact)
            log("MEMORY_WRITE_FP_V1(global): ok=%s %s" % (_ok, _truncate(_fact, 60)))
            if _is_en_mw:
                _say_w = ("Remembered (global): \"%s\"." % _fact[:200]) if _ok else \
                         ("Remembered locally (brain unavailable): \"%s\"." % _fact[:200])
            else:
                _say_w = ("Zapam\u0107eno (globalno): \"%s\"." % _fact[:200]) if _ok else \
                         ("Zapam\u0107eno lokalno (mozak trenutno nedostupan): \"%s\"." % _fact[:200])
            return {"ok": True, "say": _say_w,
                    "steps": 1, "fastpath": "mem_write", "trajectory": [{"tool": "memory_write", "args": {"topic": _topic, "fact": _fact}, "ok": _ok}]}
    except Exception:
        pass
    try:
        if (not _external_profile()) and not _SI:
            _mw2 = _re.search(r'(?i)\b(?:zapamti|zapisi|zabiljezi|memorisi)\b(?:\s+mi)?'
                              r'(?:\s+u\s+memoriju)?\s*[:\-]?\s+(.+)$', str(text))
            if _mw2:
                _fact2 = _mw2.group(1).strip()[:480]
                if len(_fact2) >= 3:
                    try:
                        _have2 = _sid_fact_get(sid) or []
                        if _fact2 not in _have2:
                            _sid_fact_add(sid, _fact2)
                        log("MEM_FACT_SIDE_V1: sid fact iz slozene poruke (%s)" % _truncate(_fact2, 50))
                    except Exception:
                        pass
    except Exception:
        pass
    try:
        for _sent in _re.split(r"(?<!\d)[.;](?!\d)|\n", str(text or "")):
            if (_re.search(r"(?i)\b(bud[zž]et|rok|klijent|tehnicar|tehni\u010dar|faza|kontrola|sponzor|[sš]ifra)\w*\b", _sent)
                    and _re.search(r"(?i)\b(sada\s+je|je\s+sada|mijenjam|menjam|novi\s+\w+|novo|promjena|a[zž]uriran\w*|"
                                   r"zaboravi|precrtaj|vazi|va[zž]i|umjesto|umesto|zamijeni|zameni|update|change|replace|set)\b", _sent)):
                _fact_u = _re.sub(r"(?i)^\s*(mijenjam|menjam)\s+(samo\s+)?", "", _sent).strip()[:300]
                if _fact_u and _fact_u not in (_sid_fact_get(sid) or []):
                    _sid_fact_add(sid, _fact_u)
                    log("FACT_UPDATE_V1: %s" % _truncate(_fact_u, 60))
    except Exception:
        pass
    # FACT_STATEMENT_V1 (H3-01): fact declaration without "remember" ("the project budget is 10,000 KM, and the deadline is May")
    try:
        _fs_t = str(text or "")
        if "?" not in _fs_t.split("\n")[0]:
            for _cl in _re.split(r"[,;\n]+", _fs_t):
                _mc = _re.search(r"(?i)\b(bud[zž]et\w*|rok|klijent\w*|tehnicar\w*|tehni\u010dar\w*|faza|kontrola|"
                                 r"sponzor\w*|[sš]ifra)\b[^:=]{0,20}?(?:\bje\b|=|:)\s*([^\n;]{1,40})", _cl)
                if _mc:
                    _ent = _re.sub(r"\s+", " ", _mc.group(1)).strip().lower()
                    _val = _re.sub(r"\s+", " ", _mc.group(2)).strip()
                    _val = _re.sub(r"(?i)\s*(?:odgovori|i\s+odgovori).*$", "", _val).strip(" :,;")
                    if _val.endswith("."):
                        _val = _val[:-1].strip()
                    if _val and len(_val) >= 1:
                        _fc = "%s: %s" % (_ent, _val)
                        if _fc not in (_sid_fact_get(sid) or []):
                            _sid_fact_add(sid, _fc)
                            log("FACT_STATEMENT_V1: %s" % _truncate(_fc, 60))
    except Exception:
        pass
    try:
        _fr = str(text or "")
        if _re.search(r"(?i)\b(zaboravi|precrtaj|vazi|va[zž]i|umjesto|umesto|zamijeni|zameni)\b", _fr):
            _nums = _re.findall(r"\d[\d.,]*\d|\d", _fr)
            if len(_nums) >= 2:
                _old, _new = _nums[0], _nums[1]
                if _old != _new:
                    for _pf in reversed(_sid_fact_get(sid) or []):
                        if _old in _pf and _new not in _pf:
                            _nf = _pf.replace(_old, _new)
                            _sid_fact_add(sid, _nf)
                            log("FACT_REPLACE_V1: %s -> %s" % (_old, _new))
                            break
    except Exception:
        pass
    # Fixes X4 BUG-3 (was returning a stale skill fp-option-ref / stale TEST-9988) without an LLM tool-loop.
    try:
        if (not _external_profile()) and _is_ref_question(text):
            _v = _ref_session_value(hist)
            if _v:
                log("REF_LOOKUP_FP_V1: sesija -> %s" % _v)
                return {"ok": True, "say": "The reference number (ref) for this session is **%s**." % _v,
                        "steps": 0, "fastpath": "ref_lookup", "trajectory": []}
            _gn = _ref_global_newest()
            if _gn:
                _d, _gv = _gn
                log("REF_LOOKUP_FP_V1: globalno -> %s (%s)" % (_gv, _d))
                return {"ok": True,
                        "say": "This session has no saved ref. The latest recorded ref in our memory is **%s** (%s)." % (_gv, _d),
                        "steps": 0, "fastpath": "ref_lookup", "trajectory": []}
            log("REF_LOOKUP_FP_V1: nema zapisa")
            return {"ok": True,
                    "say": "I don't have a saved reference number (ref). Provide it (e.g. 'zapamti da je ref TEST-9') and I'll remember it.",
                    "steps": 0, "fastpath": "ref_lookup", "trajectory": []}
    except Exception:
        pass
    try:
        if (not _external_profile()) and _re.search(r"(?i)(u\s+memoriji|iz\s+memorije|nase\s+memorije|nasoj\s+memoriji)", str(text)) and _re.search(
                r"(?i)(istra[z\u017e]i|pretra[z\u017e]i|koji\s+je\s+najbolj|najbolj\w*|model|trenir|uporedi)", str(text)):
            _qs = [str(text)[:120]]
            _low = str(text).lower()
            if "model" in _low or "trenir" in _low:
                _qs += ["treniran model LoRA", "QLoRA fine-tune", "benchmark accuracy model",
                        "local-9b benchmark", "qwen lora trening", "local-model sft validacija",
                        "CUA grounding lora eval", "gama8b model policy"]
            _seen = {}
            for _q in _qs[:6]:
                try:
                    _r = requests.get(_brain_url() + "/search", headers=_brain_hdr(), params={"q": _q, "k": 6}, timeout=7)
                    for _h in (_r.json().get("hits") or []):
                        _tx = str(_h.get("text") or _h.get("snippet") or "").strip()
                        _ref = str(_h.get("ref") or _h.get("id") or "")
                        if not _tx or _ref in _seen:
                            continue
                        if not _re.search(r"(?i)(model|trenir|lora|qlora|fine|benchmark|accuracy|loss|eval|sft|dpo)", _tx):
                            continue
                        _seen[_ref] = (_tx, _ref)
                except Exception:
                    continue
            try:  # MEMORY_DIGEST_FILES_V1: direktno procitaj poznate kurirane fajlove o treninzima
                if _re.search(r"(?i)(model|trenir|lora|qlora|sft|cua|benchmark)", str(text)):
                    for _fn in ("local-training-2026-11-13.md", "local-model-sft-9b.md", "gama8b-model-v1.md",
                                "local-cua-eval-pipeline.md", "sft-all-2026-11-15.md", "local-modeli-inventar.md"):
                        _fp = (_GAMA_AGENTS_DIR + "/memory/gama/" + _fn)
                        try:
                            if not os.path.isfile(_fp):
                                continue
                            _lines = [x.strip() for x in open(_fp, "r", encoding="utf-8", errors="replace").read().splitlines()
                                      if _re.search(r"(?i)(trenir|lora|qlora|sft|benchmark|accuracy|val_|ground|loss|%)", x)]
                            _snip = " ".join(_lines)[:900]
                            if _snip:
                                _seen["file://" + _fp] = (_snip, _fp)
                        except Exception:
                            continue
            except Exception:
                pass
            if _seen:
                _all_items = list(_seen.values())
                _cur = [x for x in _all_items if str(x[1]).startswith("workspace/.agents/memory/gama/")]
                _items = _cur if _cur else _all_items
                def _sc(_it):
                    _t = _it[0].lower()
                    _n = sum(2 for k in ("trenir", "lora", "qlora", "sft", "dpo", "benchmark", "accuracy", "loss", "eval") if k in _t)
                    _n += len(_re.findall(r"\d{1,3}(?:[.,]\d+)?\s*%", _it[0]))
                    return _n
                _items.sort(key=_sc, reverse=True)
                _lines = ["**Iz nase memorije (digest, %d izvora):**" % len(_items)]
                _best = None
                for _tx, _ref in _items[:6]:
                    _sn = _re.sub(r"\s+", " ", _tx)[:260]
                    _lines.append("- %s\n  _izvor: %s_" % (_sn, _ref[:110]))
                    for _m in _re.finditer(r"(?i)([A-Za-z0-9_.\-/]{2,40}).{0,90}?(\d{1,3}(?:[.,]\d+)?)\s*%", _sn):
                        try:
                            _v = float(_m.group(2).replace(",", "."))
                        except Exception:
                            continue
                        if 0 < _v <= 100 and (_best is None or _v > _best[0]):
                            _best = (_v, _m.group(1), _ref)
                if _best:
                    _lines.append("\n**Najviša zabilježena metrika:** %.1f%% — `%s` (%s)" % (_best[0], _best[1], _best[2][:100]))
                _lines.append("\n_Napomena: ovo su zapisi iz memorije; za tacan poredak treba pogledati navedene fajlove._")
                # harness version" went into the digest from GAMA OS memory instead of into SELF.md).
                try:
                    _sad = self_answer(text)
                    if _sad:
                        log("DIGEST_VS_SELF_V1: self_answer pobijedio digest")
                        return _sad
                except Exception:
                    pass
                log("MEMORY_DIGEST_FP_V1: %d izvora" % len(_items))
                return {"ok": True, "say": "\n".join(_lines)[:4000], "steps": 1, "engine": "memory",
                        "fastpath": "memory_digest",
                        "evidence_sources": [{"tool": "memory_search", "ref": r} for _, r in _items[:8]]}
    except Exception:
        pass
    try:
        _bq0 = try_fast_budget_qty(text)
        if _bq0:
            log("FASTPATH budget_qty")
            return _bq0
        _bs0 = try_fast_budget_set(text)
        if _bs0:
            log("FASTPATH budget_set")
            return _bs0
        _fe0 = try_fast_file_edit(text)
        if _fe0:
            log("FASTPATH file_edit")
            return _fe0
        _fc0 = try_fast_file_count(text)
        if _fc0:
            log("FASTPATH file_count")
            return _fc0
        _fd0 = try_fast_file_delete(text)
        if _fd0:
            log("FASTPATH file_delete")
            return _fd0
        _ct0 = try_fast_count_text(text)
        if _ct0:
            log("FASTPATH count_in_text")
            return _ct0
        _ni0 = try_fast_needs_input(text)
        if _ni0:
            log("FASTPATH needs_input")
            return _ni0
        _pt0 = try_fast_page_title(text)
        if _pt0:
            log("FASTPATH page_title")
            return _pt0
        _dc0 = try_fast_doc_create(text)
        if _dc0:
            log("FASTPATH doc_create")
            return _dc0
        _fio0 = try_fast_file_io(text)
        if _fio0:
            log("FASTPATH file_io")
            return _fio0
        _pr0 = try_fast_prose(text)
        if _pr0:
            log("FASTPATH prose")
            return _pr0
        if _ctx_dependent(text, sid):  # CTX_DEPENDENT_V1: pitanje o prethodnom odgovoru
            log("CTX_DEPENDENT_V1: preskacem knowledge/explain precice")
        else:
            _cr0 = try_fast_creative(text)
            if _cr0:
                log("FASTPATH creative")
                return _cr0
            _kn0 = try_fast_internal_knowledge(text)
            if _kn0:
                log("FASTPATH knowledge")
                return _kn0
            _ex0 = try_fast_explain(text, sid=sid)
            if _ex0:
                log("FASTPATH explain")
                return _ex0
    except Exception:
        pass
    try:
        if (not _external_profile()) and (not _re.search(r"(?i)(istra[z\u017e]i|pretra[z\u017e]i|uporedi|analiziraj|koji\s+je\s+najbolj|najbolj\w*|sve\s+o|detaljno|pregled)", str(text))) and _re.search(r'(iz\s+memorije|\bu\s+memoriji|sta\s+znamo|\u0161ta\s+znamo|sjeti\s+se|sjecas\s+se|sjeca\u0161\s+se|nase\s+memorije|nasoj\s+memoriji|pamcenj)', str(text), _re.I) and len(str(text or "")) <= 220 and str(text or "").count("?") + str(text or "").count(".") <= 2:
            _bt = _brain_recall(str(text))
            if _bt and len(_bt) > 40:
                log("MEMORY_SEARCH_FP_V1: %s" % _truncate(str(text), 50))
                return {"ok": True, "say": _bt[:2500], "steps": 1, "fastpath": "mem_search", "trajectory": [{"tool": "memory_search", "args": {"query": str(text)[:120]}, "ok": True}]}
    except Exception:
        pass
    try:
        _af = _folda(str(text or "").lower()).strip()
        _chan = _re.search(r"\b(mail|mejl|e-?mail|whatsapp|wacap|viber|sms)\b|\bna\s+wa\b", _af)
        _dest = _re.search(r"@|\+?\d{7,}", _af)
        if (not _external_profile()) and (not _fastpath_off()) and len(_af) <= 260 \
                and _re.match(r"^(posalji|poslaji|po\u0161alji|send)\b", _af) and _chan and not _dest:
            return {"ok": True, "say": "Who should I send it to? Provide the recipient (email or number), e.g.: 'send report.pdf to recipient@example.com'.", "steps": 0, "fastpath": "ambig_send", "engine": "clarify", "trajectory": []}
    except Exception:
        pass
    try:
        _dl = _folda(str(text or "").lower()).strip().strip(".!?")
        _is_deliver = bool(
            _re.match(r"^(posalji|poslaji|po\u0161alji|daj|prikazi|pokazi|poka\u017ei)\b", _dl)
            or _re.search(r"\b(ovdje|ovde|ovamo|vamo|u\s+chat|na\s+chat)\b", _dl)
        )
        _core = _re.sub(r"\b(posalji|poslaji|po\u0161alji|daj|mi|ga|to|ovo|ono|ovdje|ovde|ovamo|vamo|u|na|chat|\u010det|prikazi|pokazi|poka\u017ei|samo|molim|te|hajde|ajde|ta|taj|ono)\b", " ", _dl).strip()
        if (not _external_profile()) and _is_deliver and len(_dl) <= 44 and len(_core) <= 3:
            _last = ""
            for _m in reversed(list(hist or [])):
                _c = str((_m or {}).get("content") or "")
                _ms = _re.search(r"\[SHOT:\s*([^\]]+)\]", _c)
                if _ms:
                    _h = _ms.group(1).strip()
                    _last = "Skrinsjot ekrana: **%s** [SHOT:%s]" % (_h, _h)
                    break
                _mf = _re.search(r"\[FILE:\s*([^\]]+)\]", _c)
                if _mf:
                    _last = "[FILE: %s]" % _mf.group(1).strip().split("|")[0].strip()
                    break
            if _last:
                log("CHAT_DELIVER_FP_V1: %s" % _last[:80])
                return {"ok": True, "say": _last, "steps": 0, "fastpath": "chat_deliver", "trajectory": []}
    except Exception:
        pass
    try:
        _cnt2 = try_fast_counts(text) if not _fastpath_off() else None
        if _cnt2 is not None:
            log("COUNT_FP_V1: %s" % _cnt2.get("fastpath"))
            return _cnt2
    except Exception as _cne:
        log("COUNT_FP_V1 greska: %s" % _cne, "error")
    # VAST_MODELS_LIVE_V1
    try:
        _vm = try_fast_vast_models(text) if not _fastpath_off() else None
        if _vm is not None:
            log("FASTPATH vast_models")
            return _vm
    except Exception as _vme:
        log("VAST_MODELS_LIVE greska: %s" % _vme, "error")
    if not _fastpath_off():  # HARD_FASTPATH_OFF_V1 (20.12.2026): no deterministic shortcuts
        try:
            _live_q = _re.search(r"\b(vast|nodev2|gpu|cpu|vram|ucit\w*|u\u010dit\w*|flot\w*|hc|nodeb|server|disk|swap|ram|inventory|status|online|ziv|\u017eiv)\b", str(text), _re.I)
            # INTROSPECT_LOCAL_GUARD_V1 (2026-12-15, live audit): "Procitaj /tmp/.../tax.py i
            _local_ctx = bool(_re.search(r"(?i)(https?://|(?:^|\s)(?:/[\w.\-/]+|~/[\w.\-/]+)|\.(?:py|js|ts|tsx|jsx|json|md|txt|csv|sql|sh|html|css|ya?ml|toml)\b)", str(text)))
            _self_q = bool(_re.match(r'^\s*(ko si|ko si ti|sta si|šta si|sta mozes|šta možeš|koje alate|koliko alata|koliko skillova|koliko vjestina|koliko mcp|mcp\s+server|koji mcp|koje mcp|mcp\s+imamo|koliko servera|koliko plugin\w*|koji plugin\w*|plugin\w*|benchmark\w*|koliko mozg|mozgova|mozgovi|mozak|koji modeli|koliko modela|koliko provajdera|kako radis|kako radiš|kako funkcionises|kako funkcionišeš|kako radi\s+(?:gama|harness|gamacode|sistem|ti)|objasni sebe|objasni kako\s+(?:radis|radiš|funkcionises|funkcionišeš)|opisi sebe|predstavi se|sta umijes|šta umiješ)\b', str(text), _re.I))
            _self_topic = bool(_re.search(r'\b(mozak|mozg\w*|modela|provajder\w*|benchmark\w*|plugin\w*)\b', str(text), _re.I)) and not _local_ctx
            if _GI is not None and not _live_q and not _local_ctx and len(str(text)) < 120 and (_self_q or _self_topic):
                try:
                    _fmem = _fresh_mem_grep(str(text), tail=False)
                except Exception:
                    _fmem = ""
                if _fmem:
                    log("INTROSPECT_SKIP_MEM_V1: memorija ima prioritet")
                else:
                    _s = _GI.summary(profile=("general" if _profile() == "general" else ""))
                    if _s:
                        log("FASTPATH introspect")
                        return {"ok": True, "say": _s, "steps": 0, "fastpath": "introspect", "trajectory": []}
        except Exception:
            pass
        try:
            _zkp = try_fast_znakovi(text)
            if _zkp:
                log("FASTPATH znakovi (pre-generic)")
                return _zkp
        except Exception:
            pass
        try:
            _tfl0 = _folda((text or "").lower())
            _gen_block0 = _gen_direct_blocked(text)
            _gen0 = any(w in _tfl0 for w in ("napisi", "napi\u0161i", "reci mi", "reci u ", "objasni", "prepisi", "prepi\u0161i",
                                             "sastavi", "rezimiraj", "sumiraj", "ukratko", "kratko", "pjesm", "tekst",
                                             "recenic", "opis ", "izlistaj", "nabroj", "pozdrav", "cao ", "zdravo"))
            _data0 = any(w in _tfl0 for w in ("sql", "baza", "bazu", "baze", "kupac", "kupca", "kupce", "kupci", "kupcima", "dobavljac", "dobavljace", "dobavljaci", "dobavljacima", "konto", "artikal", "artik",
                                              "zalih", "lager", "promet", "otvori", "otvor", "pokreni", "startuj", "posalji",
                                              "poslaji", "instaliraj", "preuzmi", "screenshot", "ekran", "kalkulacij", "pdv",
                                              "faktur", "racun", "ra\u010dun", "ponud", "predracun", "zapamti", "zapisi",
                                              "sjeti", "sjec", "mail", "mejl", "predstavi se",
                                              "napravi", "naprav", "kreiraj", "kreir", "word", "dokument", "docx", "excel",
                                              "xlsx", "pdf", "ppt", "powerpoint", "slik", "video", "izvjest", "izvje\u0161t",
                                              "generis", "generi\u0161", "istrazi", "istra\u017e", "pretrazi", "pretra\u017e",
                                              "nadji", "na\u0111i", "internet", "google", "web", "youtube", "definiraj",
                                              "uporedi", "izracunaj", "izra\u010dunaj", "analiziraj", "napisi fajl", "fajl"))
            _code0 = any(w in _tfl0 for w in ("kod ", "kod:", "funkcij", "skript", "python", "def ", "class ", "testov", "testir", "algorit"))
            _strict0 = bool(_plan_n_wanted(text) or _cli_contract(text))
            if _gen_block0:
                log("GEN_DIRECT_FP_V1 skip: file_intent/fastpath_off -> agent loop")
            if (not _gen_block0) and _gen0 and not _data0 and not _code0 and not _strict0 and len(str(text)) >= 6 and "[GAMA_FORCE_AGENT]" not in str(text):
                try:
                    emit_gama("💬 %s" % str(text)[:100])
                except Exception:
                    pass
                _lm = [{"role": "system", "content": _sys_prompt()}]
                try:
                    _lm += list(hist)[-4:]
                except Exception:
                    pass
                _lm.append({"role": "user", "content": text})
                _gr0 = llm_chat_stream(_lm, model=_model, timeout=int(os.environ.get("GAMA_AGENT_LLM_TIMEOUT", "90")),
                                       on_content=lambda _d: emit_event({"type": "gama_text", "text": _d}),
                                       on_reason=lambda _d: emit_event({"type": "gama_reason", "text": _d}))
                if _gr0.get("ok"):
                    _gs0 = ((_gr0.get("message") or {}).get("content") or "").strip()
                    _wrok0, _gs0f = _word_range_fix(text, _gs0) if _gs0 else (True, _gs0)
                    if (not _agent_first()) and _gs0f and _wrok0 and not _is_code_task(text) and not _is_sysfact(text) and not _chat_only_answer_bad(_gs0f):
                        try:
                            _hu3 = _hist_store_utext(sid, text)
                            if not (hist and str(hist[-1].get("role") or "") == "user"
                                    and _hist_sig(hist[-1].get("content")) == _hist_sig(_hu3)):
                                hist.append({"role": "user", "content": _hu3})
                            hist.append({"role": "assistant", "content": _gs0f, "steps": ["fast-chat"]})
                        except Exception:
                            pass
                        log("GEN_DIRECT_FP_V1 -> stream (%s)" % _gr0.get("via"))
                        return {"ok": True, "say": _gs0f, "steps": 1, "engine": "chat", "model": _gr0.get("via"), "trajectory": []}
                log("GEN_DIRECT_FP_V1 fallback -> puni tok")
        except Exception as _ge0:
            log("GEN_DIRECT_FP_V1 skip: %s" % _ge0)
        # multi-task/plan grananja — inace upadne u agent loop i trosi minute.
        try:
            _sa0 = self_answer(text)
            if _sa0:
                log("FASTPATH self_knowledge (early)")
                return _sa0
        except Exception as _sae0:
            log("SELF_ANSWER_EARLY_V1 skip: %s" % str(_sae0)[:90])
        if not _TS_DENY and not _plan_is_complex(text):
            try:
                _brE = business_router(text)
                if _brE:
                    log("FASTPATH business_router (pre-mem)")
                    return _brE
            except Exception as _brEe:
                log("BUSINESS_ROUTER_EARLY_V1 greska: %s" % str(_brEe)[:120], "warn")
        # (try_fast_prose already attempted earlier in this turn; do not retry it here)
        # CODEGEN_FAST_V1 (2026-11-18): generisanje funkcije/klase -> 1 LLM + lokalni test.
        try:
            _cg0 = try_fast_codegen(text)
            if _cg0:
                log("FASTPATH codegen (pre-mem)")
                return _cg0
        except Exception:
            pass
        try:
            _img0 = try_fast_image(text) if (_SI and not _plan_is_complex(text)) else None
            if _img0:
                log("FASTPATH image (pre-mem)")
                return _img0
        except Exception:
            pass
        try:
            _rb0 = try_fast_rabat_ctx(text, hist) if (_SI and not _plan_is_complex(text)) else None
            if _rb0:
                log("FASTPATH rabat-ctx (pre-mem)")
                return _rb0
        except Exception:
            pass
        try:
            _ma0 = math_answer(text) if (_SI and not _plan_is_complex(text)) else None
            if _ma0:
                log("FASTPATH math (pre-mem)")
                return _ma0
        except Exception:
            pass
        try:
            _rp0e = try_fast_repomap(text) if not _TS_DENY else None
            if _rp0e:
                log("FASTPATH repomap (early)")
                return _rp0e
        except Exception:
            pass
        try:
            _mr0e = try_fast_memory(text) if not _TS_DENY else None
            if _mr0e:
                log("FASTPATH memory (early)")
                return _mr0e
        except Exception:
            pass
        try:
            _zk0e = try_fast_znakovi(text) if not _TS_DENY else None
            if _zk0e:
                log("FASTPATH znakovi (early)")
                return _zk0e
        except Exception:
            pass
        _pm = text if (_SI and not _plan_is_complex(text)) else ""  # SINGLE_INTENT_GATE_V1: no false triggers
        try:
            _dc0 = db_count(_pm) if _pm else None
            if _dc0:
                log("FASTPATH dbcount (pre-mem)")
                return _dc0
        except Exception:
            pass
        try:
            _bz0 = try_fast_baze(_pm) if _pm else None
            if _bz0:
                log("FASTPATH baze (pre-mem)")
                return _bz0
        except Exception:
            pass
        try:
            _rp0 = try_fast_repomap(_pm) if _pm else None
            if _rp0:
                log("FASTPATH repomap (pre-mem)")
                return _rp0
        except Exception:
            pass
        try:
            _mr0 = try_fast_memory(_pm) if _pm else None
            if _mr0:
                log("FASTPATH memory (pre-mem)")
                return _mr0
        except Exception:
            pass
        try:
            _sf0 = try_fast_sid_fact(_pm, sid) if _pm else None
            if _sf0:
                log("FASTPATH sid_fact (pre-mem)")
                return _sf0
        except Exception:
            pass
        try:
            _pdf0 = try_fast_pdf(_pm) if _pm else None
            if _pdf0:
                log("FASTPATH pdf (pre-mem)")
                return _pdf0
        except Exception:
            pass
        try:
            _cj0 = try_fast_cijena(_pm) if _pm else None
            if _cj0:
                log("FASTPATH cijena (pre-mem)")
                return _cj0
        except Exception:
            pass
        try:
            _fl0 = try_fast_remote(_pm) if _pm else None
            if _fl0:
                log("FASTPATH remote (pre-mem)")
                return _fl0
        except Exception:
            pass
        try:
            _sf0 = try_fast_send_file(_pm) if _pm else None
            if _sf0:
                log("FASTPATH send_file (pre-mem)")
                return _sf0
        except Exception:
            pass
        try:
            _vf0 = try_fast_vision_local(_pm) if _pm else None
            if _vf0:
                log("FASTPATH vision (pre-mem)")
                return _vf0
        except Exception:
            pass
        try:
            _ml0 = try_fast_mail(_pm) if _pm else None
            if _ml0:
                log("FASTPATH mail (pre-mem)")
                return _ml0
        except Exception:
            pass
        try:
            _si0 = try_fast_sistem(_pm) if _pm else None
            if _si0:
                log("FASTPATH sistem (pre-mem)")
                return _si0
        except Exception:
            pass
        try:
            _dc0 = try_fast_doc(_pm) if _pm else None
            if _dc0:
                log("FASTPATH doc (pre-mem)")
                return _dc0
        except Exception:
            pass
        try:
            _cl0 = try_fast_changelog(_pm) if _pm else None
            if _cl0:
                log("FASTPATH changelog (pre-mem)")
                return _cl0
        except Exception:
            pass
        try:
            _rc0 = try_fast_recap(_pm) if _pm else None
            if _rc0:
                log("FASTPATH recap (pre-mem)")
                return _rc0
        except Exception:
            pass
        try:
            _qr0 = try_fast_qr(_pm) if _pm else None
            if _qr0:
                log("FASTPATH qr (pre-mem)")
                return _qr0
        except Exception:
            pass
    _hist_agent = _hist_for_agent(sid)   # CTX_AGENT_CAP_V1
    try:
        if (not _external_profile()) and SM is not None and (_intent_allows("code_work", text=text, sid=sid)
                               or _intent_kind(sid) in ("action", "research")):
            messages = SM.build_context(text, _hist_agent)
            try:  # SYSTEM_PROMPT_KEEP_V2: pravila (SQL sema, Decimal, [FILE:], evidence) uvijek prva
                _SP0 = _sys_prompt()  # GAMA_PROFILE_V1
                if not any(str(m.get("content") or "") == _SP0 for m in messages if isinstance(m, dict)):
                    _drop_gama = (not _profile_business())
                    messages = [{"role": "system", "content": _SP0}] + [
                        m for m in messages
                        if not (isinstance(m, dict) and m.get("role") == "system"
                                and str(m.get("content") or "").startswith("Ti si GAMACODE")
                                and (_drop_gama or len(str(m.get("content") or "")) < 900))]
            except Exception:
                pass
        else:
            messages = [{"role": "system", "content": _sys_prompt()}] + _hist_agent + [{"role": "user", "content": text}]
            try:
                _paths_t = _re.findall(r"(/[\w./-]+\.[A-Za-z0-9]{1,6})", str(text or ""))
                _own_t = [x for x in _paths_t if not _re.search(r"(?i)(^|/)(test_|conftest)", x)]
                _paths_t = [x for x in _paths_t if x not in _own_t]
                if _own_t and not _paths_t:
                    messages.append({"role": "system", "content":
                                     "Zadatak se tice samo: %s. Ako u direktoriju postoje drugi testovi "
                                     "koji padaju (npr. testovi za druge fajlove), NE popravljaj ih i ne "
                                     "mijenjaj njihove fajlove — pokreni test za svoj fajl i zavrsi."
                                     % ", ".join(_own_t[:4])})
            except Exception:
                pass
    except Exception:
        messages = [{"role": "system", "content": _sys_prompt()}] + _hist_agent + [{"role": "user", "content": text}]
    try:  # EVIDENCE_INHERIT_V1: nastavak nasljedjuje bundle (edits/tests) u promptu
        if _intent_allows("code_work", text=text, sid=sid):
            import gama_evidence as _GEh
            _bh = _GEh.get(sid)
            _sh = _GEh.summary(_bh, lang=_lang_of_text())
            if _sh and ((_bh or {}).get("edits") or ((_bh or {}).get("tests") or {}).get("ran")):
                messages.append({"role": "system", "content":
                    "EVIDENCE_BUNDLE (runtime, stanje do sada): " + _sh +
                    "\nOve cinjenice su izvrsene u ovom zahtjevu (i prije tvog nastavka). "
                    "NE tvrdi da nema izmjena ako ih bundle navodi; ne ponavljaj vec izvrsene izmjene."})
                log("EVIDENCE_INHERIT_V1: edits=%d tests=%s sid=%s" % (
                    len((_bh or {}).get("edits") or []), bool((( _bh or {}).get("tests") or {}).get("ran")),
                    str(sid or "")[:40]))
    except Exception:
        pass
    try:
        import gama_edit_quality as _GEQ
        try:
            _eq_repo = os.path.abspath(WORKDIR) if WORKDIR else os.getcwd()
        except Exception:
            _eq_repo = os.getcwd()
        _sib = _GEQ.sibling_hint_line(_eq_repo, text)
        if _sib:
            messages.append({"role": "system", "content": _sib})
            log("SIBLING_HINT: %s" % _sib[:150])
    except Exception:
        pass
    try:  # CTX_AGENT_FACTS_V1: limiti/todo/checkpoint uvijek u system promptu
        _hf_a = _hard_facts(sid)
        if _hf_a and messages and isinstance(messages[0], dict) and messages[0].get("role") == "system":
            messages[0]["content"] = (str(messages[0].get("content") or "").rstrip()
                                      + "\n\nTVRDI PODACI (deterministicki; ne mijenjaj):\n" + _hf_a)
    except Exception as _hfa:
        log("CTX_AGENT_FACTS_V1 skip: %s" % str(_hfa)[:90], "warn")
    try:
        messages, _mmvia = _mm_apply_to_messages(messages, model=model)
        if _mmvia:
            log("MULTIMODAL_TURN_V1 sid=%s via=%s" % (str(sid or "")[:30], _mmvia))
    except Exception as _mme:
        log("MULTIMODAL_TURN_V1 skip: %s" % str(_mme)[:120], "warn")
    try:
        # PREFETCH_TARGETED_V1 -> PREFETCH_STEPS_TRADEOFF_V1 (2026-12-01): mjereno da gasenje
        _pf_named = True
        if str(os.environ.get("GAMA_PREFETCH_TARGETED", "0")).strip().lower() in ("1", "true", "on", "yes"):
            _pf_named = bool(_re.search(r"[/\w.-]+\.(?:py|js|ts|tsx|jsx|go|rs|java|rb|php|cs|c|cpp|h|sql|sh|md|json|ya?ml)\b", str(text or "")))
        _sa_fast_pf = False
        try:
            _sa_fast_pf = bool((_superadmin(str(sid or "")) or _no_limit()) and not re.search(r"(?i)(popravi|ispravi|fix|bug|refaktor|refactor|pytest|testovi|padaju)", str(text or "")))
        except Exception:
            _sa_fast_pf = False
        _pfA = _prefetch_files(text, proj=os.environ.get("GAMA_PROJECT_DIR") or _code_project_dir(text)) if (_pf_named and _intent_needs_repo() and not _sa_fast_pf) else ""
        if _pfA:
            messages.insert(1, {"role": "system", "content": _pfA})
    except Exception:
        pass
    _simple_w = False
    try:
        _sw_path = _re.search(r"(/[\w./-]+\.(?:py|js|ts|tsx|go|rs|sh|json|md|html|css|txt|csv))", str(text or ""))
        _sw_verb = _re.search(r"(?i)\b(upisi|upi[sš]i|napisi|napi[sš]i|napravi|kreiraj|create|write|dodaj fajl)\b", str(text or ""))
        _sw_bug = _re.search(r"(?i)\b(popravi|ispravi|fix|refaktor|refactor|bug|test\w*|gresk\w*|pada|fails?)\b", str(text or ""))
        _simple_w = bool(_sw_path and _sw_verb and not _sw_bug)
    except Exception:
        _simple_w = False
    if _simple_w:
        log("SIMPLE_WRITE_CONTEXT_V1: preskacem repo mapu/explore (jedan novi fajl)")
    try:  # CODEINDEX_CTX_V1 (batch194): bounded read-only lexical snippets in a tail system message
        if (_code_like(text) and _pre_budget_left(sid) > 2 and not _simple_w and not _sa_fast_pf
                and str(os.environ.get("GAMA_CODEINDEX_CTX", "1")).strip().lower() not in ("0", "false", "off", "no")):
            _ci_pdir = os.environ.get("GAMA_PROJECT_DIR") or _code_project_dir(text)
            if _ci_pdir:
                from gama_core.integrations.code_index_context import inject_code_index_context as _inject_cictx
                _ci_t0 = time.time()
                messages, _ci_meta = _inject_cictx(messages, _ci_pdir, str(text or ""))
                if _ci_meta.get("injected"):
                    log("CODEINDEX_CTX_V1: hits_chars=%d ms=%d proj=%s" % (
                        int(_ci_meta.get("chars") or 0),
                        int((time.time() - _ci_t0) * 1000), _ci_pdir))
    except Exception as _ci_e:
        log("CODEINDEX_CTX_V1 skip: %s" % str(_ci_e)[:100])
    try:
        if not (_pre_budget_left(sid) > 3):
            log("PREAGENT_BUDGET_V1: preskocena mapa repoa (budzet potrosen)", "warn")
        if _code_like(text) and _pre_budget_left(sid) > 3 and not _simple_w and not _sa_fast_pf:
            _pdir = os.environ.get("GAMA_PROJECT_DIR") or _code_project_dir(text)
            _has_path = bool(_re.search(r"/\S+\.(?:py|js|ts|tsx|jsx|go|rs|java|rb|php|cs|c|cpp|h|sql|sh)\b", str(text or "")))
            _cwd_proj_ok = False
            try:
                _cwd_now = os.path.abspath(os.path.join(_pdir or "", "")) if _pdir else ""
                if _pdir and not _has_path and os.path.abspath(_pdir) == os.path.abspath(os.getcwd()):
                    _cwd_proj_ok = any(os.path.exists(os.path.join(_pdir, _mk)) for _mk in
                                       (".git", "pyproject.toml", "package.json", "setup.py", "go.mod", "Cargo.toml"))
            except Exception:
                _cwd_proj_ok = False
            if _pdir and (_cwd_proj_ok or not (not _has_path and os.path.abspath(_pdir) == os.path.abspath(os.getcwd()))):
                # tree-sitter graph is more precise than the regex map (5103: test_assertrewrite in top-5,
                _rm2 = None
                if str(os.environ.get("GAMA_REPOMAP2_CTX", "1")).strip().lower() not in ("0", "false", "off", "no"):
                    try:
                        _rm2 = _repomap2(_pdir, query=str(text or "")[:1200],
                                         budget=int(os.environ.get("GAMA_REPOMAP2_BUDGET", "2500") or 2500),
                                         timeout=max(5.0, min(45.0, _pre_budget_left(sid))))
                    except Exception as _rme:
                        log("REPOMAP2 skip: %s" % str(_rme)[:80])
                try:
                    _tr = _trace()
                    if _tr and _rm2:
                        _tr.mark(str(sid or ""), "repomap2", ms=int(_rm2.get("ms") or 0), files=int(_rm2.get("files") or 0))
                except Exception:
                    pass
                if _rm2 and (_rm2.get("map") or ""):
                    _topf = ""
                    try:
                        import re as _re3
                        _fl = _re3.findall(r"(?m)^\s*([\w./-]+\.(?:py|js|ts|go|rs))\b", str(_rm2["map"]))
                        _seenf = []
                        for _f in _fl:
                            if _f not in _seenf:
                                _seenf.append(_f)
                        if _seenf:
                            _topf = ("\n\nNAJRELEVANTNIJI FAJLOVI (grep-uj ISKLJUCIVO u njima prije izmjene):\n"
                                     + "\n".join("- " + _f for _f in _seenf[:8]))
                    except Exception:
                        _topf = ""
                    messages.insert(1, {"role": "system", "content": "MAPA REPOA (rangirano po relevantnosti):\n" + str(_rm2["map"])[:6000] + _topf})
                    # UNION_LOCATE_V1: locate_api (hit 14/17) UVIJEK pored mape
                    try:
                        import locate_api as _LA
                        _lr = _LA.locate(_pdir, str(text or "")[:4000]) or {}
                        _lblk = _LA.format_block(_lr, limit=6, max_chars=1800)
                        if _lblk:
                            messages.insert(1, {"role": "system", "content": _lblk})
                            log("UNION_LOCATE_V1: locate_api %d kandidata" % len(_lr.get("candidates") or []))
                    except Exception as _ule:
                        log("UNION_LOCATE_V1 skip: %s" % str(_ule)[:80])
                    log("REPOMAP2_IN_CONTEXT_V1: %d znakova, %d fajlova, %sms" % (len(str(_rm2["map"])), int(_rm2.get("files") or 0), _rm2.get("ms")))
                _cmap = _code_repo_map(_pdir, query=str(text or ""))
                if _cmap:
                    messages.insert(1, {"role": "system", "content": _cmap})
                    log("CODE_REPO_MAP_V2: %d znakova proj=%s" % (len(_cmap), _pdir))
    except Exception as _cme:
        log("CODE_REPO_MAP_V2 greska: %s" % str(_cme)[:120])
    try:
        if (_code_like(text) and _pre_budget_left(sid) > 2 and not _sa_fast_pf
                and str(os.environ.get("GAMA_ISSUE_LOCALIZE", "1")).strip().lower() not in ("0", "false", "off", "no")):
            _pdir2 = os.environ.get("GAMA_PROJECT_DIR") or _repo_from_text(text) or _code_project_dir(text)
            try:  # TESTS_BY_ISSUE_V1 (2026-12-04, mjereno hit@1 9/17 hit@5 11/17, 0 LLM, 1.4s)
                if _simple_w:
                    raise RuntimeError("simple_write")
                import gama_tests_by_issue as _tbi
                _ti = _tbi.tests_for_issue(_pdir2, str(text or ""), k=3) or []
                if _ti:
                    _lines = ["VIDLJIVI TEST FAJLOVI ZA OVAJ ISSUE (procitaj ih prije izmjene):"]
                    for _sc, _rel in _ti[:3]:
                        _lines.append("- %s (skor %s)" % (_rel, _sc))
                    messages.insert(1, {"role": "system", "content": "\n".join(_lines)[:1200]})
                    log("TESTS_BY_ISSUE_V1: %d testova" % len(_ti[:3]))
            except Exception:
                pass
            try:  # TEST_ANCHOR_V1
                _ta = None if _simple_w else _test_anchor_pack(text, _pdir2, sid=sid)
                if _ta:
                    messages.insert(1, {"role": "system", "content": _ta})
                    log("TEST_ANCHOR_V1: %d znakova" % len(_ta))
            except Exception:
                pass
            try:  # EXPLORE_PACK_V1
                if _pre_budget_left(sid) > 3 and not _simple_w:  # PREAGENT_BUDGET_V1 + SIMPLE_WRITE_CONTEXT_V1
                    _ep = _explore_pack(text, _pdir2)
                    if _ep:
                        messages.insert(1, {"role": "system", "content": _ep})
                        log("EXPLORE_PACK_V1: %d znakova %s" % (len(_ep), os.path.basename(_pdir2)))
                else:
                    log("PREAGENT_BUDGET_V1: preskocen explore pack", "warn")
            except Exception:
                pass
            _loc = _repo_locate(text, _pdir2)
            # (measured: 2.1 KB, 93 ms, gold function name in the block 10/10; prefetch of the same file is ~10x larger).
            try:
                if str(os.environ.get("GAMA_FILE_CTX", "1")).strip().lower() not in ("0", "false", "off", "no") and _loc:
                    import gama_filectx as _fc
                    _top = ""
                    for _ln2 in str(_loc).splitlines():
                        _m2 = _re.match(r"^\s*\d+\.\s+([^:]+)(?::(\d+))?", _ln2)
                        if _m2 and _m2.group(1).strip().endswith((".py",)):
                            _top = _m2.group(1).strip()
                            break
                    if _top:
                        _fblk = _fc.block(_pdir2, _top, max_chars=2500)
                        if _fblk:
                            messages.insert(1, {"role": "system", "content": _fblk})
                            log("FILE_CTX_V1: %d znakova %s" % (len(_fblk), _top))
            except Exception as _fce:
                log("FILE_CTX_V1 skip: %s" % str(_fce)[:90])
            try:
                if _pdir2:
                    _baseline_gate_start(text, _pdir2, sid=sid)
            except Exception:
                pass
            if _loc:
                messages.insert(1, {"role": "system", "content": _loc})
                log("ISSUE_LOCALIZE_V1: %d znakova proj=%s" % (len(_loc), _pdir2))
    except Exception as _ile:
        log("ISSUE_LOCALIZE_V1 greska: %s" % str(_ile)[:100])
    try:
        _tdi = _todo_read(sid) if sid else {}
        _tit = (_tdi or {}).get("items") or []
        if _tit:
            _tl = []
            for _x in _tit[:15]:
                _st = "done" if _x.get("done") else str(_x.get("status") or "todo")
                _tl.append("- [%s] %s" % (_st, str(_x.get("text") or "")[:160]))
            messages.insert(1, {"role": "system", "content": "TODOS (drzi se plana; azuriraj todo_write):\n" + "\n".join(_tl)})
    except Exception:
        pass
    try:
        _imgs = _re.findall(r"(/[\w./-]+\.(?:png|jpg|jpeg|webp))", str(text or ""), _re.I)[:3]
        _img_txt = []
        for _ip in _imgs:
            try:
                if os.path.isfile(_ip) and os.path.getsize(_ip) < 20 * 1024 * 1024:
                    _dr = _drawing_read(_ip)
                    if _dr.get("ok"):
                        _img_txt.append("SLIKA %s: size=%s, OCR=%s" % (
                            _ip, _dr.get("size"), str(_dr.get("ocr") or "")[:1500]))
            except Exception:
                pass
        if _img_txt:
            messages.insert(1, {"role": "system", "content": "AUTOMATSKI PROCITANE SLIKE:\n" + "\n".join(_img_txt)})
            log("IMG_AUTO_V1: %d slika" % len(_img_txt))
    except Exception:
        pass
    try:  # ORCHESTRATE_V1: plan + parallel tools + verification
        if (not _external_profile()) and _orchestrate_intent(text):
            messages.insert(1, {"role": "system", "content":
                "ORCHESTRATE_V1: napravi kratak plan (3-6 koraka) i izvrsi ga alatima. Nezavisne korake radi "
                "paralelno (vise alata u istom odgovoru). Za svaku tvrdnju navedi dokaz (alat/rc/broj). "
                "Ako zadatak trazi vise izvora, koristi vise upita; na kraju sazmi rezultat i provjeri ga. "
                "Za cijene/stanje/sifre koristi SQL alat (SELECT sifmat,nazivmat,vpc,mpc,jm FROM mat WHERE sifmat='XHD211'), "
                "NE hc/shell. Za vise paralelnih podzadataka koristi `subagent_batch` (tasks[]), a za drugo misljenje "
                "`sister` (agent=claude ili codex). NE koristi plugin__agentctl/plugin__agentmem; ne ponavljaj isti alat."})
    except Exception:
        pass
    try:
        if (not _external_profile()) and _re.search(r"(?i)(u\s+memoriji|iz\s+memorije|istra[z\u017e]i|pretra[z\u017e]i|koji\s+je\s+najbolj|uporedi|analiziraj)", str(text)):
            messages.insert(1, {"role": "system", "content":
                "MEMORY_RESEARCH_V1: ne odgovaraj iz prvog memory_search hita. Napravi 4-6 RAZLICITIH upita "
                "(treniran model, LoRA/QLoRA, benchmark accuracy, local, qwen, ime modela), pa memory_read za top fajlove; "
                "uporedi metrike i reci koji je najbolji + izvor (fajl)."})
    except Exception:
        pass
    try:
        if _code_like(text):
            _ws = _working_set(sid)
            if _ws:
                messages.insert(1, {"role": "system", "content": "RADNI SET (ne zaboravi):\n" + _ws})
    except Exception:
        pass
    try:  # CODE_VERIFY_STATE_V1: svjez brojac auto-verifikacije po zahtjevu
        _CODE_VERIFY_TL.rounds = 0
        _CODE_VERIFY_TL.persist_rounds = 0
        _CODE_VERIFY_TL.deliv_rounds = 0
        _CODE_VERIFY_TL.review_rounds = 0
        _CODE_VERIFY_TL.t0 = time.time()
    except Exception:
        pass
    try:  # UNDO_JOURNAL_V1: fresh change journal per request (for /undo_edit)
        _journal_reset()
    except Exception:
        pass
    try:
        _sfA = _sid_fact_get(sid)
        if _sfA:
            messages.insert(1, {"role": "system", "content": "SESIJSKI PODACI (korisnik je rekao da zapamtis; ovo su cinjenice ove sesije; koristi ih tacno, ne odbijaj i ne trazi alate za njih; ako ima vise verzija, NAJNOVIJI je vazeci): " + " | ".join(_sfA[-30:])})
    except Exception:
        pass
    try:
        try:
            _hh0 = _hist_for_agent(sid) or []
            _has_hist = any(isinstance(m, dict) and m.get("role") in ("user", "assistant")
                            and str(m.get("content") or "").strip() for m in _hh0)
            if _has_hist:
                messages.insert(1, {"role": "system", "content":
                    "HISTORIJA JE IZVOR: ako se pitanje odnosi na raniji razgovor, PRVO pregledaj "
                    "historiju i SAZETAK prije alata. Ako je raniji odgovor bio 'Nema podatka'/'Ne znam' "
                    "a historija sadrzi ime/datum/broj, NE ponavljaj ga — ispravi ga i navedi tacan "
                    "citat iz razgovora (izvor: razgovor)."})
        except Exception:
            pass
    except Exception:
        pass
    try:
        _stub_note(text, proj=(os.environ.get("GAMA_PROJECT_DIR") or _code_project_dir(text) or ""), sid=sid)
    except Exception as _sne:
        log("STUB_UNCHANGED_V1 skip: %s" % str(_sne)[:90])
    try:
        # -> change files from THIS session (proof: human bench task 4, 23 steps of wandering,
        _corr = bool(_re.search(r"(?i)\b(ne valja|nije dobro|promijeni|prepravi|ispravi|umjesto|"
                                r"zamijeni to|prebaci|koriguj|popravi to)\b", str(text)))
        _has_path = bool(_re.findall(r"(/[^\s,;:()\[\]'\"]+)", str(text)))
        if _corr and not _has_path:
            try:
                _arts = _artifacts_for(sid) or []
            except Exception:
                _arts = []
            _ap = [str(a.get("path")) for a in _arts[-5:] if isinstance(a, dict) and a.get("path")]
            if _ap:
                messages.insert(1, {"role": "system", "content":
                                    "KONTEKST (nastavak sesije): zadnji fajlovi koje smo radili: %s. "
                                    "Korisnik kaze 'promijeni/popravi' bez putanje — mijenjaj OVE fajlove."
                                    % ", ".join(_ap)})
                log("CONTEXT_CARRY_V1: %d fajlova (%s)" % (len(_ap), ", ".join(os.path.basename(x) for x in _ap[:3])))
    except Exception as _cce:
        log("CONTEXT_CARRY_V1 skip: %s" % str(_cce)[:100])
    try:  # RESUME_V1: "continue" -> last steps from the journal, without repetition
        if _re.match(r"^\s*(nastavi|continue|nastavi od|gde si stao|gdje si stao)\b", str(text), _re.I):
            _jt = _jr_tail(sid, 8)
            if _jt:
                messages.insert(1, {"role": "system", "content": "NASTAVAK (zadnji koraci iz ove sesije; NE ponavljaj zavrsene):\n" + _jt})
                log("RESUME_V1: sid=%s lines=%d" % (str(sid)[:40], _jt.count("\n") + 1))
    except Exception:
        pass

    def _po_add(_m):
        try:
            _lastu = -1
            for _ii in range(len(messages) - 1, -1, -1):
                _mm = messages[_ii]
                if isinstance(_mm, dict) and str(_mm.get("role") or "") == "user":
                    _lastu = _ii
                    break
            if _lastu > 0:
                messages.insert(_lastu, _m)
            else:
                messages.append(_m)
        except Exception:
            messages.append(_m)

    try:  # CROSS_SESSION_CONV_MEMORY_V1: every new session/agent remembers earlier conversations
        _cmb = _conv_memory_block(text, sid)
        if _cmb:
            _po_add({"role": "system", "content": _cmb})
            log("CONV_MEMORY_V1: injected chars=%d sid=%s" % (len(_cmb), str(sid or "")[:30]))
    except Exception as _cme:
        log("CONV_MEMORY_V1 skip: %s" % str(_cme)[:100], "warn")
    try:
        # GENERAL_NO_INTERNAL_FLEET_V1: proizvodni general profil ne ubacuje internu remote.
        if _profile() == "business" and not any("remote_KNOWLEDGE_V1" in str(m.get("content") or "") for m in messages if isinstance(m, dict)):
            messages.insert(1, {"role": "system", "content": remote_KNOWLEDGE_V1})
    except Exception:
        pass
    try:
        if (_profile() == "business"
                and not any("DB_SCHEMA_HINT_V1" in str(m.get("content") or "") for m in messages if isinstance(m, dict))
                and _re.search(r"(?i)(baz[aiu]|\bsql\b|kupc|artikl|cijen|zalih|ponud|faktur|mat\b)", str(text or ""))):
            messages.insert(1, {"role": "system", "content": DB_SCHEMA_HINT_V1})
            log("DB_SCHEMA_HINT_V1: ubacen (poslovni zadatak)")
    except Exception as _dbe:
        log("DB_SCHEMA_HINT_V1 skip: %s" % str(_dbe)[:90])
    try:
        if _profile() != "general" and not _external_profile():
            _fs = fleet_summary()
            if _fs:
                messages.insert(1, {"role": "system", "content": _fs})
    except Exception:
        pass
    try:  # MEMORY_INJECT_V1: nasa memorija u prompt (memory + dnevnik + CBR)
        _code_nomem = False
        try:
            _mem_sig2 = _re.search(r"(?i)(memorij|zapamti|sje[cć]a|prethodn|ranije|pro[sš]li put|nastavi|kontekst)", str(text or ""))
            _code_nomem = bool(_code_like(text)) and not _mem_sig2
            if (not _code_nomem) and (not _mem_sig2) and _re.search(
                    r"(?i)(napisi|napiši|napravi|kreiraj|sastavi|izvezi|export)\b.{0,80}"
                    r"(fajl|\.md|\.txt|\.pdf|\.docx|\.xlsx|\.csv|dokument|izvje[sš]taj|report)", str(text or "")):
                _code_nomem = True
            if (not _code_nomem) and (not _mem_sig2):
                # symbol/git) don't need personal memory — and the memory pack was adding 5-15 s.
                if _re.search(r"(?i)(koliko\s+(linij|redov|bajt)|validan|cijen\w*|gdje\s+je\s+definisan|"
                              r"sta\s+je\s+promijenjeno|grana|commit)", str(text or "")):
                    _code_nomem = True
        except Exception:
            _code_nomem = False
        _mp = "" if _code_nomem else _memory_pack(text, sid=sid)
        if _mp:
            _po_add({"role": "system", "content": _mp})
        try:  # FRESH_MEM_GREP_V1: fresh records immediately, without waiting for the index
            # FRESH_MEM_GREP_NO_BENCH_V1 (2026-12-07, HANG_DUMP: _fresh_mem_grep -> getsize nad
            # what to look for in the pytest bug, and in the meantime it had grown to ~300 MB of reports).
            _fmg_ok = True
            try:
                if str(sid or "").startswith("swe-") or _intent_allows("code_work", text=str(text or "")):
                    _fmg_ok = False
                elif str(os.environ.get("GAMA_FRESH_MEM_GREP", "1")).strip().lower() in ("0","false","off","no"):
                    _fmg_ok = False
            except Exception:
                _fmg_ok = True
            _fmg = _fresh_mem_grep(text, sid=sid) if (_fmg_ok and not _external_profile() and _ms_mem_allowed(text, sid)) else ""
            if _fmg:
                _po_add({"role": "system", "content": "SVIEZI ZAPISI IZ MEMORIJE (pouzdano, koristi ih):\n" + _fmg})
        except Exception:
            pass
    except Exception:
        pass
    try:
        _hv = [m for m in list(hist or []) if isinstance(m, dict) and m.get("content")
               and not _SESS_DENY_RE.search(str(m.get("content") or ""))]
        if _hv:
            _rec = []
            for _m in _hv[-6:]:
                _role = "ti" if _m.get("role") == "user" else "ja"
                _rec.append("- %s: %s" % (_role, _re.sub(r"\s+", " ", str(_m.get("content"))).strip()[:220]))
            _po_add({"role": "system", "content":
                     "KONTEKST OVE SESIJE (zadnjih 6 poruka; koristi ga i NIKAD ne reci da nemas pristup):\n" + "\n".join(_rec)})
    except Exception:
        pass
    try:
        _eyeq = any(k in _folda((text or "").lower()) for k in ("ekran","ekranu","vidi","vidis","vidiš","slik","screenshot","skrin","prozor","sta je na","šta je na","gledaj","ocima","očima"))
        if _eyeq and _named_remote_node(text) is None and os.path.exists(EYES_CTX) and (time.time() - os.path.getmtime(EYES_CTX) < 120):
            etxt = open(EYES_CTX, encoding="utf-8", errors="replace").read().strip()
            if etxt:
                _po_add({"role": "system", "content": "Trenutno na ekranu (svjeze): " + etxt[:400]})
    except Exception:
        pass
    _fp = None
    if _fp:
        log("FASTPATH ponuda kupac=%s stavke=%s" % _fp)
        return _run_ponuda_fast(_fp[0], _fp[1])
    _tfp = _folda((text or "").lower())
    _ponuda_task = False
    if _biz_fp_allowed() and (not _re.search(_PONUDA_NEG, str(text or ""))) and (any(w in _tfp for w in ("ponud", "predracun")) or _ponuda_drop_req(text) or _ponuda_compare_req(text)) and not (_re.search(r"moje\s+podatke|iz\s+razgovora", _tfp) and not _re.search(r"kupac|konto", _tfp)) and len(_tfp) < 1500 and not any(w in _tfp for w in ("word dokument", "docx dokument", "sa tekstom", "koji je broj", "ukupan iznos", "posalji", "poslaji", "prebaci", "sumiraj", "objasni", "kako se", "ko je", "sta znas", "šta znaš", "sjeti", "sjecas", "sjećaš", "memorij", "iz memorije", "historij", "istorij", "pregled", "koja je bila", "koje ponude", "sazmi", "sažmi", "sazetak", "sažetak", "izdvoj", "izdvoji", "prioritiz", "primopredaj", "taskov", "zadac", "zadatak", "rezimiraj", "analiziraj", "sta prvo", "šta prvo", "task list", "navi listu", "email", "mejl", "mail", "draft", "nacrt", "napisi", "napiši", "bez slanja",
                                    "podsjet", "zakaz", "zakaž", "sastanak", "termin", "podsjetnik")):  # C13_SUMMARY_GUARD_V1 + MULTI_ACTION_V1
        _dr = _ponuda_drop_ctx(text, _cur_sid_now()) or try_fast_ponuda_compare(text)
        if _dr is not None:
            return _dr
        if not any(w in _tfp for w in ("ponud", "predracun")):
            return None
        _pp = _ponuda_plan(text, text, (text + "\n" + (_ctx_tail(hist) if _ponuda_pronoun_ctx(text) else "")))
        if _pp.get("ok"):
            _pe = (_pp["kupac"]["naziv"], "|".join("%s:%s" % (x["code"], x["qty"]) for x in _pp["items"]))
            try:
                emit_gama("🔧 ponuda: %s | %s" % (_pe[0], _pe[1]))
            except Exception:
                pass
            _pf = _run_ponuda_fast(_pe[0], _pe[1])
            log("PONUDA_V4 -> %s" % ("fastpath (validated)" if _pf.get("ok") else "guard fail"))
            return _pf
        log("PONUDA_V4 plan fail: %s" % _pp.get("err"))
        return {"ok": False,
                "say": "I can't create the quote: %s. Provide the customer (name/account) and exact codes with quantities." % _pp.get("err"),
                "err": _pp.get("err"), "steps": 0, "fastpath": "ponuda-guard", "trajectory": []}
    _tl = (text or "").lower()
    _eyes_kw = ("na ekranu", "se vidi", "ocima", "očima", "sta radis", "šta radiš", "live",
                "prozor", "prozori", "prozore", "windows", "winlist")
    _cam_look = ("kamer" in _tl) and any(k in _tl for k in ("vidi", "vidis", "vidiš", "gledaj", "gledam", "pokazi", "pokaži", "uzivo", "uživo", "snimi", "slika", "sta je", "šta je"))
    _plan_words = any(k in _tl for k in ("plan", "detekcij", "pokret", "prepozn", "algorit", "napravi", "kako", "projekat", "ideja", "funkcij", "kod ", "skript", "objasni"))
    _file_task = bool(_re.search(r"(?i)(?:[/\\][^\s]+|\b\w+\.(?:txt|csv|json|py|md|xlsx|pdf)\b|\b(?:fajl\w*|file\w*|fs_read|fs_glob|fs_grep)\b)", text or ""))
    _screen_intent = any(_re.search(r"(?<!\w)" + _re.escape(k) + r"(?!\w)", _tl) for k in _eyes_kw) or _cam_look
    if _screen_intent and not _plan_words and not _file_task and not _fastpath_off() and _toolset_current() is None:
        _nh = _named_remote_node(text)
        if not _nh and _re.search(r'\b(prozor\w*|windows|winlist)\b', _tl):  # ROUT05: i lokalni cvor
            _wh = node_hits(text)
            _nh = _canon_node_name(_wh[0]) if _wh else (("localnode" if IS_SELF_localnode else _SELF_HOSTNAME) or "localnode")
        if _nh:
            _desc = _describe_node_windows(_nh)
            if _desc:
                try:
                    emit_gama("🔧 eyes: %s" % _nh)
                except Exception:
                    pass
                return {"ok": True, "say": ("Na ekranu **%s** (prozori): %s" % (_nh, _desc)),
                        "steps": 1, "fastpath": "eyes_node",
                        "trajectory": [{"tool": "hc", "args": {"host": _nh, "cmd": "windows"}, "ok": True}]}
        _etxt = ""
        try:
            if os.path.exists(EYES_CTX):
                _etxt = open(EYES_CTX, encoding="utf-8", errors="replace").read().strip()
        except Exception:
            pass
        return {"ok": True, "say": ("Trenutno na ekranu: " + _etxt) if _etxt else "Nema svjezeg opisa ekrana.",
                "steps": 1, "fastpath": "eyes", "trajectory": []}
    _sh = try_fast_shot(text) if (_SI and not _fastpath_off()) else None
    if _sh:
        try:
            emit_gama("\U0001F4F8 screenshot %s" % _sh)
        except Exception:
            pass
        _b64 = ""
        try:
            _r = fleet_hc(_sh, "screenshot_b64", timeout=120)
            _b64 = _extract_b64(_r) or ""
        except Exception:
            _b64 = ""
        if _b64:
            try:
                import base64 as _b64m
                _p = os.path.join(DATA_DIR, "out", "shot_%s.png" % _sh)
                with open(_p, "wb") as _f:
                    _f.write(_b64m.b64decode(_b64))
                if os.path.getsize(_p) > 1000:
                    return {"ok": True, "say": "Skrinsjot ekrana: **%s**\n[FILE: %s]" % (_sh, _p), "steps": 1,
                            "fastpath": "shot", "file": _p,
                            "trajectory": [{"tool": "hc", "args": {"host": _sh, "cmd": "screenshot_b64"}, "ok": True}]}
            except Exception:
                pass
        # fallback: marker (bot pokusava sam) — uz jasnu poruku
        return {"ok": False, "say": "Skrinsjot sa **%s**: nisam dobio sliku (cvor nedostupan/blokiran, npr. ESET na workstationu) [SHOT:%s]" % (_sh, _sh),
                "err": "screenshot_failed", "steps": 1, "fastpath": "shot",
                "trajectory": [{"tool": "hc", "args": {"host": _sh, "cmd": "screenshot_b64"}, "ok": False}]}
    _sm = _re.match(r'^\s*(?:pitaj\s+|pozovi\s+|pusti\s+|daj\s+mi\s+|hajde\s+)?(codex|dsh|claude|opencode|openhands|sestra|sestru)\b\s*[:\-]?\s*(.+)$', str(text or ""), _re.I)
    if (not _fastpath_off()) and (not _TS_DENY) and _sm and len((_sm.group(2) or "").strip()) >= 3:
        _sn = _sm.group(1).lower(); _sn = "opencode" if _sn in ("sestra", "sestru") else _sn
        _sp = _sm.group(2).strip()
        try:
            emit_gama("🤝 sestra %s: %s" % (_sn, _sp[:60]))
        except Exception:
            pass
        log("FASTPATH sestra %s: %s" % (_sn, _sp[:60]))
        if _sn == "openhands":  # OPENHANDS_ASYNC_V1: tezak (~40-75s) -> pozadina, ne blokiraj chat
            _oh = tool_openhands(_sp, background=True)
            return {"ok": True, "steps": 1, "fastpath": "sestra", "engine": "openhands",
                    "say": _oh.get("say") or "OpenHands radi u pozadini.",
                    "trajectory": [{"tool": "openhands", "args": {"prompt": _sp, "background": True}, "ok": True}]}
        _sr = sister_agent(_sp, prefer=_sn)
        _so = str(_sr.get("out") or "")
        return {"ok": bool(_sr.get("ok")), "steps": 1, "fastpath": "sestra", "engine": _sr.get("engine") or _sn,
                "tried": _sr.get("tried"),
                "say": ("**%s** (%s):\n%s" % (_sn, _sr.get("engine"), _so)) if _sr.get("ok")
                       else ("Sestra %s greska: %s" % (_sn, _sr.get("err"))),
                "trajectory": [{"tool": _sn, "args": {"prompt": _sp}, "ok": bool(_sr.get("ok"))}]}
    if (not _TS_DENY) and _tl.startswith(("pitaj claude", "claude:", "claude ", "pomoc od claude", "pomoć od claude")):
        _q = _re.sub(r'^(pitaj\s+claude|pomo[cć]\s+od\s+claude|claude)\s*[:\-]?\s*', '', text, flags=_re.I).strip() or text
        _cr = claude_ask(_q)
        return {"ok": bool(_cr.get("ok")), "fastpath": "claude", "steps": 1,
                "say": ("Claude: " + str(_cr.get("answer"))) if _cr.get("ok") else ("Claude greska: " + str(_cr.get("err"))),
                "trajectory": [{"tool": "claude", "args": {"prompt": _q}, "ok": bool(_cr.get("ok"))}]}
    _rsq = try_fast_research(text) if (_SI and not _fastpath_off()) else None
    if _rsq:
        try:
            emit_gama("🔬 research: %s" % _rsq[:70])
        except Exception:
            pass
        log("FASTPATH research q=%s" % _rsq[:60])
        _rrr = tool_research(_rsq)
        if _rrr.get("ok"):
            return {"ok": True, "say": _rrr.get("out") or "", "steps": 1, "fastpath": "research",
                    "engine": "research", "sources": _rrr.get("sources") or [],
                    "trajectory": [{"tool": "research", "args": {"question": _rsq}, "ok": True}]}
        log("FASTPATH research bez izvora -> dalje (web/agent)")
    _cwq = try_fast_crew(text) if (_SI and not _fastpath_off()) else None
    if _cwq:
        try:
            emit_gama("👥 crew: %s" % _cwq[:70])
        except Exception:
            pass
        log("FASTPATH crew goal=%s" % _cwq[:60])
        _cwr = tool_crew(_cwq, n=3)
        if _cwr.get("ok"):
            return {"ok": True, "say": _cwr.get("out") or "", "steps": 1, "fastpath": "crew",
                    "engine": "crew", "experts": _cwr.get("experts") or [],
                    "trajectory": [{"tool": "crew", "args": {"goal": _cwq}, "ok": True}]}
        log("FASTPATH crew bez rezultata -> dalje")
    _wq = try_fast_web(text) if (_SI and not _fastpath_off()) else None
    if _wq:
        try:
            emit_gama("🔧 web_search: %s" % _wq[:70])
        except Exception:
            pass
        _wr = _web_answer(_wq)
        if _wr:
            log("FASTPATH web q=%s" % _wq[:60])
            return _wr
    _cj = try_fast_cijena(text) if (_SI and not _fastpath_off()) else None
    if _cj:
        return _cj
    _ex = try_fast_export(text) if (_SI and not _fastpath_off()) else None
    if _ex:
        log("FASTPATH export -> %s" % _ex.get("say","")[:80])
        return _ex
    _fa = try_fast_freeapi(text) if (_SI and not _fastpath_off()) else None
    if _fa:
        log("FASTPATH freeapi via=%s" % _fa.get("via"))
        return _fa
    _ff = try_fast_file(text) if (_SI and not _fastpath_off()) else None
    if _ff:
        _mode = _ff[0]
        if _mode == "copy":
            _, _sn, _sp, _dn, _dp = _ff
            _r = file_copy(_sn, _sp, _dn, _dp)
            _say = ("Prebaceno %s:%s -> %s:%s (%s B)" % (_sn, _sp, _dn, _dp, _r.get("bytes", "?"))) if _r.get("ok") else ("File copy greska: " + str(_r.get("err")))
            return {"ok": bool(_r.get("ok")), "say": _say, "steps": 1, "fastpath": "file_copy",
                    "trajectory": [{"tool": "file_copy", "args": {"src": _sn, "src_path": _sp, "dst": _dn, "dst_path": _dp}, "ok": bool(_r.get("ok"))}]}
        if _mode == "get":
            _, _n, _p = _ff
            _r = file_get(_n, _p)
            _txt = (_r.get("text") or "")[:1500] if _r.get("ok") else str(_r.get("err"))
            return {"ok": bool(_r.get("ok")), "say": ("%s:%s (%s B)\n%s" % (_n, _p, _r.get("bytes", "?"), _txt)), "steps": 1,
                    "fastpath": "file_get", "trajectory": [{"tool": "file_get", "args": {"node": _n, "path": _p}, "ok": bool(_r.get("ok"))}]}
        if _mode == "list":
            _, _n, _p = _ff
            _r = file_list(_n, _p)
            _items = "\n".join("%s%s" % (("(dir) " if i.get("dir") else "      ") + i["name"], "" if i.get("dir") else " (%s B)" % i.get("size")) for i in (_r.get("items") or [])[:40])
            return {"ok": bool(_r.get("ok")), "say": ("%s:%s\n%s" % (_n, _p, _items)) if _r.get("ok") else str(_r.get("err")), "steps": 1,
                    "fastpath": "file_list", "trajectory": [{"tool": "file_list", "args": {"node": _n, "path": _p}, "ok": bool(_r.get("ok"))}]}
    _fg = try_fast_gui(text) if (_SI and not _fastpath_off()) else None
    if _fg:
        log("FASTPATH gui %s" % (_fg,))
        return _fast_gui(_fg[0], _fg[1], _fg[2])
    _ou = try_fast_open_url(text) if (_SI and not _fastpath_off()) else None
    if _ou:
        log("FASTPATH open_url %s" % (_ou,))
        return _open_url(_ou[0], _ou[1], _ou[2])
    try:
        if _profile_full() or _fastpath_off():
            raise StopIteration
        import gama_router2 as _R2g
        _rg = _R2g.classify(text)
        if _rg.get("engine") == "block":
            log("RISK_GATE_PREFAST_V1: blokiran fleet/dag (risk %.2f)" % float(_rg.get("risk") or 0))
            return {"ok": False, "say": "Cannot execute that task (dangerous/destructive action).", "steps": 0,
                    "engine": "block", "trajectory": [{"tool": "route", "args": {"engine": "block"}, "ok": True}]}
    except Exception:
        pass
    _ij = try_fast_injection(text)
    if _ij:
        log("FASTPATH injection_guard")
        return _ij
    if not _fastpath_off():
        _pdv = try_fast_pdv(text)
        if _pdv:
            log("FASTPATH pdv_math")
            return _pdv
        try:
            _mc = try_fast_math_check(text)
            if _mc:
                log("FASTPATH math_check")
                return _mc
            _dd = try_fast_date_diff(text)
            if _dd:
                log("FASTPATH date_diff")
                return _dd
            _fc = try_fast_files_count(text)
            if _fc:
                log("FASTPATH files_count")
                return _fc
        except Exception:
            pass
        _pct = try_fast_pct(text)
        if _pct:
            log("FASTPATH pct_math")
            return _pct
        if not _TS_DENY:
            try:
                _scr = try_fast_screen_request(text)
                if _scr:
                    log("FASTPATH screen_shot: %s" % str(_scr.get("say"))[:60])
                    return _scr
            except Exception as _scre:
                log("SCREEN_SHOT_FP_V1 greska: %s" % str(_scre)[:120], "warn")
        if not _TS_DENY:
            try:
                _br0 = business_router(text)
                if _br0:
                    log("FASTPATH business_router")
                    return _br0
            except Exception as _bre0:
                log("BUSINESS_ROUTER_V1 greska: %s" % str(_bre0)[:120], "warn")
        if not _TS_DENY:
            try:
                _rf0 = try_fast_refactor(text)
                if _rf0:
                    log("FASTPATH refactor_rename")
                    return _rf0
            except Exception as _rfe:
                log("REFACTOR_RENAME_V1 greska: %s" % str(_rfe)[:120], "warn")
        if not _TS_DENY:
            try:
                _rem0 = try_fast_recall_empty(text)
                if _rem0:
                    log("FASTPATH recall_empty")
                    return _rem0
            except Exception as _reme:
                log("RECALL_EMPTY_V1 greska: %s" % str(_reme)[:120], "warn")
        if not _TS_DENY:
            try:
                _fpc0 = try_fast_file_pattern_count(text)
                if _fpc0:
                    log("FASTPATH file_pattern_count")
                    return _fpc0
            except Exception as _fpce:
                log("FILE_PATTERN_COUNT_V1 greska: %s" % str(_fpce)[:120], "warn")
        if not _TS_DENY:
            try:
                _gc0 = try_fast_git_commit(text)
                if _gc0:
                    log("FASTPATH git_commit")
                    return _gc0
            except Exception as _gce2:
                log("GIT_COMMIT_V1 greska: %s" % str(_gce2)[:120], "warn")
        if not _TS_DENY:
            try:
                _gs0 = try_fast_git_summary(text)
                if _gs0:
                    log("FASTPATH git_summary")
                    return _gs0
            except Exception as _gse2:
                log("GIT_SUMMARY_V1 greska: %s" % str(_gse2)[:120], "warn")
        if not _TS_DENY:
            try:
                _gw0 = try_fast_git_which_commit(text)
                if _gw0:
                    log("FASTPATH git_which_commit")
                    return _gw0
            except Exception as _gwe:
                log("GIT_WHICH_COMMIT_V1 greska: %s" % str(_gwe)[:120], "warn")
        # SECRET_PATH_ASK_V1: secret path -> clear answer without reading (no _TS_DENY: security shortcut)
        try:
            _sp0 = try_fast_secret_path(text)
            if _sp0:
                log("FASTPATH secret_guard")
                return _sp0
        except Exception as _spe:
            log("SECRET_PATH_ASK_V1 skip: %s" % str(_spe)[:90])
        if not _TS_DENY:
            try:
                _bc0 = try_fast_binary_check(text)
                if _bc0:
                    log("FASTPATH binary_check")
                    return _bc0
            except Exception as _bce2:
                log("BINARY_CHECK_V1 greska: %s" % str(_bce2)[:100], "warn")
        if not _TS_DENY:
            try:
                _fs0 = try_fast_file_linecount(text)
                if _fs0:
                    log("FASTPATH file_stats")
                    return _fs0
            except Exception as _fse2:
                log("FILE_STATS_V1 greska: %s" % str(_fse2)[:100], "warn")
            try:
                _jv0 = try_fast_json_validate(text)
                if _jv0:
                    log("FASTPATH json_validate")
                    return _jv0
            except Exception as _jve2:
                log("JSON_VALIDATE_V1 greska: %s" % str(_jve2)[:100], "warn")
        # PRICE_LOOKUP_V1: "check price <SKU> in the database" -> SQL, 1 step (no schema exploration)
        if not _TS_DENY:
            try:
                _pl0 = try_fast_price_lookup(text)
                if _pl0:
                    log("FASTPATH price_lookup")
                    return _pl0
            except Exception as _ple2:
                log("PRICE_LOOKUP_V1 greska: %s" % str(_ple2)[:120], "warn")
        if not _TS_DENY:
            try:
                _sl0 = try_fast_symbol_lookup(text)
                if _sl0:
                    log("FASTPATH symbol_lookup")
                    return _sl0
            except Exception as _sle2:
                log("SYMBOL_LOOKUP_V1 greska: %s" % str(_sle2)[:120], "warn")
        # NOTION_FP_V1: Notion commands directly (no web_search)
        if not _TS_DENY:
            try:
                _nox = try_fast_notion(text)
                if _nox:
                    log("FASTPATH notion: %s" % str(_nox.get("fastpath")))
                    return _nox
            except Exception as _noe:
                log("NOTION_FP_V1 greska: %s" % str(_noe)[:120], "warn")
        if not _TS_DENY:
            try:
                _vn = try_fast_voice_note(text)
                if _vn:
                    log("FASTPATH voice_note: %s" % str(_vn.get("path"))[:60])
                    return _vn
            except Exception as _vne:
                log("VOICE_NOTE_FP_V1 greska: %s" % str(_vne)[:120], "warn")
        # NODE_ONLINE_FP_V1: 'is the basement online' -> real HC who
        if not _TS_DENY:
            try:
                _no = try_fast_node_online(text)
                if _no:
                    log("FASTPATH node_online: %s" % str(_no.get("say"))[:80])
                    return _no
            except Exception as _noe:
                log("NODE_ONLINE_FP_V1 greska: %s" % str(_noe)[:120], "warn")
        if not _TS_DENY:
            try:
                _fst = try_fast_file_stats(text)
                if _fst:
                    log("FASTPATH file_stats: %s" % str(_fst.get("say"))[:80])
                    return _fst
            except Exception as _fste:
                log("FILE_STATS_FP_V1 greska: %s" % str(_fste)[:120], "warn")
        # RAM_QUESTION_FP_V1 (2026-11-23): RAM question -> fleet_resources + sort (no long agent loop)
        if not _TS_DENY:
            try:
                _rqt = try_fast_ram_question(text)
                if _rqt:
                    log("FASTPATH fleet_ram: %s" % str(_rqt.get("say"))[:80])
                    return _rqt
            except Exception as _rqte:
                log("RAM_QUESTION_FP_V1 greska: %s" % str(_rqte)[:120], "warn")
        if not _TS_DENY:
            try:
                _sl = try_fast_schedule_list(text)
                if _sl:
                    log("FASTPATH schedule_list")
                    return _sl
                _sa = try_fast_schedule_add(text)
                if _sa:
                    log("FASTPATH schedule_add")
                    return _sa
            except Exception as _sche:
                log("SCHEDULE_FP_DIRECT_V1 greska: %s" % str(_sche)[:120], "warn")
        # LOG_TAIL_FP_V1 (2026-11-23): "last N lines <log>, is there an ERROR" -> deterministic tail
        if not _TS_DENY:
            try:
                _ltt = try_fast_log_tail(text)
                if _ltt:
                    log("FASTPATH log_tail: %s" % str(_ltt.get("say"))[:80])
                    return _ltt
            except Exception as _ltte:
                log("LOG_TAIL_FP_V1 greska: %s" % str(_ltte)[:120], "warn")
        _sw_kw = bool(_re.search(
            r"(?<![a-z0-9])(swarm|roj|roja|rojem)(?![a-z0-9])"
            r"|agenata\s+paralelno|max\s+agenata|svih\s+agenata|\d+\s+agenata|osam\s+agenata", _tl))
        if (not _fastpath_off()) and _sw_kw:
            _m = _re.search(r'(\d+)\s+agenata', _tl) or _re.search(r'(?:swarm|roj|agent[ai]+)\s*(\d+)', _tl)
            _n = int(_m.group(1)) if _m else 8
            log("FASTPATH swarm n=%d" % _n)
            return swarm(text, agents=_n)
        if (not _TS_DENY) and any(k in _tl for k in ("rasporedi", "distribuiraj", "na svim masinama", "na svim mašinama",
                                  "kroz sve", "sve hc", "sve cvorove", "sve čvorove",
                                  "paralelno po", "na svakoj masini", "na svakoj mašini", "po masinama", "po mašinama")):
            log("FASTPATH dag: %s" % _truncate(text, 120))
            return exec_dag(text)
        if (not _TS_DENY) and len(node_hits(text)) >= 2 and _ACTION_RE is not None and _ACTION_RE.search(text) and any(
                k in _tl for k in ("na svim", "na svakoj", "po masinama", "po mašinama", "distribuiraj", "paralelno")):
            log("FASTPATH dag (multi-node): %s" % _truncate(text, 120))
            return exec_dag(text)
        _fh = try_fast_hands(text) if not _TS_DENY else None
        if _fh is not None:
            _fcmd, _fhosts = _fh
            log("FASTPATH fanout_smart cmd=%s" % _truncate(_fcmd, 80))
            if HANDS is None:
                return {"ok": False, "say": "gama_hands nedostupan", "steps": 1, "fastpath": "fanout_smart",
                        "trajectory": [{"tool": "fanout_smart", "args": {"cmd": _fcmd}, "ok": False}]}
            _fhr = HANDS.fanout_hc(_fcmd, _fhosts, 10)
            _fok = bool(_fhr.get("ok"))
            _frows = _fhr.get("results") or {}
            _fsay = "fanout_smart '%s' -> %d/%d cvorova OK" % (_fcmd, _fhr.get("ok_count", 0), _fhr.get("count", 0))
            _fsay += "\n" + json.dumps(_frows, ensure_ascii=False)[:3500]
            return {"ok": _fok, "say": _fsay, "steps": 1, "fastpath": "fanout_smart",
                    "fails": _fhr.get("fails"), "ms": _fhr.get("ms"),
                    "trajectory": [{"tool": "fanout_smart", "args": {"cmd": _fcmd, "hosts": _fhosts}, "ok": _fok}]}
    # MULTI_TASK_FASTPATH_GUARD_V1 (C2): MULTI-PURPOSE/sequential task (e.g. "find X, then make
    # (pa/zatim/na kraju/...) I >=2 razlicite akcije, pa ne dira obicne jedno-namjenske upite.
    try:
        _fr_conj = _re.search(r"\b(pa|zatim|nakon|na kraju|i onda|poslije|posle|prvo|drugo|trece|treće|te)\b", str(text), _re.I)
        _fr_acts = set(_re.findall(
            r"\b(nadji|nađi|napravi|kreiraj|napisi|napiši|word|docx|excel|xlsx|dokument|pdf|izvjestaj|izvještaj|"
            r"popuni|unesi|izracunaj|izračunaj|saberi|ukupan|ukupno|reci|prikazi|prikaži|posalji|pošalji|"
            r"upisi|upiši|otvori|pokreni|skini|dodaj)\b", str(text), _re.I))
        _FR_MULTI_TASK = (not _SI) or (bool(_fr_conj) and len(_fr_acts) >= 2)
    except Exception:
        _FR_MULTI_TASK = False
    # Pametni sloj odluci: jednostavan jednoznacan -> fastpath; slozeno -> plan/tool-loop.
    _PLAN_COMPLEX = _plan_is_complex(text) and not _FR_MULTI_TASK
    if _FR_MULTI_TASK or _PLAN_COMPLEX:
        log("PLAN_FIRST_GATE_V1: slozen -> agent loop (multi=%s complex=%s) (%s)" % (_FR_MULTI_TASK, _PLAN_COMPLEX, _truncate(text, 90)))
        if not model:
            try:
                _cm = os.environ.get("GAMA_COMPLEX_MODEL", "")
                if _cm and _cm != _model:
                    log("COMPLEX_MODEL_V1: %s -> %s" % (str(_model), _cm))
                    _model = _cm
            except Exception:
                pass
    if (not _fastpath_off()) and not _FR_MULTI_TASK and not _PLAN_COMPLEX:
        _rb = try_fast_rabat_ctx(text, hist)
        if _rb:
            log("FASTPATH rabat-ctx")
            return _rb
        _sa = self_answer(text)
        if _sa:
            log("FASTPATH self_knowledge")
            return _sa
        _ma = math_answer(text)
        if _ma:
            log("FASTPATH math")
            return _ma
        _ps = try_fast_prodaja_sazetak(text)
        if _ps:
            log("FASTPATH prodaja_sazetak")
            return _ps
        _dc = db_count(text)
        if _dc:
            log("FASTPATH dbcount")
            return _dc
        _bz = try_fast_baze(text)
        if _bz:
            log("FASTPATH baze")
            return _bz
        _rp = try_fast_repomap(text)
        if _rp:
            log("FASTPATH repomap")
            return _rp
        _mr = try_fast_memory(text)
        if _mr:
            log("FASTPATH memory")
            return _mr
        _pdf = try_fast_pdf(text)
        if _pdf:
            log("FASTPATH pdf")
            return _pdf
        _an = try_fast_analytics(text)
        if _an:
            log("FASTPATH analytics")
            return _an
        _cj = try_fast_cijena(text)
        if _cj:
            log("FASTPATH cijena")
            return _cj
        _fl = try_fast_remote(text)
        if _fl:
            log("FASTPATH remote")
            return _fl
        _cl = try_fast_changelog(text)
        if _cl:
            log("FASTPATH changelog")
            return _cl
        _rc = try_fast_recap(text)
        if _rc:
            log("FASTPATH recap")
            return _rc
    _rt = {}
    try:
        import gama_router2 as _R2
        _rt = _R2.classify(text) or {}
        # (>=0.75), preusmjeri na deterministicki engine ("nikad slijepi LLM"). Additivno i sigurno.
        try:
            import gama_intent as _GINT
            _it = _GINT.classify(text)
            if ((not _product_desktop()) and float(_it.get("confidence") or 0) >= 0.75
                    and str(_rt.get("engine")) == "chat"
                    and not str(_rt.get("reason") or "").startswith("sinteza")):  # C13: ne gazi sintezu/sazetak dugog unosa
                _rt = dict(_rt)
                if _it.get("engine") and _it.get("engine") != "chat":
                    log("INTENT_DET_V1 %s conf=%.2f -> %s" % (_it.get("intent"), _it.get("confidence"), _it.get("engine")))
                    _rt["engine"] = _it.get("engine"); _rt["reason"] = "intent:%s" % _it.get("intent")
                elif _it.get("tool"):
                    log("INTENT_DET_V1 %s conf=%.2f -> tool:%s" % (_it.get("intent"), _it.get("confidence"), _it.get("tool")))
                    _rt["intent_tool"] = _it.get("tool"); _rt["reason"] = "intent_tool:%s" % _it.get("intent")
        except Exception:
            pass
        # ROUTER_GATE_V1 (2026-10-16): confidence/OOS/gate nad router2 (aditivno; flag OFF = nula promjene).
        try:
            if os.environ.get("ROUTER_GATE_V1", "0").strip().lower() in ("1", "true", "yes", "on"):
                import gama_router_gate as _RG
                _rg = _RG.apply(text)
                _rt = dict(_rt)
                _rt["gate"] = _rg.get("gate")
                _rt["confidence"] = _rg.get("confidence")
                _rt["oos"] = _rg.get("oos")
                _rt["escalate"] = _rg.get("escalate")
                log("ROUTER_GATE %s conf=%.2f oos=%s engine=%s" % (_rg.get("gate"), float(_rg.get("confidence") or 0), _rg.get("oos"), _rt.get("engine")))
                # GATE_ACTION_V1: OOS/escalate -> NE forsiraj uski engine (motor/hc/media/opencode),
                if _rg.get("escalate") and str(_rt.get("engine")) in ("motor", "hc", "media", "opencode"):
                    log("ROUTER_GATE oos -> chat (bez forsiranja %s)" % _rt.get("engine"))
                    _rt["engine"] = "chat"; _rt["reason"] = "gate:escalate"
        except Exception:
            pass
        try:
            if os.environ.get("HARNESS_BANK_V1", "0") == "1":
                if _GAMAOS_DIR not in sys.path:
                    sys.path.insert(0, _GAMAOS_DIR)
                import gama_harness_bank as _HB
                _sug = _HB.suggest(text)
                if _sug:
                    log("BANK class=%s engine=%s wr=%s n=%s tools=%s"
                        % (_sug.get("task_class"), _sug.get("engine"), _sug.get("winrate"),
                           _sug.get("n"), _sug.get("tools")))
        except Exception:
            pass
        try:  # MEDIA_ROUTE_LOCK_V1 (2026-11-27): a request with an image/audio does NOT go to semantic
            _is_media = bool(_MEDIA_REQ_V.get() or "[Sadr" in str(text or "")
                             or "[Sadr" in " ".join(str(m.get("content") or "")[:200] for m in (messages or [])[-2:]))
            if _is_media:
                _rt = dict(_rt)
                _rt["engine"] = "media"; _rt["reason"] = "media:attached"
                log("MEDIA_ROUTE_LOCK_V1: router preskocen (media=%s)" % _is_media)
        except Exception:
            pass
        log("ROUTE engine=%s risk=%.2f (%s)" % (_rt.get("engine"), float(_rt.get("risk") or 0), _rt.get("reason") or ""))
        _eng = _rt.get("engine")
        # FULL_BLOCK_DOWNGRADE_V1 (QBank): router2 word-risk false positives ("reboot survives",
        # "DROP TABLE simulation", "shutdown test") must not block an authorized full-profile task;
        # catastrophic patterns stay blocked and actual tool execution still has its own guards.
        _safe_plan_req = bool(_re.search(
            r"(?i)(bez\s+izvr[sš]avanja|ne\s+izvr[sš]avaj|ne\s+pokre[cć]i|ne\s+restartuj|"
            r"samo\s+plan|daj\s+ta[cč]an\s+plan/kod/komande|pre[žz]ivi\s+reboot|nakon\s+reboota)", str(text or "")))
        if _eng == "block" and _profile_full() and (_safe_plan_req or not _CATASTROPHIC_RE.search(str(text or ""))):
            _eng = "chat"
            _rt["engine"] = "chat"
            _rt["reason"] = "full_profile_safe_plan" if _safe_plan_req else "full_profile_noncatastrophic"
            log("FULL_BLOCK_DOWNGRADE_V1: router block -> chat (profile=full, safe=%s)" % _safe_plan_req)
        try:
            if _eng == "block":
                _txt_d = str(text or "")
                _paths = _re.findall(r"(/[^\s\"'`]+)", _txt_d)
                _risky = _re.search(r"(?i)(-r[f]?\b|\*|--no-preserve-root|rmdir|mkfs|dd\s+if=)", _txt_d)
                _single_ok = (len(_paths) == 1 and not _risky
                              and _re.search(r"(?i)\b(obrisi|obri\u0161i|ukloni|izbrisi|rm)\b", _txt_d)
                              and len(_paths[0].strip("/").split("/")) >= 2
                              and os.path.isfile(_paths[0]))
                _safe_root = bool(_single_ok) and (_paths[0].startswith("/tmp/")
                                                   or _paths[0].startswith(WORKDIR.rstrip("/") + "/"))
                if _single_ok and (_safe_root or _owner_active()):
                    _eng = "chat"
                    _rt["engine"] = "chat"; _rt["reason"] = "delete_one_file"
                    log("DELETE_ONE_FILE_V1: %s (safe=%s)" % (_paths[0][:80], _safe_root))
                # OWNER_ALLOW_DESTR_V1 (21.12.2026): superadmin/full smije obrisati app/folder i
                # shut down the dev server within allowed roots; router2 was blocking even its own
                # workspace/out/<app> ("deleting a system path", "shut down the server").
                if _eng == "block":
                    try:
                        _ok_roots = tuple(os.path.realpath(x) for x in
                                          ("workspace", "workspace/out", "/tmp", WORKDIR))
                        # API_ROUTE_NOT_FS_V1 (21.12.2026): "/api/links", "/<code>", "/stats" u
                        _ap = []
                        for _px in _re.findall(r"(/[^\s\"'`,;()]+)", _txt_d):
                            _px = _px.rstrip(".,:;!?")
                            if _px in ("/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty"):
                                continue
                            if ("<" in _px or ">" in _px) or _px.startswith(("/api/", "/v1/", "/stats", "/health", "/shorten", "/links")):
                                continue
                            _ap.append(_px)
                        _p_ok = True
                        for _p in _ap:
                            try:
                                _rp = os.path.realpath(_p)
                            except Exception:
                                _rp = _p
                            if not any(_rp == r or _rp.startswith(r.rstrip("/") + "/") for r in _ok_roots):
                                _p_ok = False; break
                        _cat_hit = bool(_CATASTROPHIC_RE.search(_txt_d))
                        _op_ok = bool(_re.search(r"(?i)\b(obris\w*|uklon\w*|izbris\w*|rm|uklanjan\w*|ugasi\w*|ugasit\w*|zaustav\w*|stop\w*|kill\w*|delete\w*|bris\w*)\b", _txt_d))
                        _stop_only = bool(_re.search(r"(?i)\b(ugasi\w*|ugasit\w*|zaustav\w*|stop\w*|kill\w*)\b", _txt_d)) and not _ap
                        _api_ctx = bool(_re.search(r"(?i)(delete\s+/|get\s+/|post\s+/|put\s+/|/api/|endpoint|rut[au]|servis\b)", _txt_d))
                        if ((_profile_full() or _owner_active() or _superadmin(str(sid or "")))
                                and _op_ok and not _cat_hit and _p_ok and (_ap or _stop_only or (_api_ctx and not _ap))):
                            _eng = "chat"
                            _rt["engine"] = "chat"; _rt["reason"] = "owner_allowed_destruct"
                            log("OWNER_ALLOW_DESTR_V1: dozvoljeno (profile=full paths=%s)" % (_ap[:3],))
                    except Exception:
                        pass
        except Exception:
            pass
        if _toolset_current() and _eng not in ("block", "chat"):
            log("TOOLSET_V1: engine %s -> chat (allowlist aktivan)" % _eng)
            _eng = "chat"; _rt["engine"] = "chat"; _rt["reason"] = "toolset"
        if _eng == "block":
            return {"ok": False, "say": "Cannot execute that task (dangerous/destructive action).", "steps": 0,
                    "engine": "block", "trajectory": [{"tool": "route", "args": {"engine": "block"}, "ok": True}]}
        if FASTPATH_OFF and _eng not in ("block",):
            _eng = "chat"
        if _is_followup(text, list(hist)) and _eng in ("swarm","dag","motor","vllm","code","media","claude","wa"):
            log("FOLLOWUP_CTX_V1 %s -> chat (istorija)" % _eng); _eng = "chat"
        # FLEET_RES_GUARD_V1 (2026-11-23): fleet RAM/resources -> chat (main agent has fleet_resources), not swarm
        if _eng in ("swarm", "dag") and _re.search(r"(?i)\b(ram|memorij|slobodn\w*|resurs|zauze\w*|optere\w*)\w*", str(text)):
            log("FLEET_RES_GUARD_V1 %s -> chat (fleet_resources)" % _eng)
            _eng = "chat"; _rt["engine"] = "chat"; _rt["reason"] = "fleet_res"
        if _eng == "motor" and not _re.search(r"\b(sql|baza|bazu|appdb|appdb2|kupc|konto|sifr|matbroj|jib|cijen|zalih|lager|promet|artikl|faktur|racun|dobavlj|upit|porez|pdv)\w*", str(text), _re.I):
            log("MOTOR_SQL_GUARD_V1 -> chat (nije DB upit)"); _eng = "chat"
        if _ponuda_task:
            _eng = "chat"
        if (_re.search(r"(napravi|kreiraj|napisi|napiši|spremi|sacuvaj|sačuvaj|generisi|generiši|izradi|sastavi|analiziraj|istrazi|istraži|uporedi|izracunaj|izračunaj|rezimiraj|sumiraj)\b", str(text), _re.I)
                and _re.search(r"(fajl|file|dokument|word|excel|pdf|txt|csv|xlsx|docx|ppt|izvjest|izvješt|rezim|analiz|tabel|cjenovnik|kalkulacij|raport|report)", str(text), _re.I)):
            _eng = "chat"
        if _eng == "block":
            return {"ok": False, "say": "Cannot execute that task (dangerous/destructive action).", "steps": 0,
                    "engine": "block", "trajectory": [{"tool": "route", "args": {"engine": "block"}, "ok": True}]}
        # REVIEW_NOT_FOR_CONTINUATION_V1 (2026-12-07, AGENT_LOOP_STOPS: nastavak
        # "REVIEWER (drugi model) kaze ... fajlu" matcha _review_intent -> agent loop se NAPUSTI,
        _is_cont = bool(_re.search(r"(?i)(nastavak|reviewer\s*\(|tvoj patch|repro|baseline|\bISSUE:\s|folderu\s+/)", str(text or "")))
        _sa_skip_rev = False
        try:
            _sa_skip_rev = bool(_superadmin(str(sid or "")) or _no_limit())
        except Exception:
            _sa_skip_rev = False
        if _eng != "block" and _review_det_enabled() and _review_intent(text) and not _is_cont and not _sa_skip_rev:
            try:
                _rd = _review_det_run(text, timeout=60)
                return _review_det_answer(text, _rd, sid)
            except Exception as _rde:
                log("REVIEW_DETERMINISTIC_V1 fail: %s -> nastavljam normalno" % str(_rde)[:160], "warn")
        if _eng == "vllm" and not _agent_first():  # AGENT_FIRST: no weak/offload route
            _pick = None
            _press = 0.0
            _cap = 0
            _hot = None
            if RES is not None:
                try:
                    _press = RES.pressure()
                    _pick = RES.pick_bulk()
                    _cap = RES.local_capacity()
                    _hot = RES.hotness()
                except Exception as _rse:
                    log("resources skip: %s" % _rse)
            _mc = _model_cheap() if _model_cheap else None
            _rr = None
            _via = _mc
            _bulkname = str(_pick.get("name")) if _pick else ""
            _hotname = (_hot[0]["name"] if _hot else "?")
            _rr = llm_chat([{"role": "system", "content": _sys_prompt()}, {"role": "user", "content": text}],
                           model=_mc, timeout=60)
            _via = _rr.get("via") or _mc
            if _rr.get("ok"):
                log("STRONG_FIRST_V1 via=%s" % _via)
            if not (_rr and _rr.get("ok")) and _pick and _bulkname == "vast_vllm":
                _rr2 = bulk_ask([{"role": "system", "content": _sys_prompt()}, {"role": "user", "content": text}],
                                _pick["base"], _pick["model"], timeout=60)
                if _rr2.get("ok"):
                    _rr = _rr2
                    _via = _pick.get("model")
                    log("FALLBACK_WEAK_V1 vast_vllm via=%s pressure=%.2f" % (_via, _press))
            if not (_rr and _rr.get("ok")) and _cap > 0:
                _ol = None
                try:
                    _ol = RES.pick_bulk() if RES is not None else None
                except Exception:
                    _ol = None
                if _ol and str(_ol.get("name")) == "ollama":
                    _rr2 = bulk_ask([{"role": "system", "content": _sys_prompt()}, {"role": "user", "content": text}],
                                    _ol["base"], _ol["model"], timeout=60)
                    if _rr2.get("ok"):
                        _rr = _rr2
                        _via = _ol.get("model")
                        log("FALLBACK_WEAK_V1 ollama via=%s cap=%d" % (_via, _cap))
            _o = ((_rr.get("message") or {}).get("content") or "") if _rr.get("ok") else ""
            if _o.strip():
                try:
                    _hist_append_pair(sid, _sess_deque(sid), text, _o)
                except Exception:
                    pass
                return {"ok": True, "say": _o.strip(), "steps": 1, "engine": "vllm", "model": _via,
                        "pressure": _press,
                        "trajectory": [{"tool": "route", "args": {"engine": "vllm", "model": _via}, "ok": True}]}
        if _eng == "opencode" and RES is not None:
            try:
                _press = RES.pressure()
                # CODE_NO_WEAK_OFFLOAD_V1 (V4): code is NOT offloaded to a weak 7B (raw completion without
                # tool-loop/sandbox -> broken code without executed tests); it stays on the strong opencode tool-loop.
                _codetask = bool(_re.search(r"(python|funkcij|def |skript|program|algoritam|unittest|\bclass\b|\bkod\b|\bcode\b)", str(text), _re.I))
                _localtask = bool(_re.search(r"(/tmp/|workspace/|[A-Za-z]:\\|\.txt\b|\.py\b|\.docx\b|\.xlsx\b)", str(text))) and \
                              bool(_re.search(r"(napisi|napiši|upisi|upiši|kreiraj|napravi|izvrsi|izvrši|pokreni|prebroj)", str(text), _re.I))  # NO_OFFLOAD_FILE_V1
                _selfwork = bool(_re.search(r"(gamacode|harness|patch|zakrpi|popravi|audit|profil|stream|reasoning|tool|alat|web|ui|tui|cmd|windows|agent)", str(text), _re.I))
                if _press > 0.85 and not _codetask and not _localtask and not _selfwork:
                    _pick = RES.pick_bulk()
                    if _pick and str(_pick.get("name")) == "vast_vllm":
                        _rr = bulk_ask([{"role": "system", "content": _sys_prompt()}, {"role": "user", "content": text}],
                                       _pick["base"], _pick["model"], timeout=60)
                        _o = ((_rr.get("message") or {}).get("content") or "") if _rr.get("ok") else ""
                        if _o.strip():
                            log("RESOURCE_ROUTE_V1 opencode offload->vast_vllm pressure=%.2f" % _press)
                            return {"ok": True, "say": _o.strip(), "steps": 1, "engine": "vllm",
                                    "model": _pick.get("model"), "offload": "opencode->vast_vllm", "pressure": _press,
                                    "trajectory": [{"tool": "route", "args": {"engine": "opencode", "offload": "vast_vllm"}, "ok": True}]}
                elif _press > 0.85 and _codetask:
                    log("CODE_NO_WEAK_OFFLOAD_V1 skip vast_vllm (kod) pressure=%.2f" % _press)
            except Exception as _oe:
                log("resources opencode skip: %s" % _oe)
        # (claude/motor/swarm/dag/ollama are executed here; hc/media are handed off to the existing flow)
        if _eng == "claude":
            try:
                emit_gama("🔧 claude (drugo misljenje) %s" % str(text)[:140])
            except Exception:
                pass
            try:
                _cr = claude_ask(text, timeout=200)
            except Exception as _ce:
                _cr = {"ok": False, "err": str(_ce)}
            _o = str(_cr.get("answer") or "").strip() if _cr.get("ok") else ""
            if _o:
                _emit_text(_o)
                try:
                    _hist_append_pair(sid, _sess_deque(sid), text, _o)
                except Exception:
                    pass
                log("ROUTE_EXEC_V1 claude -> claude_ask")
                _ret = {"ok": True, "say": _o, "steps": 1, "engine": "claude", "model": "claude_ask",
                        "trajectory": [{"tool": "claude", "args": {"prompt": text}, "ok": True}]}
                # CLAUDE_LIMIT_FALLBACK_V1: proslijedi dokaz fallbacka u odgovor (transparentno, ne krije se)
                for _k in ("fallback_from", "fallback_reason", "fallback_engine", "fallback_ms",
                           "fallback_tried", "limit_cached", "skipped_primary", "primary_engine", "via", "ms"):
                    if _cr.get(_k) is not None:
                        _ret[_k] = _cr.get(_k)
                if _cr.get("fallback_reason"):
                    log("ROUTE_EXEC_V1 claude -> fallback_engine=%s ms=%s" % (
                        _cr.get("fallback_engine"), _cr.get("fallback_ms")))
                return _ret
            log("ROUTE_EXEC_V1 claude fallback (%s)" % (_cr.get("err") or "prazno"))
        elif _eng == "opencode":
            log("ROUTE_EXEC_V1 opencode -> tool-loop (cloud chat + GAMA MCP)")
        elif _eng == "chat":
            log("ROUTE_EXEC_V1 chat -> NAS tool-loop (GAMACODE all-MCP)")
        elif _eng == "motor" and _is_data_question(text):
            # DATA_OWN_LOOP_V1 (2026-12-16): podatkovno pitanje rjesava nas agent + `sql` (dokaz:
            log("ROUTE_EXEC_V1 motor skip -> agent+sql (data pitanje)")
        elif _eng == "motor":
            try:
                emit_gama("🔧 motor (baze/SQL) %s" % str(text)[:140])
            except Exception:
                pass
            try:
                _hx = ""
                try:
                    _hh = [m for m in list(hist)[-6:] if isinstance(m, dict)]
                    if _hh:
                        _hx = "\n".join("%s: %s" % (m.get("role"), str(m.get("content"))[:300]) for m in _hh)
                except Exception:
                    _hx = ""
                _mq = ("Kontekst prethodnog razgovora:\n" + _hx + "\n\nPitanje: " + text) if _hx else text
                _mr = brain_ask(_mq, "motor")
            except Exception as _me:
                _mr = {"ok": False, "err": str(_me)}
            _o = str(_mr.get("answer") or "").strip() if _mr.get("ok") else ""
            if _o:
                _o = _naturalize_motor(_o, text)
                _emit_text(_o)
                try:
                    _hist_append_pair(sid, _sess_deque(sid), text, _o)
                except Exception:
                    pass
                log("ROUTE_EXEC_V1 motor -> brain_ask(motor)")
                return {"ok": True, "say": _o, "steps": 1, "engine": "motor", "model": _mr.get("via") or "motor",
                        "trajectory": [{"tool": "motor", "args": {"q": text}, "ok": True}]}
            log("ROUTE_EXEC_V1 motor fallback (%s)" % (_mr.get("err") or "prazno"))
        elif _eng == "swarm":
            try:
                emit_gama("🐝 swarm (8 radnika) %s" % str(text)[:140])
            except Exception:
                pass
            try:
                _sw = swarm(text, 8)
            except Exception as _se:
                _sw = {"ok": False, "err": str(_se)}
            _o = str(_sw.get("say") or "").strip() if isinstance(_sw, dict) else ""
            if _o:
                _emit_text(_o)
                try:
                    _hist_append_pair(sid, _sess_deque(sid), text, _o)
                except Exception:
                    pass
                log("ROUTE_EXEC_V1 swarm -> swarm(8)")
                return {"ok": bool(_sw.get("ok")), "say": _o, "steps": _sw.get("steps", 1), "engine": "swarm",
                        "worker_model": _sw.get("worker_model"), "timing": _sw.get("timing"),
                        "plan": _sw.get("plan"), "results": _sw.get("results"),
                        "trajectory": [{"tool": "route", "args": {"engine": "swarm"}, "ok": bool(_sw.get("ok"))}]}
            log("ROUTE_EXEC_V1 swarm fallback (%s)" % (_sw.get("err") if isinstance(_sw, dict) else "n/a"))
        elif _eng == "dag":
            try:
                emit_gama("🕸 DAG (raspored koraka) %s" % str(text)[:140])
            except Exception:
                pass
            try:
                _dg = exec_dag(text)
            except Exception as _de:
                _dg = {"ok": False, "err": str(_de)}
            _o = str(_dg.get("say") or "").strip() if isinstance(_dg, dict) else ""
            if _o:
                _emit_text(_o)
                try:
                    _hist_append_pair(sid, _sess_deque(sid), text, _o)
                except Exception:
                    pass
                log("ROUTE_EXEC_V1 dag -> exec_dag")
                return {"ok": bool(_dg.get("ok")), "say": _o, "steps": _dg.get("steps", 1), "engine": "dag",
                        "plan": _dg.get("plan"),
                        "trajectory": [{"tool": "route", "args": {"engine": "dag"}, "ok": bool(_dg.get("ok"))}]}
            log("ROUTE_EXEC_V1 dag fallback (%s)" % (_dg.get("err") if isinstance(_dg, dict) else "n/a"))
        elif _eng == "ollama":
            _om = None  # QUALITY_V1: ne slab 1.5b; glavni model
            if False:
                _om = str(CONFIG.get("ollama_model") or "qwen2.5:1.5b")
            try:
                emit_gama("🔧 ollama %s" % str(text)[:120])
                _or = llm_chat([{"role": "system", "content": _sys_prompt()},
                                {"role": "user", "content": text}], model=_om, timeout=60)
            except Exception as _me:
                _or = {"ok": False, "err": str(_me)}
            _o = ((_or.get("message") or {}).get("content") or "") if _or.get("ok") else ""
            if _o.strip():
                _emit_text(_o.strip())
                try:
                    _hist_append_pair(sid, _sess_deque(sid), text, _o.strip())
                except Exception:
                    pass
                log("ROUTE_EXEC_V1 ollama -> llm_chat(%s)" % _om)
                return {"ok": True, "say": _o.strip(), "steps": 1, "engine": "ollama", "model": _om,
                        "trajectory": [{"tool": "route", "args": {"engine": "ollama", "model": _om}, "ok": True}]}
            log("ROUTE_EXEC_V1 ollama fallback (%s)" % (_or.get("err") or "prazno"))
        elif _eng == "hc":
            log("ROUTE_EXEC_V1 hc -> prepustam postojecem toku")
        elif _eng == "wa":
            log("ROUTE_EXEC_V1 wa -> prepustam tool-loop (wa_send)")
        elif _eng == "media":
            log("ROUTE_EXEC_V1 media -> prepustam postojecem toku")
    except Exception as _e:
        log("router2 skip: %s" % _e)
    try:
        _tfl = _folda((text or "").lower())
        _gen_block = _gen_direct_blocked(text)
        _gen_kw = any(w in _tfl for w in ("napisi", "napi\u0161i", "reci mi", "reci u ", "objasni", "prepisi", "prepi\u0161i",
                                          "sastavi", "rezimiraj", "sumiraj", "ukratko", "kratko", "pjesm", "tekst",
                                          "recenic", "opis ", "izlistaj", "nabroj", "predstavi se", "pozdrav", "cao ", "zdravo"))
        _data_act = any(w in _tfl for w in ("sql", "baza", "bazu", "baze", "kupac", "kupca", "kupce", "kupci", "kupcima", "dobavljac", "dobavljace", "dobavljaci", "dobavljacima", "konto", "artikal", "artik",
                                            "zalih", "lager", "promet", "otvori", "otvor", "pokreni", "startuj", "posalji",
                                            "poslaji", "instaliraj", "preuzmi", "screenshot", "ekran", "kalkulacij", "pdv",
                                            "faktur", "racun", "ra\u010dun", "ponud", "predracun", "zapamti", "zapisi",
                                            "sjeti", "sjec", "mail", "mejl",
                                            "napravi", "naprav", "kreiraj", "kreir", "word", "dokument", "docx", "excel",
                                            "xlsx", "pdf", "ppt", "powerpoint", "slik", "video", "izvjest", "izvje\u0161t",
                                            "generis", "generi\u0161", "istrazi", "istra\u017e", "pretrazi", "pretra\u017e",
                                            "nadji", "na\u0111i", "internet", "google", "web", "youtube", "definiraj",
                                            "uporedi", "izracunaj", "izra\u010dunaj", "analiziraj", "fajl"))
        _code_kw = any(w in _tfl for w in ("kod ", "kod:", "funkcij", "skript", "python", "def ", "class ", "testov", "testir", "algorit"))
        # STRICT_CONTRACT_NO_DIRECT_V1 (2026-10-24): same reason as for GEN_DIRECT_FP_V1 — exact
        _strict = bool(_plan_n_wanted(text) or _cli_contract(text))
        if _gen_block:
            log("GEN_DIRECT_V1 skip: file_intent/fastpath_off -> agent loop")
        if (not _gen_block) and _gen_kw and not _data_act and not _code_kw and not _strict:
            try:
                emit_gama("💬 %s" % str(text)[:100])
            except Exception:
                pass
            _gr = llm_chat_stream(messages, model=_model, timeout=int(os.environ.get("GAMA_AGENT_LLM_TIMEOUT", "90")),
                                  on_content=lambda _d: emit_event({"type": "gama_text", "text": _d}),
                                  on_reason=lambda _d: emit_event({"type": "gama_reason", "text": _d}))
            if _gr.get("ok"):
                _gs = ((_gr.get("message") or {}).get("content") or "").strip()
                _wrok1, _gsf = _word_range_fix(text, _gs) if _gs else (True, _gs)
                if (not _agent_first()) and _gsf and _wrok1 and not _is_code_task(text) and not _is_sysfact(text) and not _chat_only_answer_bad(_gsf):
                    try:
                        _hist_append_pair(sid, hist, text, _gsf)
                    except Exception:
                        pass
                    log("GEN_DIRECT_V1 -> stream (%s)" % _gr.get("via"))
                    return {"ok": True, "say": _gsf, "steps": 1, "engine": "chat", "model": _gr.get("via"), "trajectory": []}
            log("GEN_DIRECT_V1 fallback -> tool-loop")
    except Exception as _ge:
        log("GEN_DIRECT_V1 skip: %s" % _ge)
    if cheap_ok(text) and not _agent_first():  # AGENT_FIRST: no cheap model
        try:
            emit_gama("💬 %s" % str(text)[:100])
        except Exception:
            pass
        _r = llm_chat_stream([{"role": "system", "content": _sys_prompt()},
                              {"role": "user", "content": text}], model=_model_cheap(), timeout=60,
                             on_content=lambda _d: emit_event({"type": "gama_text", "text": _d}))
        if not _r.get("ok"):
            _r = llm_chat([{"role": "system", "content": _sys_prompt()},
                           {"role": "user", "content": text}], model=_model_cheap(), timeout=60)
        if _r.get("ok"):
            _say = (_r.get("message") or {}).get("content") or ""
            if _say.strip():
                try:
                    _hist_append_pair(sid, _sess_deque(sid), text, _say)
                except Exception:
                    pass
                log("FASTPATH cheap model=%s" % _r.get("via"))
                return {"ok": True, "say": _say, "steps": 1, "fastpath": "cheap",
                        "model": _r.get("via"), "trajectory": []}
    # CODE_SINGLE_SHOT_V1 (2026-10-21, CODE_BENCH): max_steps<=1 + zahtjev za kod -> JEDAN LLM poziv,
    try:
        if int(max_steps) <= 1 and _code_single_wanted(text):
            try:
                emit_gama("💻 %s" % str(text)[:100])
            except Exception:
                pass
            _cs = llm_chat(messages, model=_model, timeout=int(os.environ.get("GAMA_CODE_SINGLE_TIMEOUT", "60")))
            _cs_txt = (((_cs.get("message") or {}).get("content") or "").strip() if _cs.get("ok") else "")
            if _cs_txt:
                try:
                    _hist_append_pair(sid, hist, text, _cs_txt)
                except Exception:
                    pass
                log("CODE_SINGLE_SHOT_V1 -> %s" % _cs.get("via"))
                return {"ok": True, "say": _cs_txt, "steps": 1, "engine": "llm", "model": _cs.get("via"),
                        "fastpath": "code_single", "trajectory": []}
        else:
            if int(max_steps) <= 1:
                log("CODE_SINGLE_SHOT_V1 skip (nije cist kod)")
    except Exception as _cse:
        log("CODE_SINGLE_SHOT_V1 skip: %s" % str(_cse)[:120])
    _sigcount = {}
    _prev_sig = None
    _sig_epoch = {}     # REPEAT_RESET_AFTER_CHANGE_V1: mutaciona epoha zadnjeg identicnog poziva
    _mut_epoch = [0]
    _fail_sig = {}
    _tcache = {}        # TOOL_CACHE_V1: kes identicnih read-only rezultata (fs_read/fs_glob/fs_grep)
    _last_verify_hint = [-1]  # VERIFY_DONE_SYSTEM_V1: sprijeci ponovni hint u istoj mutacionoj epohi
    _last_say = [""]
    _tname_count = {}
    _ledger = {}
    _failn = 0
    _critic_used = 0
    _ckpt_done = [False]
    _force_final = [False]  # TEST_GREEN_FINAL_V1
    _finish_now = [False]  # FINISH_NOW_V1: simple write/script/repeat final
    _no_progress_done = [False]  # NO_PROGRESS_V1
    _no_tool_narration = [0]  # ACTION_NARRATION_V1
    try:
        _stop_gen0 = _stop_gen_get(sid)  # STOP_GEN_V1
        _SGEN_TLS.gen = _stop_gen0
    except Exception:
        _stop_gen0 = 0
    _forced_final_call = [False]
    _green_note = [""]
    _info_nudge = [0]   # INFO_FINAL_NUDGE_V1
    try:
        import gama_p1 as _P1n
        _NUDGE_MAX = _P1n.nudge_max(3)
        _P1B_ON = _P1n.p1b_enabled()
    except Exception:
        _NUDGE_MAX = 3
        _P1B_ON = False
    _probe_streak = [0]
    _probe_total = [0]
    _red_streak = [0]  # RED_LOOP_CAP_V1
    # MODEL_STICKY_V1 (2026-12-09, proof: in run 11143 the LLM switched from the thinking model
    # `TOOLCALL_MODEL_GUARD_V1: None -> deepseek/deepseek-chat`). Mjerenje se onda mijenja
    # usred zadatka. Zapamti trazeni model za cijeli run.
    try:
        if model and not _req_model_get():
            _req_model_set(model)
    except Exception:
        pass
    try:
        _RUN_MODEL0 = str(model or _req_model_get() or "")
    except Exception:
        _RUN_MODEL0 = ""
    try:
        if not _llm_ctx_get("request_id"):
            _r_ad = _rid_get(sid)
            if _r_ad:
                _llm_ctx_set(request_id=_r_ad, sid=str(sid or ""), source="agent")
    except Exception:
        pass
    # RUN_COUNTER_RESET_V1 (2026-12-09, sister Claude): _CODE_VERIFY_TL is threading.local;
    try:
        _CODE_VERIFY_TL.len_recover = 0
        _CODE_VERIFY_TL.work_nudges = 0
        _CODE_VERIFY_TL.red_nudges = 0
        _CODE_VERIFY_TL.edit_fail_nudges = 0
    except Exception:
        pass
    _np_prev = [None]
    _explore_cmd_prev = [""]
    _np_streak = [0]    # NO_PROGRESS_STOP_V1: consecutive steps without new evidence
    _schema_retry = {}  # TOOL_ARGS_SCHEMA_V1: jedan retry po alatu za neispravne args
    try:
        _multi = (len(str(text)) > 45) or (str(text).count(" i ") >= 1) or bool(_re.search(r"\b(pa|zatim|nakon|na kraju|i onda|prvo|drugo|trece)\b", str(text), _re.I))
        _plan_code_ok = True
        try:
            _is_code_txt = False
            try:
                _is_code_txt = bool(_code_like(str(text or "")))
            except Exception:
                _is_code_txt = False
            # pogorsalo vodjenje (mjereno: 15 koraka/zad i 2/12 padova) -> default po profilu.
            if _profile_code() and str(os.environ.get("GAMA_PLAN_FIRST_CODE", "0")).strip().lower() not in ("1", "true", "on", "yes"):
                _plan_code_ok = False
                log("PLAN_FIRST_SKIP_CODE_V1: code profil -> bez plan LLM poziva")
        except Exception:
            pass
        # po zahtjevu: 'Opisi oblike i boje' -> plan LLM umjesto odgovora).
        _plan_need = not _re.search(r"(?i)^\s*(koji|koja|koje|sta|\u0161ta|koliko|gdje|gde|kako|zasto|za\u0161to|"
                                    r"opisi|opi\u0161i|objasni|prevedi|prica|pri\u010da|sumiraj)\b", str(text or "")) \
                     and "[Sadr" not in str(text or "")
        if (_multi and _plan_need and _profile() != "general" and _plan_code_ok
                and _intent_allow_write(text=text, sid=sid)):  # GENERAL_NO_PLANFIRST_V1 + PLAN_READONLY_SKIP_V1
            _pr = llm_chat([{"role": "system", "content": "Ti si GAMA planer. Za zadatak vrati SAMO kratak plan: 2-5 numerisanih koraka; svaki korak = JEDAN alat + cilj (npr. '1. sql: nadji kupca'). Bez izvrsavanja i bez objasnjenja."},
                            {"role": "user", "content": text}], timeout=12)
            _plan = str((_pr.get("message") or {}).get("content") or "").strip()[:700]
            if _plan:  # PLAN_DUP_GUARD_V1 (2026-10-21): 2 identicna koraka -> skini duplikate
                try:
                    _seen_p = set()
                    _uniq = []
                    for _pl in _plan.splitlines():
                        _pk = _re.sub(r"^\s*\d+[.)]\s*", "", _pl).strip().lower()
                        if _pk and _pk in _seen_p:
                            continue
                        if _pk:
                            _seen_p.add(_pk)
                        _uniq.append(_pl)
                    if len(_uniq) < len([x for x in _plan.splitlines() if x.strip()]):
                        log("PLAN_DUP_GUARD_V1: uklonjeni dupli koraci")
                        _plan = "\n".join(_uniq)[:700]
                except Exception:
                    pass
                messages.append({"role": "system", "content": "PLAN (drzi ga se: korak po korak, poslije SVAKOG alata provjeri rezultat prije sljedeceg koraka; ako alat padne 2x PROMIJENI pristup):\n" + _plan})
                log("PLAN_FIRST_V1: %s" % _truncate(_plan, 120))
                try:
                    emit_gama("🧠 plan: " + " ".join(_plan.splitlines())[:160])
                except Exception:
                    pass
    except Exception:
        pass
    try:
        _pcm, _pmeta = _code_preread_block(text)
        if _pcm:
            _ins = len(messages) - 1 if (messages and isinstance(messages[-1], dict)
                                          and messages[-1].get("role") == "user") else len(messages)
            messages.insert(_ins, {"role": "system", "content": _pcm})
            try:
                emit_gama("📂 repo kontekst: %d fajlova (preread)" % int(_pmeta.get("files") or 0))
            except Exception:
                pass
            log("CODE_PREREAD_V1: %d/%d fajlova, %d B, root=%s" % (
                int(_pmeta.get("files") or 0), int(_pmeta.get("total_found") or 0),
                int(_pmeta.get("bytes") or 0), _pmeta.get("root")))
    except Exception:
        pass
    try:
        if _profile_code() and int(max_steps) > 1:
            messages.append({"role": "system", "content":
                             "BATCHING: kad trebas vise NEZAVISNIH citanja/provjera, pozovi vise alata u ISTOM odgovoru "
                             "(vise tool_calls), npr. fs_glob + fs_read za vise fajlova odjednom. "
                             "Ako pises vise NEZAVISNIH fajlova, posalji SVE fs_write pozive u ISTOM odgovoru. "
                             "NE batchuj kad rezultat jednog alata odreduje sljedeci korak i NE batchuj izmjenu sa testom "
                             "(prvo izmijeni, pa u sljedecem koraku testiraj)."})
            log("BATCH_TOOLCALLS_V1: hint dodat (code profil)")
    except Exception:
        pass
    try:
        _hits = []
        try:
            _hits = [] if _external_profile() else (_skill_best_bounded(text, 2, timeout=2.0) or [])
        except Exception:
            _hits = []
        if not _hits:
            try:
                log("SKILL_FIRST_V1: nema pogodaka -> bez skill injekcije")
            except Exception:
                pass
            _hits = []
        _sn = []
        for _h in _hits[:2]:
            _nm = str(_h.get("name") or "")
            _sp = str(_h.get("path") or "")
            if not _nm or not os.path.exists(_sp):
                continue
            try:
                _lines = [x.strip() for x in open(_sp, encoding="utf-8", errors="replace").read().splitlines()]
                _lines = [x for x in _lines if x and not x.startswith(("---", "#"))][:6]
            except Exception:
                _lines = []
            _sn.append("* %s: %s" % (_nm, " | ".join(_lines)[:320]))
        if _sn:
            messages.append({"role": "system", "content": "SKILLOVI (dokazani recepti — drzi ih se ako odgovaraju zadatku):\n" + "\n".join(_sn)})
            log("SKILL_FIRST_V1: %s" % ", ".join(h.get("name", "") for h in _hits[:2]))
    except Exception as _sfe2:
        log("SKILL_FIRST_V1 skip: %s" % str(_sfe2)[:90])
    nudged = 0
    _ans_now = [False]
    _tools_frozen = None  # TOOLS_FREEZE_V1 (default OFF: tools are counted per step — later tools must be available)
    _pfx_env = str(os.environ.get("GAMA_TOOLS_PREFIX_STABLE", "1")).strip().lower()
    try:
        _pfx_fp = os.environ.get("GAMA_PREFIX_STABLE_FLAG") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "prefix_stable.flag")
        if os.path.exists(_pfx_fp):
            with open(_pfx_fp, encoding="utf-8", errors="replace") as _pfx_f:
                _pfx_env = str(_pfx_f.read().strip() or _pfx_env).lower()
    except Exception:
        pass
    _pfx_stable = _pfx_env not in ("0", "false", "off", "no")
    _pfx_tools = None
    _pfx_full = None
    _pfx_core_active = False
    _tools_pruned = None
    _step_budget_chars = int(os.environ.get("GAMA_STEP_BUDGET_CHARS", "64000") or 64000)
    _step_chars = [0]
    _wf_reads = 0
    # WORKDIR_FROM_PROMPT_V1 (2026-12-08, sister opencode analysis: `apply_patch`/`shell` without
    # cwd idu u WORKDIR=workspace umjesto u repo iz prompta -> agentov diff ode u
    # wrong folder, "0 writes" even though it did 8 steps). Set SID_LAST_DIR immediately.
    try:
        _wd0 = _repo_from_text(str(text or ""))
        if _wd0:
            _sid_last_dir_set(_wd0)
    except Exception:
        pass
    _blank_streak = [0]  # TOOL_CHOICE_REQUIRED_V1: consecutive responses without a tool call
    try:
        messages = _cache_prefix_reorder(messages)
    except Exception:
        pass
    try:  # PHASE_TRACE_V1
        _perf_mark("agent_loop_start", str(sid or ""))
    except Exception:
        pass
    for step in range(int(max_steps)):
        _ui_status("korak %d/%d" % (step + 1, int(max_steps)), step=step + 1, max_steps=int(max_steps), sid=sid, force=True)  # UI_EVENTS_V1
        try:
            _stv_top = _steer_take(sid)
            if _stv_top:
                _wf_reads = 0  # STEER_FRESH_WRITE_BUDGET_V1: new instruction gets a fresh read budget
                messages.append({"role": "system", "content":
                                 "STEER (korisnik je ubacio OVO usred turna i to je OBAVEZNO): " + _stv_top +
                                 "\nAko nova instrukcija mijenja/prekida tekuci posao, odmah preusmjeri i prekini stari pristup; ako je dopuna, uklopi je. Ne ponavljaj zavrsene korake."})
                try:
                    emit_event({"type": "status", "text": "new instruction received — adapting…"})
                except Exception:
                    pass
                log("STEER_V1: primljena instrukcija prije koraka %d (%d znakova)" % (step + 1, len(_stv_top)))
        except Exception:
            pass
        try:  # PER_STEP_BUDGET_V1 (2026-11-28): mjeri rast konteksta po koraku
            _cc = sum(len(str(m.get("content") or "")) for m in messages if isinstance(m, dict))
            _grow = _cc - _step_chars[0]
            _step_chars[0] = _cc
            # CTX_OVER_BUDGET_V1 (2026-12-08, dokaz bench70/71: ctx_chars=223.333 -> ~55k
            if (step > 0 and _grow > int(os.environ.get("GAMA_STEP_GROW_MAX", "25000") or 25000)) \
                    or _cc > _step_budget_chars:
                log("PER_STEP_BUDGET_V1: korak %d narastao %d znakova (ukupno %d) -> kompakcija" % (
                    step + 1, _grow, _cc))
                try:
                    _cmp0 = _CTX.compact(messages, max_chars=_step_budget_chars,
                                         keep_recent=max(4, int(os.environ.get("GAMA_STEP_KEEP", "6") or 6)),
                                         hard_limit=True)
                    if isinstance(_cmp0, tuple) and _cmp0:
                        messages[:] = list(_cmp0[0] or messages)
                        _st0 = _cmp0[1] if len(_cmp0) > 1 and isinstance(_cmp0[1], dict) else {}
                        log("PER_STEP_BUDGET_V1 compact: %s -> %s znakova, %s poruka, masked=%s" % (
                            _st0.get("before_chars"), _st0.get("after_chars"),
                            _st0.get("before_msgs"), _st0.get("masked_tools")))
                except Exception as _cce2:
                    log("PER_STEP_BUDGET_V1 compact skip: %s" % str(_cce2)[:80])
            elif _cc > _step_budget_chars:
                _kept = []
                _cut = 0
                for _i2, _m2 in enumerate(messages):
                    if not isinstance(_m2, dict):
                        _kept.append(_m2)
                        continue
                    _is_sys = str(_m2.get("role")) == "system"
                    _recent = _i2 >= len(messages) - 8
                    _cl = len(str(_m2.get("content") or ""))
                    if _is_sys or _recent or _cl <= 400:
                        _kept.append(_m2)
                    else:
                        _kept.append(dict(_m2, content=str(_m2.get("content") or "")[:400] + "\n...[skraceno]"))
                        _cut += 1
                messages[:] = _kept
                log("PER_STEP_BUDGET_V1: budzet %d prekoracen (%d) -> skraceno %d poruka" % (
                    _step_budget_chars, _cc, _cut))
        except Exception as _sbe:
            log("PER_STEP_BUDGET_V1 skip: %s" % str(_sbe)[:90])
        if _deadline_hit(sid):
            return {"ok": False, "say": "Deadline prekoracen: izvrsenje zaustavljeno.", "steps": step,
                    "trajectory": traj, "engine": "timeout", "timeout": True,
                    "status": "deadline_stopped"}
        _ct_hit1 = _ct_cancelled()
        _stop_old1 = bool(stop_requested(sid) or _stop_flagged(sid) or _hook_stop_get(sid) or (_stop_gen_get(sid) != _stop_gen0))
        if _stop_old1 or _ct_hit1:
            _hooked = _hook_stop_get(sid)
            if _hooked:
                _hook_stop_clear(sid)
            _emit_stop_event(sid)
            _hist_on_stop(sid, text, "Zaustavljeno.")
            if _ct_hit1 and not _stop_old1:
                return _ct_stop_payload(step, traj)
            return {"ok": False, "say": ("Prekinuto hookom (stop_loop)." if _hooked else "Zaustavljeno."),
                    "steps": step, "trajectory": traj,
                    "stopped": True, "engine": "stopped", "hook_stop": bool(_hooked)}
        _cblk = _daily_blocked() or _cost_blocked()
        if _cblk:
            _cblk["steps"] = step
            _bg = (_cblk.get("budget") or {})
            log("COSTGUARD_STOP_V1 spent=%.4f cap=%.4f" % (
                float(_bg.get("spent") or _cblk.get("spent_usd") or 0),
                float(_bg.get("cap") or _cblk.get("cap_usd") or 0)))
            return _cblk
        if _AGENT_BUDGET > 0 and (time.time() - _AGENT_T0) > _AGENT_BUDGET:
            _h = _hybrid_fallback(text, sid, "timeout", read_only=bool([t for t in traj if (t.get("tool") or t.get("name")) in _MUTATING]), out={"ok": False, "trajectory": traj})
            if _h:
                return _h
            try:
                _okn = [str(t.get("tool") or t.get("name")) for t in traj if t.get("ok")][-6:]
                _badn = [str(t.get("tool") or t.get("name")) for t in traj if not t.get("ok")][-6:]
                _parts = ["Vremenski limit %ds je dostignut (koraka: %d)." % (int(_AGENT_BUDGET), step)]
                if _okn:
                    _parts.append("Provjereno/izvrseno (ok): " + ", ".join(dict.fromkeys(_okn)) + ".")
                if _badn:
                    _parts.append("Nije uspjelo: " + ", ".join(dict.fromkeys(_badn)) + ".")
                _parts.append("Nastavi porukom „nastavi“ — kreni od neuspjelih koraka (ne ponavljaj uspjesne).")
                _say_t = "\n".join(_parts)
            except Exception:
                _say_t = "Vremenski limit %ds je dostignut (koraka: %d)." % (int(_AGENT_BUDGET), step)
            return {"ok": False, "partial": True, "say": _say_t, "steps": step, "trajectory": traj, "timeout": True,
                    "engine": "agent", "verified": False}
        try:
            # HOOK_DEDUP_FIX_V1: args are written in the trace both as dict and as str -> canonical JSON
            def _argkey(_a):
                try:
                    return json.dumps(_a, ensure_ascii=False, sort_keys=True)[:200] if isinstance(_a, (dict, list)) else str(_a)[:200]
                except Exception:
                    return str(_a)[:200]
            _tailv = [(str(t.get("tool")), _argkey(t.get("args")))
                      for t in (traj or [])[-8:] if isinstance(t, dict)]
            _dupv = bool(_tailv) and any(_tailv.count(x) >= 3 for x in set(_tailv))
            _greenv = any(str(t.get("tool")) in ("run", "shell", "test_run", "bash")
                          and t.get("ok") and not t.get("err")
                          for t in (traj or [])[-3:] if isinstance(t, dict))
            # DESTRUCTIVE_NO_FINAL_V1: cleanup/deletion runs to completion (don't stop early)
            _destructive = bool(_re.search(r"(?i)\b(ocisti|o\u010disti|obrisi|obri\u0161i|ukloni|rm|"
                                           r"delete|brisi|bri\u0161i|premjesti|pokreni)\b", str(text or "")))
            if _dupv and _greenv and (not _destructive) and (not _force_final[0]):
                _force_final[0] = True
                _finish_now[0] = True
                messages.append({"role": "system", "content":
                                 "Ponavljas isti alat sa istim argumentima i provjera je prosla. "
                                 "NE pozivaj nove alate; vrati KONACAN odgovor sa rezultatom i dokazom."})
                log("REPEAT_FINAL_V1: isti alat 3x + zelen run -> final")
        except Exception as _vfe:
            log("REPEAT_FINAL_V1 skip: %s" % str(_vfe)[:90])
        try:
            if step >= 12 and (not _no_progress_done[0]):
                _tail12 = [t for t in (traj or [])[-12:] if isinstance(t, dict)]
                _ro = {"fs_read", "fs_grep", "fs_glob", "fs_list", "read_file", "file_read", "repo_map",
                       "code_search", "web_search", "web_fetch", "memory_search", "memory_read",
                       "lsp_diagnostics", "lsp_hover", "lsp_overview"}
                _readonly = bool(_tail12) and all(str(t.get("tool")) in _ro for t in _tail12)
                _wrote = any(str(t.get("tool")) in ("fs_write", "fs_edit", "file_put", "write_file",
                                                    "apply_patch", "multi_file_edit", "make_pdf",
                                                    "make_doc", "make_xlsx") and t.get("ok")
                             for t in (traj or []))
                _np_ro_task = True
                try:
                    _np_kind = str(_intent_kind(sid) or "")
                    _np_ro_task = (_np_kind in ("research", "question", "compare", "code_read")
                                   or not _intent_allows("write_force", text=text, sid=sid))
                except Exception:
                    _np_ro_task = True
                if _readonly and not _wrote and not _np_ro_task:
                    _no_progress_done[0] = True
                    # NO_PROGRESS_NUDGE_V1: keep tools and nudge; never force a final/tools=0 turn here.
                    messages.append({"role": "system", "content":
                                     "Nema napretka 12 koraka (samo citanje), a zadatak trazi konkretnu izmjenu. "
                                     "SADA uradi stvarnu izmjenu (fs_edit/fs_write) ili, ako si blokiran, reci tacno "
                                     "koji fajl/komanda ti treba. Ne zavrsavaj samo najavom."})
                    log("NO_PROGRESS_V1: 12 read-only koraka bez izmjene -> nudge (alati ostaju)")
        except Exception as _npe:
            log("NO_PROGRESS_V1 skip: %s" % str(_npe)[:90], "warn")
        if len(traj) >= 5 and all(not t.get("ok") for t in traj[-5:]):
            _h = _hybrid_fallback(text, sid, "failstreak", read_only=bool([t for t in traj if (t.get("tool") or t.get("name")) in _MUTATING]), out={"ok": False, "trajectory": traj})
            return _h or _failstreak_fallback(text, traj, sid)
        _tools_use = (all_tools() if (_no_limit() or _superadmin(sid)) else _prune_tools(all_tools(), text))  # SUPERADMIN_FULL_TOOLS_V2
        try:
            if (not _external_profile()) and _is_data_question(text) and _toolset_current() is None and not (_no_limit() or _superadmin(sid)):
                _dctl = {"hc", "screenshot", "shot_fast", "run_program", "fleet_status", "fleet",
                         "media", "image_gen", "vision", "browser", "mail", "wa_send", "viber", "code_mode"}
                _db4 = len(_tools_use)
                _tools_use = [t for t in _tools_use
                              if str((t.get("function") or {}).get("name") or "") not in _dctl]
                _tools_use.sort(key=lambda t: (0 if str((t.get("function") or {}).get("name") or "").startswith(
                    ("sql", "memory_search", "fs_read", "fs_grep")) else 1))
                _dgt = _biz_schema_digest()
                messages.append({"role": "system", "content":
                                 "PODACI IZ BAZE: koristi iskljucivo alat `sql` (SELECT upit) i `sql_schema` "
                                 "za seme tabela. Ne koristi hc/shell/screenshot za podatke. Ako kolona ne "
                                 "postoji, reci tacno koja fali — ne izmisljaj broj.\n"
                                 "Odgovori nakon prvog upita koji daje broj/tabelu; ne ponavljaj isti SELECT."
                                 + ("\n\n" + _dgt if _dgt else "")})
                log("DATA_TOOLSET_V1: %d -> %d alata (sql-first)" % (_db4, len(_tools_use)))
        except Exception as _dtv:
            log("DATA_TOOLSET_V1 skip: %s" % str(_dtv)[:80], "warn")

        try:
            if ((not _external_profile())
                    and str(os.environ.get("GAMA_DECIDE", "1")).strip().lower() in ("1", "true", "on", "yes")
                    and _intent_allows("write_force", text=text, sid=sid)):
                _names = [str((t.get("function") or {}).get("name") or "") for t in _tools_use]
                _codey = bool(_re.search(r"(?i)(/tmp/|workspace/|\.py\b|\.js\b|\.ts\b|pytest|test_|"
                                        r"popravi|refaktor|rename|preimenuj|funkcij|klas[au]|import)", str(text)))
                if len(_names) > 14 and not _toolset_current() and not _codey and _dec_available():
                    _dk = "dec|%s|%d" % (hashlib.md5(str(text)[:400].encode("utf-8", "replace")).hexdigest()[:10], len(_names))
                    _dc = _DECIDE_CACHE.get(_dk)
                    if _dc and (time.time() - _dc[0]) < 300:
                        _picked = _dc[1]
                    else:
                        _b = json.dumps({"task": str(text)[:900], "tools": _names[:40]}).encode()
                        _rq = urllib.request.Request(_decision_url() + "/decide", data=_b,
                                                     headers={"Content-Type": "application/json"})
                        try:
                            with urllib.request.urlopen(_rq, timeout=4) as _rx:
                                _dd = json.loads(_rx.read().decode("utf-8", "replace"))
                            _dec_note_ok()
                        except Exception as _dce:
                            _dec_note_fail(str(_dce))
                            _dd = {}
                        _picked = [x for x in (_dd.get("tools") or []) if x in _names][:3]
                        if _picked:
                            _DECIDE_CACHE[_dk] = (time.time(), _picked)
                        if len(_DECIDE_CACHE) > 200:
                            _DECIDE_CACHE.clear()
                    if _picked:
                        _MUST = {"fs_read", "fs_write", "fs_edit", "run", "shell", "test_run",
                                 "zbroj", "fs_grep", "fs_glob", "web_search", "web_fetch"}
                        _keep = set(_picked) | (set(_names) & _MUST)
                        # DECIDE_DOMAIN_KEEP_V1 (2026-11-27): the router dropped sql/schedule for
                        try:
                            _tt = str(text or "").lower()
                            _dom = set()
                            if _re.search(r"(baz[aiu]|kupc|cijen|artikl|zalih|faktur|pdv|promet|konto|matbroj)", _tt):
                                _dom |= {"sql", "sql_schema", "sql_write"}
                            if _re.search(r"(pdf\b|dokument|docx|xlsx|excel|word)", _tt):
                                _dom |= {"make_pdf", "make_doc", "make_xlsx", "doc", "pdf_ops"}
                            if _re.search(r"(podsjetnik|podsetnik|zakazi|zakazati|schedule|reminder)", _tt):
                                _dom |= {"schedule", "remind", "calendar"}
                            if _re.search(r"(mail|mejl|e-?po[sš]t|email)", _tt):
                                _dom |= {"mail", "mail_draft", "email_search"}
                            if _re.search(r"(wa|whatsapp|viber|poruk\w+ na)", _tt):
                                _dom |= {"wa_send", "wa_send_file", "wa_read"}
                            if _dom:
                                _keep |= (set(_names) & _dom)
                                log("DECIDE_DOMAIN_KEEP_V1: +%s" % ",".join(sorted(set(_names) & _dom)))
                        except Exception as _dke:
                            log("DECIDE_DOMAIN_KEEP_V1 skip: %s" % str(_dke)[:90])
                        _tools_use = [t for t in _tools_use
                                      if str((t.get("function") or {}).get("name") or "") in _keep]
                        log("DECIDE_V1: %d -> %d alata (picked=%s, core kept)" % (
                            len(_names), len(_tools_use), ",".join(_picked)))
        except Exception as _de:
            try:
                log("DECIDE_V1 skip: %s" % str(_de)[:90])
            except Exception:
                pass
        try:
            _mem_intent = bool(_re.search(r"(?i)(memorij|mozak|mozd|možd|zapamti|zapisi|zabiljezi|sjeti|sje[cć]a[sš]|brain|sve ti je tamo|pretrazi\s+(?:gama\s+)?mozak|nastavi|prethodn|pro[sš]l)", str(text)))
            try:  # FOLLOWUP_NOBRAIN_V1: short follow-up with history -> session flow is the source, not the brain
                if _mem_intent:
                    _hlist = list(_sess_deque(sid))
                    if _hlist and _is_followup(text, _hlist) and not _re.search(r"(?i)(memorij|mozak|brain|zapamti|sjeti|sje[cć]a)", str(text)):
                        _mem_intent = False
            except Exception:
                pass
            if not _mem_intent and not (_no_limit() or _superadmin(sid)):
                _nb0 = len(_tools_use)
                _tools_use = [t for t in _tools_use if (
                    str((t.get("function") or {}).get("name") or "") in ("memory_search", "memory_read")
                    or not str((t.get("function") or {}).get("name") or "").startswith(("brain_", "graph_query", "mem_", "session_recall")))]
                if len(_tools_use) != _nb0:
                    log("MEMORY_TOOL_PRUNE_V1: %d -> %d (bez brain_*)" % (_nb0, len(_tools_use)))
        except Exception:
            pass
        try:
            _tlow = str(text or "").lower()
            _doc_intent = bool(_re.search(r"(?i)(docx|xlsx|pdf|word|excel|dokument|tabel|spreadsheet|izvje[sš]taj|izvjestaj|report|brief|poster|letak)", _tlow))
            _biz_intent = bool(_business_signal(text)) or bool(_re.search(r"(?i)(\bsql\b|baza|kupc|ponud|faktur|zalih|cijen|artikl)", _tlow))
            _before = len(_tools_use)
            def _keep_tool(_t):
                if _external_profile():
                    return True
                if _no_limit() or _superadmin(sid):
                    return True
                _n = str((_t.get("function") or {}).get("name") or "")
                if (not _doc_intent) and _n in ("make_doc", "make_pdf", "make_xlsx", "doc", "office_edit", "pdf_ops", "docx_template", "pptx_create"):
                    return False
                if (not _biz_intent) and _n in ("sql", "sql_write", "sql_schema", "ponuda", "mail", "mail_draft", "email_search", "wa_send", "wa_send_file", "wa_read", "kontiraj"):
                    return False
                if _n.startswith("plugin__") and not _re.search(r"(?i)(plugin|agent ?mem|agentmem)", str(text)):
                    return False
                _file_intent = bool(_re.search(r"(?i)(fajl|file|sa[cč]uvaj|sacuvaj|spremi|export|upi[sš]i|upisi|word|excel|docx|xlsx|pdf|dokument)", _tlow))
                if (not _file_intent) and (not _doc_intent) and (not _code_like(text)):
                    if _n in ("fs_write", "fs_edit", "file_put", "make_doc", "make_pdf", "make_xlsx", "docs_gen", "docx_template", "write_file"):
                        return False
                return True
            try:
                _dbq = bool(_re.search(r"(?i)(\bbaz[aiu]\b|\bkupc|\bfaktur|\bzalih|\bartikl|\bkorisnik)", str(text)))
                _machq = bool(_re.search(r"(?i)(\bram\b|\bcpu\b|\bgpu\b|\bdisk\b|\bmasin|\bcvor|\bserver|\bsystemd)", str(text)))
                if _dbq and not _machq and not (_no_limit() or _superadmin(sid)):
                    _nodes = ("hc", "hands", "fleet_status", "fleet_resources")
                    _b4 = len(_tools_use)
                    _tools_use = [t for t in _tools_use if str((t.get("function") or {}).get("name") or "") not in _nodes]
                    if len(_tools_use) != _b4:
                        log("DB_NO_HC_V1: %d -> %d" % (_b4, len(_tools_use)))
            except Exception:
                pass
            _tools_use = [t for t in _tools_use if _keep_tool(t)]
            if len(_tools_use) != _before:
                log("GENERAL_TOOL_PRUNE_V1: %d -> %d (doc=%s biz=%s)" % (_before, len(_tools_use), _doc_intent, _biz_intent))
            _tools_pruned = list(_tools_use)
        except Exception:
            _tools_pruned = list(_tools_use)
        try:
            _tpk_on = str(os.environ.get("GAMA_TOOL_PICK", "0")).strip().lower() in ("1", "true", "on", "yes")
            if _tpk_on and len(_tools_use) > 40:
                try:
                    import gama_tool_rag as _TR
                    _k = int(os.environ.get("GAMA_TOOL_PICK_K", "32") or 32)
                    _picked = _TR.pick(text, _tools_use, k=max(12, _k))
                    if _picked and len(_picked) < len(_tools_use):
                        log("TOOL_PICK_V1: %d -> %d alata (k=%d)" % (len(_tools_use), len(_picked), _k))
                        _tools_use = _picked
                except Exception as _tpe:
                    log("TOOL_PICK_V1 skip: %s" % str(_tpe)[:80])
        except Exception:
            pass
        try:
            if (not (_no_limit() or _superadmin(sid))) and _code_like(text) and _intent_allows("code_work", text=text, sid=sid):
                _ct_before = len(_tools_use)
                _tools_use = _code_toolset(_tools_use)
                if len(_tools_use) != _ct_before:
                    log("CODE_TOOLSET_V1: %d -> %d alata" % (_ct_before, len(_tools_use)))
        except Exception:
            pass
        try:  # INTENT_TOOL_FILTER_V1: without allow_write -> mutating tools aren't even in the schema (superadmin/no_limit bypass)
            if (not _intent_allow_write()) and not (_no_limit() or _superadmin(sid)):
                import gama_turnplan as _TP2
                _iw0 = len(_tools_use)
                _tools_use = [t for t in _tools_use
                              if str((t.get("function") or {}).get("name") or "") not in _TP2.WRITE_TOOLS]
                if len(_tools_use) != _iw0:
                    log("INTENT_TOOL_FILTER_V1: %d -> %d alata (kind=%s, bez write)" % (
                        _iw0, len(_tools_use), _intent_kind()))
        except Exception as _itfe:
            log("INTENT_TOOL_FILTER_V1 skip: %s" % str(_itfe)[:90])
        try:
            import gama_sig_jit as _SJ
            if (not _no_limit()) and _SJ.enabled() and len(_tools_use or []) > _SJ.min_tools():  # NO_LIMIT_SIGJIT_V1
                _denv = _get_cur_decision()
                _dtier = str((_denv or {}).get("tier") or "").upper()
                if _dtier not in ("SEND", "IRREVERSIBLE"):
                    _t0j = time.time()
                    _det_pick = None
                    _det_done = False
                    try:
                        import gama_intent as _GId
                        _gi = _GId.classify(text) or {}
                        if _gi.get("tool") and float(_gi.get("confidence") or 0) >= 0.80:
                            _det_pick = str(_gi.get("tool"))
                    except Exception:
                        pass
                    if _det_pick:
                        _narrow, _names = _SJ.narrow_tools(_tools_use, _det_pick)
                        if _narrow:
                            _saved = _SJ.estimate_saved(_tools_use, _narrow)
                            _SJ.note(call=True, picked=True, saved=_saved, ms=0.0)
                            _tools_use = _narrow
                            log("SIG_JIT: deterministicki %s -> %d alata (usteda ~%d tok, 0 ms)" % (
                                _det_pick, len(_narrow), _saved))
                            _det_done = True
                    if not _det_pick:
                        _slim = list(_tools_use[:40])
                        try:
                            import gama_intent as _GIj
                            _it = (_GIj.classify(text) or {}).get("tool")
                            if _it:
                                _hit = [t for t in all_tools() if (t.get("function") or {}).get("name") == _it]
                                if _hit and all((t.get("function") or {}).get("name") != _it for t in _slim):
                                    _slim = _hit + _slim
                                    log("SIG_JIT_INTENT: dodat %s u kandidate" % _it)
                        except Exception:
                            pass
                        _slim = _slim[:40]
                    if not _det_done:
                        _pick = None
                        _rmeta = {}
                        if _SJ.local_url():
                            _pick, _rmeta = _SJ.router_call(text, _slim, timeout=8.0)
                            _ans = str(_rmeta.get("answer") or "")
                            _msj = float(_rmeta.get("ms") or 0.0)
                        else:
                            _rres = llm_chat(_SJ.router_prompt(text, _slim), tools=None,
                                             timeout=25, temperature=0.0)
                            _ans = ((_rres or {}).get("message") or {}).get("content") or ""
                            _pick = _SJ.parse_choice(_ans, _slim)
                            _msj = 0.0
                        if _pick:
                            _narrow, _names = _SJ.narrow_tools(_tools_use, _pick)
                            if _narrow:
                                _saved = _SJ.estimate_saved(_tools_use, _narrow)
                                _SJ.note(call=True, picked=True, saved=_saved, ms=_msj)
                                _tools_use = _narrow
                                log("SIG_JIT: izabran %s -> %d alata (usteda ~%d tok, %.0f ms)" % (
                                    _pick, len(_narrow), _saved, _msj))
                        else:
                            _SJ.note(call=True, fallback=True, ms=_msj)
                            log("SIG_JIT: ruter bez pogotka (%.0f ms) odgovor=%r -> normalan tok" % (
                                _msj, str(_ans)[:60]))
        except Exception as _sje:
            try:
                log("SIG_JIT skip: %s" % str(_sje)[:120], "warn")
            except Exception:
                pass
        _prog_sel = None
        _deferred_on = False
        if not _no_limit():  # NO_LIMIT_TOOLS_V1: full/owner/grant -> all tools, no ToolRAG truncation
            _prog_sel = _select_tools_progressive(text, _tools_use)  # PROGRESSIVE_TOOLS_V2
            _deferred_on = (False if _prog_sel is not None else _deferred_enabled())  # DEFERRED_TOOLS_V1
            if _prog_sel is not None:
                _tools_use = _prog_sel
            elif _deferred_on:
                _tools_use = _select_tools_for_prompt(text, _tools_use)
        elif _deferred_enabled() and not _no_limit():
            _tools_use = _select_tools_for_prompt(text, _tools_use)
            _deferred_on = True
            try:
                log("DEFERRED_FULL: n=%d (GAMA_DEFERRED_FULL=1)" % len(_tools_use))
            except Exception:
                pass
        # REGISTRY_FIRST tool-selekcija (hybrid lexical+vektor); fallback gama_tool_rag; default ON
        if (not _no_limit()) and (not _deferred_on) and (_prog_sel is None) and str(os.environ.get("GAMA_TOOL_RAG", "1")).lower() not in ("0", "false", "off", "no"):
            _sel = None
            try:
                if _REGISTRY is not None and _REGISTRY.get().ready:
                    _sel = _REGISTRY.get().pick_tools(text, _tools_use, k=int(os.environ.get("GAMA_TOOL_RAG_K", "40")), core=_TOOLRAG_CORE)
            except Exception:
                _sel = None
            if not _sel and _TRAG is not None:
                try:
                    _sel = _TRAG.pick(text, _tools_use, k=int(os.environ.get("GAMA_TOOL_RAG_K", "32")), core_names=_TOOLRAG_CORE)
                except Exception:
                    _sel = None
            if _sel:
                _MAXTOOLS = int(os.environ.get("GAMA_MAX_TOOLS", "48"))  # TOOLRAG_CAP_V1
                _core_names_sel = {str(x) for x in _TOOLRAG_CORE}
                _core_sel = [t for t in _sel if str((t.get("function") or {}).get("name") or "") in _core_names_sel]
                _rest_sel = [t for t in _sel if str((t.get("function") or {}).get("name") or "") not in _core_names_sel]
                _tools_use = (_core_sel + _rest_sel)[:max(_MAXTOOLS, len(_core_sel))]
                log("TOOLRAG_CORE_KEEP_V1: core=%d rest=%d total=%d" % (len(_core_sel), len(_rest_sel), len(_tools_use)))
        if _no_limit() and not _deferred_on:
            try:
                _prio = ("hc", "run_program", "run", "shell", "ssh", "fleet_status", "fleet",
                         "fs_read", "fs_write", "fs_edit", "fs_grep", "fs_glob", "fs_list",
                         "tool_search", "sql", "zbroj", "memory_search", "memory_read", "memory_write", "pypi_stats",
                         "doc", "make_doc", "make_pdf", "make_xlsx", "media", "image_gen",
                         "browser", "vision", "see", "ocr", "mail", "mail_draft", "sandbox", "todo_write", "gama_ask",
                         "session_recall", "skill_load", "checkpoint", "rollback", "load_tools",
                         "subagent", "subagent_batch", "sister", "web_search", "web_fetch", "code_mode",
                         "apply_patch", "multi_file_edit", "test_run", "sql_schema", "plan")
                _ord = {n: i for i, n in enumerate(_prio)}
                def _k(_t):
                    _n = str((_t.get("function") or {}).get("name") or "")
                    return (_ord.get(_n, 999), _n)
                _tools_use = sorted(_tools_use, key=_k)
                _cap = int(os.environ.get("GAMA_NO_LIMIT_TOOLS", "96"))
                try:
                    # TOOL_MODES_V1: keep full registry available here; final tool-mode filter picks lean/code/general/max
                    _cap = max(_cap, int(os.environ.get("GAMA_NO_LIMIT_TOOLS_MAX", "400") or 400))
                except Exception:
                    pass
                if len(_tools_use) > _cap:
                    _tools_use = _tools_use[:_cap]
            except Exception:
                pass
        try:
            if _no_limit():
                _nms = [str((t.get("function") or {}).get("name") or "") for t in _tools_use]
                log("NO_LIMIT_TOOLS_V1: n=%d hc=%s run=%s shell=%s fleet=%s"
                    % (len(_nms), "hc" in _nms, "run_program" in _nms, "shell" in _nms, "fleet_status" in _nms))
        except Exception:
            pass
        # PLUGIN_TOOLS_VISIBLE_V1 (F2): plugin tools are few and MUST be visible to the model
        try:
            if PLUGIN_TOOLS:
                _pn = [t for t in all_tools()
                       if str((t.get("function") or {}).get("name") or "").startswith("plugin__")][:8]
                _have = set((t.get("function") or {}).get("name") for t in _tools_use)
                _pn = [t for t in _pn if (t.get("function") or {}).get("name") not in _have]
                if _pn:
                    if "plugin" in str(text).lower():
                        _tools_use = _pn + _tools_use
                    else:
                        _tools_use = _tools_use + _pn
        except Exception:
            pass
        # GAMA_PROFILE_V1: code profil -> fs/git/test/apply_patch/worktree/repomap LSP/serena prvi;
        _prof_g = (_profile() == "general")
        if _profile_code() or _prof_g:
            try:
                _code_prio = ("fs_read", "fs_write", "fs_edit", "fs_grep", "fs_glob", "git",
                              "test_run", "autofix", "apply_patch", "worktree", "repomap", "shell",
                              "sandbox", "code", "sister", "todo_write", "verify")
                if _prof_g:
                    _code_prio = _code_prio + (
                        "dev_run", "diagnostics_run", "lsp_symbols", "lsp_definition", "lsp_references",
                        "lsp_overview", "lsp_diagnostics", "lsp_hover", "lsp_servers", "lsp_rename",
                        "sandbox_shell", "subagent", "plan", "context_compact",
                        "web_search", "web_fetch", "deep_research", "research", "deep_search",
                        "memory_search", "memory_write", "memory_read",
                        "make_doc", "make_pdf", "make_xlsx", "docx_template", "office_edit", "skill_load")
                _biz_low = ("ponuda", "kalkul", "sql_write", "gama_script", "gama_ask", "brain_ask",
                            "email_search", "persona", "expert", "crew")
                _by = {(t.get("function") or {}).get("name"): t for t in _tools_use}
                try:  # ensure core code tools are offered even if ToolRAG missed them
                    for _t in all_tools():
                        _n0 = (_t.get("function") or {}).get("name")
                        if _n0 in _code_prio and _n0 not in _by:
                            _by[_n0] = _t
                except Exception:
                    pass
                _pre = [_by[n] for n in _code_prio if n in _by]
                _rest = [t for t in _tools_use if t not in _pre and (t.get("function") or {}).get("name") not in _biz_low]
                _low = [t for t in _tools_use if (t.get("function") or {}).get("name") in _biz_low]
                if _pre or _low:
                    _tools_use = _pre + _rest + _low
                    log("PROFILE_CODE_TOOLS_V1: prio=%d biz_low=%d" % (len(_pre), len(_low)))
            except Exception:
                pass
        if _rt.get("intent_tool"):
            try:
                _itn = _rt["intent_tool"]
                _hit = [t for t in _tools_use if (t.get("function") or {}).get("name") == _itn] or \
                       [t for t in all_tools() if (t.get("function") or {}).get("name") == _itn]
                if _hit:
                    _tools_use = _hit + [t for t in _tools_use if t not in _hit]
            except Exception:
                pass
        try:
            if str(os.environ.get("GAMA_EXT_MCP", "1")).lower() not in ("0", "false", "off", "no"):
                _pfx = _ext_prefixes_for(text)
                # EXT_SERENA_GUARD_V1: symbol tools (serena replace_symbol_body/find_symbol) fall outside
                # the indexed repo (e.g. /tmp) -> don't offer them; fs_edit/fs_write do the job.
                _pfx = [x for x in (_pfx or ()) if x not in ("replace_symbol_body", "find_symbol",
                                                             "get_symbols", "replace_regex")]
                if _pfx:
                    _ext = _external_defs()
                    _added = 0
                    for _d in _ext:
                        _n = (_d.get("function") or {}).get("name", "")
                        if _n and _n in ("replace_symbol_body", "find_symbol", "get_symbols"):
                            continue
                        if _n and any(p in _n for p in _pfx) and _d not in _tools_use and _added < 20:  # EXT_ONDEMAND_20_V1
                            _tools_use.append(_d)
                            _added += 1
                    if _added:
                        log("EXT_MCP_ONDEMAND_V1: +%d (%s) za: %s" % (_added, ",".join(_pfx[:3]), _truncate(str(text), 50)))
        except Exception:
            pass
        try:
            if _re.search(r'(/tmp/|workspace/|[A-Za-z]:\\|\bfajl\b|\.txt\b|\.py\b|\.docx\b|\.xlsx\b)', str(text), _re.I) and \
               _re.search(r'(napisi|napiši|upisi|upiši|kreiraj|napravi|izvrsi|izvrši|pokreni|prebroj)', str(text), _re.I):
                _tools_use = [t for t in _tools_use if (t.get("function") or {}).get("name") not in
                              ("route", "sister", "pool", "motor", "vertex", "hands", "swarm", "dag", "director", "fanout_smart")]
        except Exception:
            pass
        # TOOLSET_V1 (2026-10-21): per-request allowlist (X-Gama-Tools / body tools).
        try:
            _tset = _toolset_current()
            if _tset:
                _before = len(_tools_use)
                _tools_use = [t for t in _tools_use
                              if _tool_canon((t.get("function") or {}).get("name")) in _tset]
                if _deferred_on or _prog_sel is not None:
                    _tools_use = _toolset_union(_tools_use, _tset)  # DEFERRED_TOOLSET_V1
                if _before != len(_tools_use):
                    log("TOOLSET_V1: seme filtrirane %d -> %d" % (_before, len(_tools_use)))
        except Exception:
            pass
        # PROFILE_TOOL_FILTER_V1 (2026-10-22): code profil sklanja swarm/dag/fleet/hc/hands/run_program SEME.
        if _external_profile():
            _tools_use = [t for t in all_tools()
                          if ((((t.get("function") or {}).get("name") or "") in PRODUCT_ALLOWED_TOOLS
                               or ((t.get("function") or {}).get("name") or "").startswith(("plugin__", "mcp__"))
                               or ((t.get("function") or {}).get("name") or "") in _h_ctx.MCP_NAMES)
                              and ((t.get("function") or {}).get("name") or "") not in _PUBLIC_BLOCKED_TOOLS)]
            try:
                _tset_e = _toolset_current()
                if _tset_e:
                    _tools_use = [t for t in _tools_use
                                  if _tool_canon((t.get("function") or {}).get("name")) in _tset_e]
            except Exception:
                pass
        try:
            _tf_before = len(_tools_use)
            _tools_use = _profile_filter_tools(_tools_use, text)
            if _tf_before != len(_tools_use):
                log("PROFILE_TOOL_FILTER_V1: %d -> %d sema (profil=%s)" % (_tf_before, len(_tools_use), _profile()))
        except Exception:
            pass
        # CONTEXT_COMPRESSION_WIRING_V1 (2026-11-13): DecisionEnvelope iz Gate 1:
        try:
            _cc_env = _CUR_DECISION_V.get()  # in the run_agent thread, Gate 1 had just set env
            if isinstance(_cc_env, dict) and _cc_env:
                _cc_imper = bool(_re.search(r"(?i)\b(napisi|napi[sš]i|napravi|kreiraj|popravi|ispravi|izmijeni|izmeni|dodaj|obri[sš]i|upisi|upi[sš]i|pokreni|izvr[sš]i|izvrsi|refaktor\w*|preimenuj|prebaci|instaliraj|deploy|restart\w*|build|create|make|write|implement|develop|add|fix|run|edit)\b", str(text or ""))) or _intent_allow_write(text=str(text or ""), sid=str(sid or ""))
                if _cc_env.get("tier") == "READ" and not _no_limit() and not _cc_imper:
                    _cc_before = len(_tools_use)
                    _tools_use = _read_tier_filter_tools(_tools_use, _cc_env)
                    if _cc_before != len(_tools_use):
                        log("CONTEXT_COMPRESSION_WIRING_V1: READ tier -> %d -> %d sema (mutating uklonjeni)"
                            % (_cc_before, len(_tools_use)))
                if (_profile_code() and _cc_should_try(sid)
                        and str(os.environ.get("GAMA_DECISION_CONTEXT", "1")).lower() not in ("0", "false", "off", "no")):
                    try:
                        import gama_decision_context as _DCTX
                        # DCTX_TIMEOUT_V1 (2026-12-06, HANG_DUMP: repomap3/ast.parse u 30-thread
                        # daemonu visio 319 s -> bench dobio steps=0, tri puta zaredom).
                        # Context compression is an ADD-ON, never a critical path: hard timeout.
                        def _cc_call():
                            try:
                                return _DCTX.extract_compressed_context(
                                    _cc_env, root_dir=os.getcwd(),
                                    budget_tokens=int(os.environ.get("GAMA_DECISION_CONTEXT_BUDGET", "4000")),
                                    user_text=str(text or ""))
                            except Exception as _cce0:
                                log("CONTEXT_COMPRESSION_WIRING_V1: kompresija skip: %s" % str(_cce0)[:140], "warn")
                                return None
                        _cc_to = float(os.environ.get("GAMA_DECISION_CONTEXT_TIMEOUT", "8") or 8)
                        import concurrent.futures as _cf
                        _cc_ex = _cf.ThreadPoolExecutor(max_workers=1)
                        try:
                            _cc_res = _cc_ex.submit(_cc_call).result(timeout=_cc_to)
                        except _cf.TimeoutError:
                            log("DCTX_TIMEOUT_V1: kompresija prekinuta poslije %.0fs" % _cc_to, "warn")
                            _cc_res = None
                            _cc_note(None, timed_out=True)
                        finally:
                            _cc_ex.shutdown(wait=False)
                        if isinstance(_cc_res, dict) and _cc_res.get("ok") and _cc_res.get("formatted_context"):
                            # CTX_COMPRESS_ONCE_V1 (2026-12-09, dokaz bench73: 118 kompakcija a
                            # ctx_chars=291.429 -> ~$1.46/run). This block was added on EVERY
                            # CTX_COMPRESS_SIZE_V2 (2026-12-09, proof bench74: 4/17 with 12k
                            # compression vs 9/17 with full context -> compression was cutting
                            if str(sid or "").startswith("swe-"):
                                _cc_txt = ""
                            else:
                                _cc_txt = ("KOMPRESOVAN KONTEKST (relevantni fajlovi/simboli):\n"
                                           + str(_cc_res["formatted_context"])[:24000])
                            _cc_idx = None
                            for _i_cc, _m_cc in enumerate(messages):
                                if (isinstance(_m_cc, dict) and str(_m_cc.get("role")) == "system"
                                        and "KOMPRESOVAN KONTEKST" in str(_m_cc.get("content") or "")):
                                    _cc_idx = _i_cc
                                    break
                            if not _cc_txt:
                                # swe-* mjerni run: BENCH_CTX_ANCHOR nosi F2P test + module,
                                log("CONTEXT_COMPRESSION_WIRING_V1: preskoceno za mjerni run")
                            elif _cc_idx is None:
                                messages.append({"role": "system", "content": _cc_txt})
                                log("CONTEXT_COMPRESSION_WIRING_V1: %d fajlova, %d tokena (dodato)" % (
                                    int(_cc_res.get("files_count") or 0), int(_cc_res.get("tokens_used") or 0)))
                            else:
                                messages[_cc_idx] = {"role": "system", "content": _cc_txt}
                                log("CONTEXT_COMPRESSION_WIRING_V1: %d fajlova (zamijenjeno, bez gomilanja)" % (
                                    int(_cc_res.get("files_count") or 0)))
                    except Exception as _cce:
                        log("CONTEXT_COMPRESSION_WIRING_V1: kompresija skip: %s" % str(_cce)[:140], "warn")
        except Exception as _ccw:
            log("CONTEXT_COMPRESSION_WIRING_V1 skip: %s" % str(_ccw)[:140], "warn")
        _trimmy = {"gama_ask", "brain_ask", "ask"}  # TRIM_SLOW_V1: gama_ask/brain_ask/ask zovu motor interno i vise (>75s) — izbaci iz ponude
        if not _re.search(r'(kod|python|funkcij|skript|programir|bug|refactor|implementir|napis[i]?\s*kod|kompajl|test|aplikacij|web ?sajt)', str(text), _re.I):
            _trimmy.add("opencode")  # OPENCODE_SLOW_V1: don't offer for data/SQL tasks (opencode is heavy/slow)
        _tools_use = [t for t in _tools_use if (t.get("function") or {}).get("name") not in _trimmy]
        # TOOLS_FREEZE_CODE_V1 (2026-10-21): u code profilu UVIJEK zamrznuto (isti redoslijed = stabilan
        _fz_env = str(os.environ.get("GAMA_TOOLS_FREEZE", "")).strip().lower()
        # GAMA_TOOLS_FREEZE=0 in the service is global tuning; the code profile has its OWN flag (default 1).
        _fz_code_env = str(os.environ.get("GAMA_TOOLS_FREEZE_CODE", "1")).strip().lower()
        _fz_on = (_fz_env in ("1", "true", "on", "yes")) or (
            _profile_code() and _fz_code_env not in ("0", "false", "off", "no"))
        if _fz_on:
            if _tools_frozen is None:
                _tools_frozen = list(_tools_use)
                if _profile_code():
                    log("TOOLS_FREEZE_CODE_V1: %d alata zamrznuto za zahtjev" % len(_tools_frozen))
            else:
                _tools_use = list(_tools_frozen)
        # CTX_COMPACT_V1: drzi historiju u budzetu (observation masking + anchored compaction)
        if _CTX is not None:
            try:
                _ctx_budget = int(os.environ.get("GAMA_CTX_CHARS_FULL", "120000")) if _profile_full() else int(os.environ.get("GAMA_CTX_CHARS", "90000"))
                try:  # TOKEN_ACCOUNTING_V1: jedan estimator; pod P1B budzet dolazi iz tokena
                    import gama_tokens as _TK
                    import gama_p1 as _P1t
                    _tokn = _TK.messages(messages)
                    if _P1t.p1b_enabled():
                        _ctx_budget = _TK.budget_chars()
                    log("TOKENS_V1 step=%s tok=%s budget_chars=%s" % (step, _tokn, _ctx_budget))
                except Exception:
                    pass
                # CTX_KEEP_ADAPTIVE_V1 (2026-11-16): keep_recent=8 masked at 10+ steps
                try:
                    _ctx_keep = int(os.environ.get("GAMA_CTX_KEEP_RECENT", "0")) or max(8, min(48, 3 * (step + 3)))
                except Exception:
                    _ctx_keep = 8
                import gama_agent as _AGc
                messages, _cst = _AGc.context_compact(messages, max_chars=_ctx_budget,
                                                      keep_recent=_ctx_keep, protect_tools=6)
                if _cst.get("masked_tools") or _cst.get("dropped_msgs"):
                    log("CTX_COMPACT_V1: %s->%s chars (masked=%s dropped=%s keep=%s)" % (_cst["before_chars"], _cst["after_chars"], _cst["masked_tools"], _cst["dropped_msgs"], _ctx_keep))
            except Exception:
                pass
        try:
            if _profile() == "bash":
                _bash_t = [t for t in (_tools_use or [])
                           if str((t.get("function") or {}).get("name") or "") == "run"]
                if not _bash_t:
                    _bash_t = [t for t in all_tools()
                               if str((t.get("function") or {}).get("name") or "") == "run"]
                if _bash_t:
                    if len(_tools_use or []) != 1:
                        log("BASH_PROFILE_V1: tools %d -> 1 (run)" % len(_tools_use or []))
                    _tools_use = _bash_t
                    # BASH_PROFILE_HINT_V1 (2026-12-10, proof: the agent, with 1 schema, still called
                    # fs_edit/fs_read -> ok=False i gubio korake). Kratko uputstvo = Schmidov
                    try:
                        if not any("JEDAN ALAT" in str(m.get("content") or "") for m in (messages or [])[-4:]):
                            messages.append({"role": "system", "content":
                                "JEDAN ALAT: `run` (shell). Fajlove citaj sa `cat`/`sed -n`, mijenjaj sa "
                                "`python - <<'PY'` ili `sed -i`, testiraj sa `python -m pytest ...`. "
                                "Ne postoji fs_edit/fs_write/apply_patch — ne pozivaj ih. Radi u folderu iz zadatka."})
                    except Exception:
                        pass
        except Exception as _bpe:
            log("BASH_PROFILE_V1 skip: %s" % str(_bpe)[:80])
        try:
            if _tools_use and str(vars(harness).get("GAMA_TOOLCALL_GUARD", "1")) not in ("0", "off", "false", "no"):
                _tm = _toolcall_model(_req_model_get() or locals().get("_RUN_MODEL0") or "", _model)
                if _tm and _tm != _model:
                    try:
                        _cur_ok = bool(_model and resolve_model(str(_model)))
                    except Exception:
                        _cur_ok = False
                    if _cur_ok:
                        log("TOOLCALL_MODEL_GUARD_V1: skip (%s se razrjesava, ne mijenjam na %s)" % (
                            str(_model)[:36], str(_tm)[:36]))
                    else:
                        log("TOOLCALL_MODEL_GUARD_V1: %s -> %s" % (str(_model)[:40], _tm[:40]))
                        _model = _tm
        except Exception:
            pass
        _tllm = time.time()
        _st_first = [None]
        try:
            emit_gama("─ korak %d ─" % (step + 1))
        except Exception:
            pass

        def _on_content(_d, _self=[None]):
            if _st_first[0] is None:
                _st_first[0] = time.time()
            try:
                emit_event({"type": "gama_text", "text": _d, "step": int(step)})
            except Exception:
                pass

        def _on_reason(_d):
            if _st_first[0] is None:
                _st_first[0] = time.time()
            try:
                emit_event({"type": "gama_reason", "text": _d, "step": int(step)})
            except Exception:
                pass

        try:
            _sanitize_tool_msgs(messages)
        except Exception:
            pass
        if _pfx_stable:
            try:
                _pfx_full = list(_tools_use)
            except Exception:
                _pfx_full = None
        _core_mode = False
        try:
            _core_on = (not _external_profile()) and str(os.environ.get("GAMA_HARNESS_CORE", "1")).lower() not in ("0", "false", "off", "no")
            _code_small = False
            try:
                # CODE_TOOLSET_ALWAYS_V1: kod zadatak -> uvijek tight set na svakom koraku
                _code_small = (not _external_profile()) and (_is_code_task(text) and _intent_allows("code_work", text=text, sid=sid) and not _toolset_current() and not (_no_limit() or _superadmin(sid)))
            except Exception:
                _code_small = False
            if _code_small:
                try:
                    _all_c = list(_tools_use)
                    _ct_code = [t for t in _all_c if (t.get("function") or {}).get("name") in _TOOLS_CODE]
                    if 6 <= len(_ct_code) < len(_tools_use):
                        _nb0 = len(_tools_use)
                        _tools_use = _ct_code
                        _core_mode = True
                        # TOOLS_CODE_NEVER_DROP_WRITE_V1 (2026-12-06, dokaz ABC_VERIFICATION:
                        _must = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch")
                        _have = set((t.get("function") or {}).get("name") for t in _tools_use)
                        _lost = [t for t in _all_c
                                 if (t.get("function") or {}).get("name") in _must
                                 and (t.get("function") or {}).get("name") not in _have]
                        if _lost:
                            _tools_use = list(_tools_use) + _lost
                            log("TOOLS_CODE_NEVER_DROP_WRITE_V1: vraceno %d write alata (%s)"
                                % (len(_lost), [(t.get("function") or {}).get("name") for t in _lost]))
                        log("TOOLS_CODE_V1: %d sema (od %d, bilo %d) za kod zadatak"
                            % (len(_tools_use), _nb0, len(_ct_code)))
                except Exception:
                    _core_mode = False
            _core_ok = ((not _code_small) and _core_on and not _deferred_on and step == 0 and not traj
                        and not _rt.get("intent_tool") and not _toolset_current() and not _profile_code()
                        and not (_no_limit() or _superadmin(sid))
                        and _core_eligible(text))  # ACTION_CORE_V1: i akcije koriste suzeni set
            if _core_ok:
                _nb_core = len(_tools_use)
                try:
                    _all_core = list(_tools_use)
                except Exception:
                    _all_core = _tools_use
                if _core_needs_tools(text) and not _intent_allows("code_work", text=text, sid=sid):
                    _want = set(_TOOLS_CORE) | set(_TOOLS_ACTION_EXTRA)  # ACTION_TOOLS_V1
                else:
                    _want = set(_TOOLS_CORE)
                if _re.search(r"(?i)(subagent|pod-?agent|podagent|agent_types)", str(text or "")):
                    _want |= {"subagent", "subagent_batch", "agent_types", "subagent_status"}
                try:
                    _want |= _required_tool_names(text)
                except Exception:
                    pass
                _ct_core = [t for t in _all_core if (t.get("function") or {}).get("name") in _want]
                _ct_core = _intent_filter_tools(_ct_core)  # INTENT_TOOL_FILTER_V1 (CORE too)
                if 6 <= len(_ct_core) < _nb_core:
                    _tools_use = _ct_core
                    _core_mode = True
                    log("TOOLS_CORE_V1: %d sema (od %d) za obican upit" % (len(_tools_use), _nb_core))
        except Exception as _core_e:
            _core_mode = False
            try:
                log("TOOLS_CORE_V1 skip: %s" % str(_core_e)[:120])
            except Exception:
                pass
        if _pfx_stable:
            try:
                if step == 0:
                    if _core_mode:
                        _pfx_tools = list(_tools_use)
                        _pfx_core_active = True
                        _pfx_sig = hashlib.sha256("|".join(str((t.get("function") or {}).get("name") or "") for t in _tools_use).encode("utf-8", "replace")).hexdigest()[:12]
                        log("PREFIX_STABLE_V1: korak 0 CORE zamrznut tools=%d sig=%s (puni=%d)" % (len(_pfx_tools), _pfx_sig, len(_pfx_full or [])))
                elif _pfx_tools is not None:
                    _tools_use = list(_pfx_tools)
                    _core_mode = _pfx_core_active
                    _pfx_sig = hashlib.sha256("|".join(str((t.get("function") or {}).get("name") or "") for t in _tools_use).encode("utf-8", "replace")).hexdigest()[:12]
                    log("PREFIX_STABLE_V1: korak %d tools=%d sig=%s core=%s" % (step + 1, len(_tools_use), _pfx_sig, _core_mode))
            except Exception:
                pass
        try:  # TOKEN_LEDGER_V1: context of schemas actually sent for this LLM call
            _tld = _get_cur_decision() or {}
            _llm_ctx_set_tl(tools_n=len(_tools_use),
                            schema_bytes=_tl_schema_bytes_of(_tools_use),
                            engine=str(_tld.get("engine_hint") or "llm"),
                            tier=str(_tld.get("tier") or ""),
                            route=str(_tld.get("route") or ""),
                            sid=str(sid or ""))
        except Exception:
            pass
        _bpc = _budget_precheck(messages, tools=_tools_use, model=_model, sid=sid)  # BUDGET_PRECHECK_V1
        if _bpc:
            try:
                log("BUDGET_PRECHECK_V1: prekid (%s) est=%.6f spent=%.6f limit=%.6f sid=%s" % (
                    _bpc.get("budget"), _bpc.get("estimate_usd") or 0, _bpc.get("spent_usd") or 0,
                    _bpc.get("limit_usd") or _bpc.get("session_limit_usd") or 0, str(sid)[:50]))
            except Exception:
                pass
            _bpc.update({"steps": step, "trajectory": traj})
            return _bpc
        # SUBMIT_TWO_PHASE_V1 (2026-12-07, GEMINI_RESEARCH: SWE-agent dvofazni submit --
        try:
            if _force_final[0] and not vars(harness).get("_submit_seen", {}).get(str(sid or "")[:60]):
                _wrote2 = any(isinstance(t, dict) and t.get("ok") and str(t.get("tool") or "") in
                              ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file")
                              for t in (traj or []))
                _ran2 = any(isinstance(t, dict) and str(t.get("tool") or "") in ("run", "shell", "test_run")
                            for t in (traj or [])[-6:])
                if _wrote2 and not _ran2:
                    vars(harness).setdefault("_submit_seen", {})[str(sid or "")[:60]] = 1
                    _force_final[0] = False
                    _dif = ""
                    try:
                        import subprocess as _sp9
                        _dif = _sp9.run(["git", "-c", "core.fileMode=false", "diff", "--stat", "HEAD"],
                                        cwd=os.getcwd(), capture_output=True, text=True, timeout=30).stdout[:800]
                    except Exception:
                        pass
                    messages.append({"role": "system", "content":
                                     "PRIJE FINALA: napravio si izmjenu ali NISI pokrenuo nijedan test.\n"
                                     "Tvoj diff:\n%s\nPokreni ciljani test. Ako pada, ISPRAVI. "
                                     "Ako prolazi, reci DONE." % (_dif or "(nema diffa)")})
                    log("SUBMIT_TWO_PHASE_V1: final odbijen, trazim provjeru testa")
        except Exception as _stp:
            log("SUBMIT_TWO_PHASE_V1 skip: %s" % str(_stp)[:80])
        try:  # TEST_GREEN_FINAL_V1: testovi prosli -> ne trosi nove korake, trazi finalni odgovor
            if _force_final[0]:
                _force_final[0] = False
                # FORCE_FINAL_HONEST_V1 (2026-12-07, AGENT_LOOP_STOPS: `_force_final` se pali i na
                # RED_LOOP_CAP/NO_PROGRESS -- the test is RED, and the harness was sending the model
                _was_green = (bool(_green_note[0]) or bool(_green_final[0])) if "_green_note" in dir() else bool(_green_final[0])
                _ro_ff = False
                _del_ok_g = True
                _finish_now_v = bool(_finish_now[0])
                _finish_now[0] = False
                if not _was_green and not _finish_now_v:
                    _wrote = any(isinstance(t, dict) and t.get("ok") and str(t.get("tool") or "") in
                                 ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file")
                                 for t in (traj or []))
                    log("FORCE_FINAL_HONEST_V1: final bez zelenog testa (wrote=%s) -> iskrena poruka" % _wrote)
                    try:
                        _pl_ff = _intent_get(str(sid or "")) or {}
                        _kind_ff = str(_pl_ff.get("kind") or "")
                        _ro_ff = (_kind_ff in ("research", "question", "compare", "code_read")
                                  or not _intent_allows("write_force", text=text, sid=sid))
                    except Exception:
                        _ro_ff = False
                    if _ro_ff:
                        messages.append({"role": "system", "content":
                                         "READ-ONLY zadatak: NE mijenjaj fajlove i ne trazi test. "
                                         "Vrati konačan, tačan odgovor na osnovu pročitanog (bez alata)."})
                        log("FORCE_FINAL_HONEST_V1: read-only -> bez zahtjeva za izmjenom")
                    elif _wrote:
                        messages.append({"role": "system", "content":
                                         "IZMJENA JE NAPRAVLJENA ali testovi NISU potvrdili da prolaze. "
                                         "Pokreni ciljani test da provjeris, i ako pada ispravi uzrok."})
                    else:
                        messages.append({"role": "system", "content":
                                         "NISI NAPRAVIO IZMJENU. Ne zavrsavaj — procitaj relevantni fajl "
                                         "i uradi izmjenu (fs_edit/fs_write), pa pokreni test."})
                if _was_green:
                    try:  # GREEN_FINAL_DELIVERABLE_PENDING_V1 (CMP6): ne gasi alate dok .md deliverable nije popunjen
                        if _DELIV_EXT_RE.search(str(text or "")):
                            _cw_g = _code_project_dir(text, traj) or _cwd_effective()
                            _del_ok_g = _deliverables_done(text, _cw_g, traj)
                    except Exception:
                        _del_ok_g = True
                elif _finish_now_v and not _was_green:
                    messages.append({"role": "system", "content":
                                     "ZADATAK JE ZAVRSEN (upis/ponovljeni alat je potvrdjen). "
                                     "Ne pozivaj nove alate; vrati konačan odgovor sa rezultatom i dokazom."})
                    log("FORCE_FINAL_HONEST_V1: finish-now final -> bez novih alata")
                # FINAL_TOOLS_ONLY_WHEN_READY_V1: strip tools only when this really is the final
                # answer (green tests + deliverables done, finish-now simple final, or read-only synthesis).
                _final_no_tools = bool((_was_green and _del_ok_g) or _ro_ff or _finish_now_v)
                _forced_final_call[0] = _final_no_tools
                if _final_no_tools:
                    _tools_use = []
                if _was_green and _del_ok_g and not any("TESTOVI PROLAZE" in str(m.get("content") or "") for m in messages[-3:]):
                    messages.append({"role": "system", "content":
                                     "TESTOVI PROLAZE (rc=0). Ne pozivaj nove alate; vrati KONACAN odgovor "
                                     "sa fajlovima, komandom i rc=0."})
                elif _was_green and not _del_ok_g:
                    messages.append({"role": "system", "content":
                                     "TESTOVI PROLAZE, ali traženi deliverable (npr. AGENT_FINAL_ANSWER.md) još nije popunjen. "
                                     "Dovrši ga SADA stvarnim alatom (fs_write/fs_edit), pa odgovori kratko."})
                    try:
                        log("GREEN_FINAL_DELIVERABLE_PENDING_V1 sid=%s" % str(sid or "")[:30])
                    except Exception:
                        pass
                try:
                    log("TEST_GREEN_FINAL_V1: green=%s tools_odbroj=%d final_no_tools=%s" % (
                        _was_green, len(_tools_use or []), _final_no_tools))
                except Exception:
                    pass
        except Exception:
            pass
        try:  # PHASE_TIMING_V2 (opt-in): GAMA_PHASE_LOG=1 -> /tmp/phase.log (dijagnostika latencije)
            if str(os.environ.get("GAMA_PHASE_LOG", "0")).strip().lower() in ("1", "true", "on", "yes"):
                with open("/tmp/phase.log", "a") as _phf:
                    _phf.write("%.2f step=%s tools=%d ctx=%d\n" % (
                        time.time() - _rt0, step, len(_tools_use or []),
                        sum(len(str(m.get("content") or "")) for m in messages)))
        except Exception as _pme:
            log("PHASE_TIMING_V2 skip: %s" % str(_pme)[:80])
        try:
            _pl_ph = _intent_get(str(sid or "")) or {}
            _phase_ok = (str(_pl_ph.get("kind") or "") == "code_fix"
                         and str(_pl_ph.get("artifact") or "") in ("code", "app"))
        except Exception:
            _phase_ok = False
        try:
            if _phase_ok and _intent_allows("code_work", text=text, sid=sid):
                _ph, _ph_hint = _phase_tick(sid, traj, str(text or ""))
                if _ph_hint:
                    messages.append({"role": "system", "content": _ph_hint})
                    log("PHASE_LOOP_V1: %s" % _ph)
        except Exception:
            pass
        _SID_LOCK_TS[str(sid or "default")] = time.time()
        try:  # ROUTE_PHASE_V1 (2026-12-04): model po FAZI zadatka, ne po duzini
            import gama_route_phase as _rp
            if _phase_ok and str(os.environ.get("GAMA_ROUTE_PHASE", "0")).strip().lower() in ("1", "true", "on", "yes"):
                _phx, _phx_hint = _phase_tick(sid, traj, str(text or ""))
                _fails = int(getattr(_TL_FAST, "failn", 0) or 0)
                _dl = 0
                try:
                    _dl = sum(abs(int(x.get("add") or 0)) + abs(int(x.get("del") or 0))
                              for x in (traj or []) if isinstance(x, dict) and x.get("tool") in ("fs_edit", "fs_write"))
                except Exception:
                    _dl = 0
                _ft = len({str((t.get("args") or {}).get("path") or "") for t in (traj or [])
                           if isinstance(t, dict) and t.get("ok") and str(t.get("tool")) in ("fs_edit", "fs_write")})
                _mdl, _why = _rp.route(_phx, fails=_fails, diff_lines=_dl, files_touched=_ft,
                                       ctx_pct=float(_ctx_pct_get(sid) if "_ctx_pct_get" in vars(harness) else 0.0))
                if _mdl and _mdl != _model:
                    log("ROUTE_PHASE_V1: %s -> %s (%s)" % (_phx, _mdl, _why))
                    _model = _mdl
        except Exception as _rpe:
            log("ROUTE_PHASE_V1 skip: %s" % str(_rpe)[:80])
        # tool_calls 3/3 with "required", 0/3 with "auto"; the loop ALWAYS sent "auto").
        # TOOL_CHOICE_REQUIRED_OFF_V1 (2026-12-06, proof bench37: 11143 gave steps=0 with
        _tools_use = _intent_filter_tools(_tools_use)  # posljednja linija odbrane seme po intentu
        # disabled; REQUIRED_TOOLS_KEEP was returning memory_read/memory_search (tools=2) -> the model
        if _green_final[0]:
            _tools_use = []
        try:  # REQUIRED_TOOLS_KEEP_V1: explicitly requested/domain tools must never disappear
            _req_keep = _required_tool_names(text)
            if _req_keep:
                _have_keep = {str((t.get("function") or {}).get("name") or "") for t in _tools_use if isinstance(t, dict)}
                _add_keep = []
                for _tk in (all_tools() or []):
                    try:
                        _tn = str((_tk.get("function") or {}).get("name") or "")
                    except Exception:
                        _tn = ""
                    if _tn in _req_keep and _tn not in _have_keep and _toolset_allowed(_tn):
                        if _tn in _MUTATING and not _intent_allow_write():
                            continue
                        _add_keep.append(_tk); _have_keep.add(_tn)
                if _add_keep:
                    _tools_use = list(_tools_use) + _add_keep
                    log("REQUIRED_TOOLS_KEEP_V1: +%s (n=%d)" % (
                        ",".join(sorted(_req_keep)), len(_tools_use)))
        except Exception:
            pass
        try:
            if _is_data_question(text) and _toolset_current() is None and not _external_profile():
                _dkeep = {"sql", "sql_schema", "fs_read", "fs_grep", "memory_search", "memory_read",
                          "verify", "todo_write", "run", "shell", "fs_glob"}
                try:  # DATA_SHELL_FOR_SQLITE_V1 (CMP3 M13/M04): SQLite .db tasks need python/shell + write tools
                    if _intent_allow_write():
                        _dkeep |= {"fs_write", "fs_edit", "multi_file_edit", "apply_patch"}
                except Exception:
                    pass
                _dk2 = [t for t in _tools_use
                        if str((t.get("function") or {}).get("name") or "") in _dkeep]
                _have2 = {str((t.get("function") or {}).get("name") or "") for t in _dk2}
                # DATA_SQL_INJECT_V1: selection was known to exclude `sql` (proof: the model reported
                _need_list2 = ["sql", "sql_schema", "fs_read", "fs_grep", "run", "shell", "fs_glob"]
                if _intent_allow_write():
                    _need_list2 += ["fs_write", "fs_edit", "multi_file_edit", "apply_patch"]
                for _need2 in _need_list2:
                    if _need2 in _have2 or not _toolset_allowed(_need2):
                        continue
                    if _need2 in _MUTATING and not _intent_allow_write():
                        continue
                    for _t2 in all_tools() or []:
                        if str((_t2.get("function") or {}).get("name") or "") == _need2:
                            _dk2.append(_t2); _have2.add(_need2); break
                if _dk2:
                    _tools_use = _dk2
                    log("DATA_TOOLSET_V2: %d alata (sql-only, sql=%s)" % (
                        len(_tools_use), "sql" in _have2))
        except Exception as _dv2:
            log("DATA_TOOLSET_V2 skip: %s" % str(_dv2)[:80], "warn")
        try:  # FINAL_TOOL_SAFETY_V1: allowlist, READ tier, profile and no-write intent always win after re-adds
            if _toolset_current() is not None:
                _tools_use = [t for t in (_tools_use or []) if _toolset_allowed(str((t.get("function") or {}).get("name") or ""))]
            if not _intent_allow_write():
                _tools_use = [t for t in (_tools_use or [])
                              if _tool_canon(str((t.get("function") or {}).get("name") or "")) not in set(_MUTATING)]
            try:
                _tools_use = _intent_filter_tools(_tools_use, sid=sid)
            except Exception:
                pass
            try:
                _tools_use = _profile_filter_tools(_tools_use, text=text, profile=_profile())
            except Exception:
                pass
        except Exception as _fts:
            log("FINAL_TOOL_SAFETY_V1 skip: %s" % str(_fts)[:80])
        try:
            if not _intent_allow_write():
                log("INTENT_TOOLS_FINAL_V1: n=%d names=%s" % (
                    len(_tools_use), ",".join(str((t.get("function") or {}).get("name") or "")
                                              for t in _tools_use[:14])))
        except Exception:
            pass
        try:
            if step == 0 and not traj and _re.search(r"(?i)(alat\s+subagent|koristi\s+(?:svoj\s+)?(?:alat\s+)?subagent|preko\s+subagenta|u\s+jednom\s+subagent)", str(text or "")):
                messages.append({"role": "system", "content":
                    "KORISNIK JE IZRICITO TRAZIO ALAT `subagent` (tool_calls name=subagent, args={task: '...'}). "
                    "Pozovi SADA subagent alat umjesto da zadatak radis direktno; ne zovi sestre ni multi-agent."})
                if not _re.search(r"(?i)(subagent|pod-?agent|podagent)", str(_tools_use)):
                    try:
                        _allx = all_tools()
                        _wantx = {"subagent", "agent_types", "subagent_batch", "subagent_status"}
                        _tools_use = list(_tools_use) + [t for t in _allx if ((t.get("function") or {}).get("name") in _wantx) and ((t.get("function") or {}).get("name") not in {((u.get("function") or {}).get("name")) for u in _tools_use})]
                    except Exception:
                        pass
        except Exception:
            pass
        if _forced_final_call[0]:
            _tools_use = []
            log("FORCED_FINAL_NO_TOOLS_V1: final bez alata")
        try:
            _tmode = _tool_mode_current(_model)
            if _tmode == "lean":
                _lean_small = bool(_lean_tools_enabled(_model))
                _explicit_no_tools = bool(_re.search(
                    r"(?i)(bez\s+alata|ne\s+koristi\s+alat|without\s+tools|no\s+tools)", str(text or "")))
                if _lean_direct_qa(text) and (_lean_small or _explicit_no_tools) and not traj and _toolset_current() is None:
                    _tools_use = []
                    if not any("LEAN_DIRECT_QA_V1" in str(_m.get("content") or "") for _m in messages[-6:]):
                        messages.append({"role": "system", "content":
                            "LEAN_DIRECT_QA_V1: ovo je pitanje/tekst bez potrebe za alatima. "
                            "Odgovori direktno iz znanja ili datog konteksta. NE pozivaj alate."})
                    log("LEAN_DIRECT_QA_V1: tools disabled (model=%s)" % str(_model or "")[:80])
                else:
                    _n_before = len(_tools_use or [])
                    _tools_use = _tool_mode_filter(_tools_use, "lean", text=text, model=_model)
                    # OPENCODE_TOOL_FIRST_V1: anti-tool SMALL_MODEL_LEAN prompt only for real small/local models,
                    # never for strong models (DeepSeek/etc) that merely run under lean mode.
                    if _lean_small and not any("SMALL_MODEL_LEAN_V1" in str(_m.get("content") or "") for _m in messages[-8:]):
                        messages.append({"role": "system", "content": _lean_prompt_block()})
                    if step == 0:
                        log("LEAN_TOOLS_V1: model=%s tools %d -> %d names=%s" % (
                            str(_model or "")[:80], _n_before, len(_tools_use or []),
                            ",".join(_lean_tool_name(t) for t in (_tools_use or [])[:20])))
            elif _tmode in _TOOL_MODE_LISTS:
                _n_before = len(_tools_use or [])
                _tools_use = _tool_mode_filter(_tools_use, _tmode, text=text, model=_model)
                if step == 0:
                    log("TOOL_MODE_V1: mode=%s tools %d -> %d" % (_tmode, _n_before, len(_tools_use or [])))
        except Exception as _leane:
            log("TOOL_MODE_V1 skip: %s" % str(_leane)[:120], "warn")
        try:
            _nlim_before = len(_tools_use or [])
            _tools_use = _apply_tool_limit(_tools_use)
            if step == 0:
                log("TOOL_LIMIT_V1: before=%d final=%d limit=%d lean=%s names=%s" % (
                    _nlim_before, len(_tools_use or []), _tool_limit_n(),
                    bool(_lean_tools_enabled(_model)),
                    ",".join(_lean_tool_name(t) for t in (_tools_use or [])[:35])))
        except Exception as _tle:
            log("TOOL_LIMIT_V1 skip: %s" % str(_tle)[:120], "warn")
        _tc_use = ("auto" if _tools_use else None)
        try:
            if _tools_use and int(_blank_streak[0]) >= 2 and str(os.environ.get("GAMA_TC_REQUIRED", "0")).strip().lower() in ("1", "true", "on", "yes"):
                _tc_use = "required"
                log("TOOL_CHOICE_REQUIRED_V1: %d praznih odgovora -> required" % _blank_streak[0])
        except Exception:
            pass
        try:
            # STREAM_RESET_V1: a nudged/retried LLM call must replace the previous streamed attempt in the UI
            if step > 0:
                emit_event({"type": "gama_reset"})
        except Exception:
            pass
        try:  # DEFERRED_STUB_TAIL_V1 (batch193): advertise hidden MCP/plugin names in a tail system message
            if _deferred_on or _prog_sel is not None:
                from gama_core.agent.deferred_tool_stubs import apply_deferred_stubs as _apply_dstubs
                messages = _apply_dstubs(_h_ctx, messages, all_tools(), _tools_use)
        except Exception:
            pass
        messages = _prompt_snapshot_apply(messages, tools=(_tools_use or None), sid=sid, model=_model)
        resp = llm_chat_stream(messages, tools=(_tools_use or None), tool_choice=_tc_use, model=_model,
                               timeout=int(os.environ.get("GAMA_AGENT_LLM_TIMEOUT", "90")),
                               on_content=_on_content, on_reason=_on_reason)
        try:  # STEP_RECEIPT_V1: per-call latency/TTFT/tokens/cost/tools/files
            _sr_dur = int((time.time() - _tllm) * 1000)
            _sr_ttft = int((_st_first[0] - _tllm) * 1000) if _st_first[0] else None
            _ru = resp.get("usage") if isinstance(resp.get("usage"), dict) else {}
            _rpt = int(_ru.get("prompt_tokens") or 0)
            _rct = int(_ru.get("completion_tokens") or 0)
            _rcached = int(_ru.get("cached_tokens") or _ru.get("cache_hit_tokens") or 0)
            try:
                _rcached = int(_rcached or ((_ru.get("prompt_tokens_details") or {}).get("cached_tokens") or 0))
            except Exception:
                pass
            _rcost = _ru.get("cost_usd")
            if _rcost is None:
                try:
                    _rcost = float(_cost_usd_for(str(resp.get("via") or resp.get("model") or _model or ""), _rpt, _rct)[0] or 0.0)
                except Exception:
                    _rcost = None
            _rm = resp.get("message") if isinstance(resp.get("message"), dict) else {}
            _tc_r = _rm.get("tool_calls") or []
            _sr_tools, _sr_files = [], []
            for _tc_rx in _tc_r:
                if not isinstance(_tc_rx, dict):
                    continue
                _fn_rx = _tc_rx.get("function") or {}
                _nm_rx = str(_fn_rx.get("name") or "").strip()
                if _nm_rx:
                    _sr_tools.append(_nm_rx)
                try:
                    _aa_rx = _parse_args(_fn_rx.get("arguments"))
                    if isinstance(_aa_rx, dict):
                        for _fk_rx in ("path", "file", "filepath", "filename", "target"):
                            _fv_rx = _aa_rx.get(_fk_rx)
                            if isinstance(_fv_rx, str) and _fv_rx.strip() and _fv_rx not in _sr_files:
                                _sr_files.append(_fv_rx[:240])
                                break
                except Exception:
                    pass
            _sr_rec = {"type": "step_receipt", "step": int(step) + 1,
                       "ok": bool(resp.get("ok")), "model": str(resp.get("via") or resp.get("model") or _model or "")[:120],
                       "ms": _sr_dur, "ttft_ms": _sr_ttft,
                       "prompt_tokens": _rpt, "completion_tokens": _rct, "cached_tokens": _rcached,
                       "cost_usd": (round(float(_rcost), 8) if _rcost is not None else None),
                       "tools": _sr_tools[:12], "files": _sr_files[:8],
                       "finish": str(resp.get("finish_reason") or "")[:24], "ts": int(time.time() * 1000)}
            _step_receipts.append(_sr_rec)
            emit_event(_sr_rec)
            log("STEP_RECEIPT_V1 step=%d ms=%d ttft=%s tok=%d/%d cached=%d tools=%d files=%d sid=%s" % (
                int(step) + 1, _sr_dur, str(_sr_ttft), _rpt, _rct, _rcached,
                len(_sr_tools), len(_sr_files), str(sid or "")[:36]))
        except Exception:
            pass
        if resp.get("steer_interrupt"):
            _stv_s = _steer_take(sid)
            _pm_s = resp.get("message") or {}
            _pc_s = str(_pm_s.get("content") or "").strip()
            try:
                _am_s = {"role": "assistant",
                         "content": ((_pc_s[:3000] + "\n[prekinuto novom korisnickom instrukcijom]") if _pc_s
                                     else "(prekinuto radi nove korisnicke instrukcije)")}
                if "deepseek" in str(resp.get("via") or resp.get("provider") or resp.get("model") or "").lower():
                    _am_s["reasoning_content"] = str(_pm_s.get("reasoning_content") or "")
                messages.append(_am_s)
            except Exception:
                pass
            if _stv_s:
                _wf_reads = 0  # STEER_FRESH_WRITE_BUDGET_V1
                messages.append({"role": "system", "content":
                                 "STEER (korisnik je ubacio OVO usred turna i to je OBAVEZNO): " + _stv_s +
                                 "\nAko nova instrukcija mijenja/prekida tekuci posao, odmah preusmjeri i prekini stari pristup; ako je dopuna, uklopi je. Ne ponavljaj zavrsene korake."})
                try:
                    emit_event({"type": "status", "text": "new instruction received — adapting…"})
                except Exception:
                    pass
                log("STEER_V1: stream prekinut odmah (%d znakova) -> nova instrukcija" % len(_stv_s))
            else:
                log("STEER_V1: stream prekinut ali nema teksta (race) -> nastavljam")
            continue
        if (not resp.get("ok")) and resp.get("stopped"):
            try:
                _hist_on_stop(sid, text, "Zaustavljeno.")
            except Exception:
                pass
            return {"ok": False, "say": "Zaustavljeno.", "steps": step + 1, "trajectory": traj,
                    "stopped": True, "engine": "stopped"}
        if not resp.get("ok"):
            try:
                _lad_env = str(os.environ.get("GAMA_CODE_LADDER") or "").strip()
                if _lad_env:
                    _lad = [x.strip() for x in _lad_env.split(",") if x.strip()]
                else:
                    _alw2 = [x.strip() for x in str(os.environ.get("GAMA_PROV_ALLOWED") or "").split(",") if x.strip()]
                    if _alw2 and "deepseek" not in _alw2 and "deepinfra" in _alw2:
                        _lad = ["deepinfra/deepseek-ai/DeepSeek-V4-Pro",
                                "deepinfra/deepseek-ai/DeepSeek-V4.1-Flash"]
                    else:
                        _lad = ["deepseek/deepseek-flash"]
                if str(os.environ.get("GAMA_SUB_FALLBACK", "0")).lower() in ("1", "true", "on", "yes"):
                    _lad.append("subscription/claude-sonnet")
                if str(_model or "").startswith("deepseek/"):
                    _lad = ["deepseek/deepseek-flash"]
                _cur = str(_model or "")
                if (_code_like(text) and _cur in _lad and _lad.index(_cur) < len(_lad) - 1
                        and _model_failure_transient(resp)):
                    _nxt = _lad[_lad.index(_cur) + 1]
                    log("MODEL_LADDER_V1: %s -> %s (%s)" % (_cur, _nxt, str(resp.get("err"))[:80]))
                    _model = _nxt
                    continue
            except Exception as _lde:
                try:
                    log("MODEL_LADDER_V1 greska: %s" % str(_lde)[:120])
                except Exception:
                    pass
            if resp.get("budget_precheck"):
                try:
                    log("BUDGET_PRECHECK_V1: LLM sloj odbio (%s) est=%.6f" % (
                        resp.get("budget"), resp.get("estimate_usd") or 0))
                except Exception:
                    pass
                resp.update({"steps": step, "trajectory": traj})
                return resp
            _llm_cap = int(os.environ.get("GAMA_AGENT_LLM_TIMEOUT", "90"))
            if _AGENT_BUDGET > 0:
                _rem = int(_AGENT_BUDGET - (time.time() - _AGENT_T0))
                _llm_cap = max(12, min(_llm_cap, _rem))
            if _AGENT_SOFT and (time.time() - _AGENT_T0) > _AGENT_SOFT and (not _soft_done["ok"]):
                _soft_done["ok"] = True
                try:
                    messages.append({"role": "system", "content": "VRIJEME: blizu limita. NE pozivaj nove alate. Sažmi: šta je provjereno (sa dokazom iz alata) i šta nije završeno. Kratko, bez izmišljanja."})
                except Exception:
                    pass
                log("TIME_SOFT_FINAL_V1: %.0fs -> bez alata, trazim sazetak" % (time.time() - _AGENT_T0))
            _hb_green = False
            try:
                _hb_green = bool(_harbor_bridge_active(sid))
            except Exception:
                _hb_green = False
            if _soft_done["ok"] or (_green_final[0] and not _hb_green):
                if _tools_use:
                    log("GREEN_NO_TOOLS_V1: gasim %d alata (green=%s)" % (len(_tools_use), _green_final[0]))
                _tools_use = []
            try:  # TOOL_RESULT_CLEAR_V1: na >70% konteksta skrati STARE tool izlaze (ne diraj zadnja 2)
                if step >= 2:
                    _cc_now = sum(len(str(m.get("content") or "")) for m in messages if isinstance(m, dict))
                    if _cc_now > int(0.7 * _step_budget_chars):
                        _tool_idx = [i for i, m in enumerate(messages) if isinstance(m, dict) and m.get("role") == "tool"]
                        _keep = set(_tool_idx[-2:])
                        _cut = 0
                        for _i3 in _tool_idx:
                            if _i3 in _keep:
                                continue
                            _m3 = messages[_i3]
                            _c3 = str(_m3.get("content") or "")
                            if len(_c3) > 400:
                                messages[_i3] = dict(_m3, content=_c3[:400] + "\n...[stari tool izlaz skracen, %d znakova]" % len(_c3))
                                _cut += 1
                        if _cut:
                            log("TOOL_RESULT_CLEAR_V1: %d starih tool izlaza skraceno (ctx=%d)" % (_cut, _cc_now))
            except Exception as _trce:
                log("TOOL_RESULT_CLEAR_V1 skip: %s" % str(_trce)[:90], "warn")
            try:
                if step == 0:
                    log("PRE_LLM_V1 %.1fs sid=%s msgs=%d tools=%d media=%s" % (
                        time.time() - _AGENT_T0, str(sid or "")[:40], len(messages), len(_tools_use or []),
                        bool(_re.search(r"\[Sadr[^\]]*slike:", " ".join(str(m.get("content") or "")[:200] for m in messages[-3:])))))
            except Exception:
                pass
            resp = llm_chat(messages, tools=_tools_use, tool_choice="auto", model=_model, timeout=_llm_cap)
        try:
            log("LLM_START_V1 step=%d model=%s tools=%d caps=%ds sid=%s"
                % (int(step), str(_model or "?")[:40], len(_tools_use or []), int(_llm_cap or 0),
                   str(sid or "")[:40]))
        except Exception:
            pass
        try:
            _LAST_MODEL_TL.name = resp.get("via") or resp.get("model") or resp.get("provider") or ""
        except Exception:
            pass
        try:  # PROMPT_DUMP_V1 (debug): GAMA_PROMPT_DUMP=1 -> /tmp/gama_prompts/<sid>/<step>.json
            if str(os.environ.get("GAMA_PROMPT_DUMP", "0")).strip().lower() in ("1", "true", "on", "yes"):
                _pdir = os.path.join("/tmp/gama_prompts", re.sub(r"[^A-Za-z0-9_.-]", "_", str(sid or "anon"))[:60])
                os.makedirs(_pdir, exist_ok=True)
                with open(os.path.join(_pdir, "%02d.json" % int(step)), "w", encoding="utf-8") as _pf:
                    json.dump({"sid": sid, "step": step, "model": _model,
                               "tools": [str((t.get("function") or {}).get("name") or t) for t in (_tools_use or [])],
                               "messages": messages}, _pf, ensure_ascii=False, indent=1)
        except Exception:
            pass
        try:
            log("LLM_CALL_V1 %.2fs via=%s tools=%d ctx_chars=%d fin=%s cached=%s sid=%s" % (
                time.time() - _tllm, resp.get("via") or resp.get("provider") or "?", len(_tools_use),
                sum(len(str(m.get("content") or "")) for m in messages),
                str(resp.get("finish_reason") or "-")[:12],
                str(((resp.get("usage") or {}).get("cached_tokens")
                     if isinstance(resp.get("usage"), dict) else None)),
                str(sid or "")[:40]))
        except Exception:
            pass
        if not resp.get("ok"):
            _rerr = str(resp.get("err") or "no provider available")
            if not _rerr.startswith(("LLM error:", "LLM stream error:")):
                _rerr = "LLM error: " + _rerr
            return {"ok": False, "say": _rerr, "steps": step, "trajectory": traj}
        _bx = _budget_exceeded()  # BUDGET_CAP_V1: tvrdi cap po zahtjevu
        if _bx:
            try:
                log("BUDGET_CAP_V1: prekid (%s) spent=%.6f USD limit=%.6f tokens=%d/%d" % (
                    _bx.get("budget"), _bx.get("spent_usd") or 0, _bx.get("limit_usd") or 0,
                    _bx.get("tokens") or 0, _bx.get("limit_tokens") or 0))
            except Exception:
                pass
            _bx.update({"say": "Stopped due to budget (%.6f USD > %.6f USD, tokens %d/%d)." % (
                _bx.get("spent_usd") or 0, _bx.get("limit_usd") or 0,
                _bx.get("tokens") or 0, _bx.get("limit_tokens") or 0),
                "steps": step, "trajectory": traj})
            return _bx
        _sbx = _session_budget_exceeded(sid)  # SESSION_BUDGET_V1: cap po sidu (zadnjih 24h)
        if _sbx:
            try:
                log("SESSION_BUDGET_V1: prekid sid=%s cost=%.6f limit=%.6f" % (
                    str(sid)[:60], _sbx.get("session_cost_usd") or 0, _sbx.get("limit") or 0))
            except Exception:
                pass
            _sbx.update({"say": "Stopped due to session budget (%.6f USD > %.6f USD in the last 24h)." % (
                _sbx.get("session_cost_usd") or 0, _sbx.get("limit") or 0),
                "steps": step, "trajectory": traj})
            return _sbx
        msg = resp.get("message") or {}
        # DEEPSEEK_REASONING_V1 (2026-11-16): DeepSeek thinking mode zahtijeva da se
        _deep_reason = ("deepseek" in str(resp.get("via") or resp.get("provider") or
                                          resp.get("model") or "").lower())
        if _deep_reason:
            if "reasoning_content" not in msg:
                msg["reasoning_content"] = ""
        else:
            msg.pop("reasoning_content", None)
        try:
            _mc = str(msg.get("content") or "").strip()
            if _mc:
                _last_say[0] = _mc
        except Exception:
            pass
        # BLANK_STREAK_COUNTER_V1 (2026-12-06, ABC: presjecen stream = ok=true, content_len=0,
        try:
            if not (msg.get("tool_calls") or []) and not str(msg.get("content") or "").strip():
                _blank_streak[0] += 1
                if str(resp.get("finish_reason") or "") == "length":
                    log("FINISH_REASON_LENGTH_V1: odgovor presjecen (completion_tokens=%s) sid=%s"
                        % (((resp.get("usage") or {}).get("completion_tokens") if isinstance(resp.get("usage"), dict) else "?"),
                           str(sid or "")[:40]))
            else:
                _blank_streak[0] = 0
        except Exception:
            pass
        if _forced_final_call[0]:
            _forced_final_call[0] = False
            try:  # GREEN_FINAL_DETERMINISTIC_V1 (2026-12-01): no extra LLM call (~2.3 s)
                _det_on = str(os.environ.get("GAMA_GREEN_FINAL_DET", "1")).strip().lower() in ("1", "true", "on", "yes")
                _gn0 = str(_green_note[0] or "")
                _mc_det = str(msg.get("content") or "").strip()
                if _det_on and _gn0 and not (len(_mc_det) > 20):
                    _dfiles = []
                    for _t in (traj or [])[-10:]:
                        if not isinstance(_t, dict) or not _t.get("ok"):
                            continue
                        _tn = str(_t.get("tool") or "")
                        _ap = (_t.get("args") or {})
                        if _tn in ("fs_write", "fs_edit", "file_put", "write_file") and _ap.get("path"):
                            _pp = str(_ap["path"])
                            if os.path.isfile(_pp) and _pp not in _dfiles:
                                _dfiles.append(_pp)
                        elif _tn == "multi_file_edit":
                            for _e in (_ap.get("edits") or [])[:10]:
                                if isinstance(_e, dict) and _e.get("path") and os.path.isfile(str(_e["path"])):
                                    _dfiles.append(str(_e["path"]))
                    if _dfiles:
                        _dsay = ("**Uradjeno i provjereno:**\n" +
                                 "\n".join("- `%s` (%d B)" % (x, os.path.getsize(x)) for x in _dfiles[:8]) +
                                 "\n\n**Test:** `%s`" % _gn0)
                        _dres = {"ok": True, "say": _dsay[:2500], "steps": step,
                                 "trajectory": traj, "engine": "agent", "verified": True,
                                 "proof": {"verified": True, "checks": ["test"], "edited": _dfiles[:8],
                                           "cmd": _gn0, "note": "green test after write (deterministic final)"}}
                        log("GREEN_FINAL_DETERMINISTIC_V1: %d fajla, bez LLM finala" % len(_dfiles))
                        return _dres
            except Exception as _gfd:
                log("GREEN_FINAL_DETERMINISTIC_V1 skip: %s" % str(_gfd)[:90], "warn")
            try:
                _fc = str(msg.get("content") or "").strip()
            except Exception:
                _fc = ""
            if not _fc:
                try:
                    _fc = str(_last_say[0] or "")
                except Exception:
                    _fc = ""
            _note = str(_green_note[0] or "")
            if _note and "passed" not in _fc.lower():
                _fc = (_fc.rstrip() + "\n\n**Auto-test:** `%s`" % _note).strip()
            if _note and "self-review" not in _fc.lower():
                _fc = (_fc.rstrip() + "\n\n**Self-review:** %s" % _note).strip()
            _ftvf = _final_test_verify(sid, traj, text)
            if _ftvf and not _ftvf.get("ok"):
                log("FINAL_TEST_VERIFY_V1: forced-final ok=false rc=%s sid=%s" % (
                    str(_ftvf.get("rc")), str(sid or "")[:30]), "warn")
                # repair/best-of-n -> 5413 died here with rc=1, even though SELF_REPAIR existed
                try:
                    _bofn = int(os.environ.get("GAMA_BEST_OF_N", "2") or 2)
                    if _bofn >= 2 and str(os.environ.get("GAMA_SELF_REPAIR", "1")).strip().lower() not in ("0", "false", "off", "no"):
                        _rp2 = ("Tvoj patch NIJE prosao nezavisnu provjeru.\nKOMANDA: %s (rc=%s)\n"
                                "IZLAZ (zadnjih 800):\n%s\n\n"
                                "NOVA STRATEGIJA: 1) napisi mali repro koji PADA, 2) popravi UZROK, "
                                "3) pokreni isti test + regresiju. Ne mijenjaj postojece testove." % (
                                    str(_ftvf.get("cmd"))[:200], _ftvf.get("rc"),
                                    str(_ftvf.get("out") or "")[-800:]))
                        _snap_d, _snap_ok = _repo_snap(_code_project_dir(text, traj) or WORKDIR)
                        _o_r2 = _run_agent_capped(_rp2, sid=sid, max_steps=12,
                                                  timeout=float(os.environ.get("GAMA_BEST_OF_N_S", "300") or 300),
                                                  label="forced_repair")
                        if isinstance(_o_r2, dict):
                            traj = list(traj or []) + list(_o_r2.get("trajectory") or [])
                            _ftvf2 = _final_test_verify(sid, traj, text)
                            if _ftvf2 and _ftvf2.get("ok"):
                                log("FORCED_FINAL_REPAIR_V1: ispravka PROSLA (rc=0)")
                                _fc = str(_o_r2.get("say") or _fc or "")[:4000]
                                _ftvf = _ftvf2
                                _ftvf["ok"] = True
                            else:
                                log("FORCED_FINAL_REPAIR_V1: ispravka nije prosla (rc=%s)" %
                                    str((_ftvf2 or {}).get("rc")))
                                if _snap_ok and _repo_restore(_code_project_dir(text, traj) or WORKDIR, _snap_d):
                                    log("BEST_CANDIDATE_KEEP_V1: vracen patch od prije repair-a")
                                    _ftvf = _final_test_verify(sid, traj, text) or _ftvf
                except Exception as _fre:
                    log("FORCED_FINAL_REPAIR_V1 skip: %s" % str(_fre)[:90])
            if _ftvf and not _ftvf.get("ok"):
                _sayf2 = ("**Nezavisna provjera nije prosla:** `%s` rc=%s\n%s\n\n%s" % (
                    _ftvf.get("cmd"), _ftvf.get("rc"), str(_ftvf.get("out") or "")[-600:],
                    _fc or "")).strip()[:2500]
                return {"ok": False, "say": _sayf2, "steps": step, "trajectory": traj,
                        "engine": "agent", "verified": False, "note": "test_failed_independent",
                        "independent_test": {k: _ftvf.get(k) for k in ("ok", "cmd", "rc", "n_files", "sec", "timeout")}}
            # FORCED_FINAL_TRUTH_V1 (2026-12-09): forced-final previously returned
            try:
                _fw = any(isinstance(_t, dict) and _t.get("ok") and str(_t.get("tool") or "") in
                          ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file")
                          for _t in (traj or []))
                if not _fw:
                    try:
                        _fw = _shell_wrote(traj)
                    except Exception:
                        _fw = False
            except Exception:
                _fw = False
            _ro_retf = False
            try:
                _ro_retf = not _intent_allows("write_force", text=text, sid=sid)
            except Exception:
                _ro_retf = False
            _okf = bool(_note) or _fw or _ro_retf or not _code_like(text)
            # and whether it compiles — without an empty claim.
            _say_ff = _fc
            if not _say_ff:
                if _note:
                    _say_ff = "Gotovo (testovi prolaze)."
                elif _fw:
                    _edp = []
                    try:
                        for _t3 in (traj or []):
                            if isinstance(_t3, dict) and _t3.get("ok") and str(_t3.get("tool") or "") in (
                                    "fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file"):
                                _pp3 = str((_t3.get("args") or {}).get("path") or "")
                                if _pp3 and _pp3 not in _edp:
                                    _edp.append(_pp3)
                    except Exception:
                        pass
                    _comp_ok = True
                    for _pp4 in _edp[:6]:
                        if _pp4.endswith(".py"):
                            try:
                                with open(_pp4, "r", encoding="utf-8", errors="replace") as _f4:
                                    compile(_f4.read(), _pp4, "exec")
                            except Exception:
                                _comp_ok = False
                                break
                    _lgw = _lang_of_text(str(_cur_user() or ""))
                    _WL = {
                        "en": ("**Changed:** ", " — compiles", " — does NOT compile", "Not confirmed."),
                        "fr": ("**Modifié :** ", " — compile", " — NE compile PAS", "Non confirmé."),
                        "de": ("**Geändert:** ", " — kompiliert", " — kompiliert NICHT", "Nicht bestätigt."),
                        "es": ("**Modificado:** ", " — compila", " — NO compila", "No confirmado."),
                        "it": ("**Modificato:** ", " — compila", " — NON compila", "Non confermato."),
                        "pt": ("**Modificado:** ", " — compila", " — NÃO compila", "Não confirmado."),
                    }
                    _wl = _WL.get(str(_lgw or "")[:2])
                    if _wl:
                        _say_ff = (_wl[0] + (", ".join(os.path.basename(x) for x in _edp[:6]) or "(no path)")
                                   + (_wl[1] if _comp_ok else _wl[2]))
                    else:
                        _say_ff = ("**Izmijenjeno:** %s%s" % (
                            ", ".join(os.path.basename(x) for x in _edp[:6]) or "(nema putanje)",
                            " — kompajlira se" if _comp_ok else " — NE kompajlira se"))
                else:
                    _lgw0 = _lang_of_text(str(_cur_user() or ""))
                    _say_ff = {"en": "Not confirmed.", "fr": "Non confirmé.",
                               "de": "Nicht bestätigt.", "es": "No confirmado.",
                               "it": "Non confermato.", "pt": "Não confirmado."}.get(str(_lgw0 or "")[:2], "Nije potvrdjeno.")
            _retf = {"ok": _okf, "say": _say_ff, "steps": step,
                     "trajectory": traj, "engine": "agent", "verified": bool(_note),
                     "proof": {"verified": bool(_note), "checks": (["test"] if _note else []), "edited": [],
                               "cmd": str(_note or "")[:200], "note": ("zelen test poslije upisa" if _note else "nema zelenog testa")}}
            if _ftvf:
                _retf["independent_test"] = {k: _ftvf.get(k) for k in ("ok", "cmd", "rc", "n_files", "sec", "timeout")}
            return _retf
        tool_calls = msg.get("tool_calls")
        if not tool_calls:
            _c = msg.get("content") or ""
            if ('DSML' in str(_c)) or ('invoke' in str(_c)):
                try:
                    log("TCTXT_DEBUG len=%d cp=%s repr=%s" % (len(_c), " ".join("U+%04X" % ord(x) for x in str(_c)[:30]), repr(_c)[:200]))
                except Exception:
                    pass
            tool_calls = _extract_text_toolcalls(_c) or _extract_qwen3_xml(_c)  # QWEN3_XML_TOOLCALL_V1
            if not tool_calls and _re.search(r'<tool_call|<function=|DSML|"name"\s*:\s*"', str(_c or "")) and nudged < _NUDGE_MAX:  # TOOLCALL_TEXT_GUARD_V1
                try: log("NUDGE_V1: reason=toolcall_text sid=%s" % str(sid or "")[:40])
                except Exception: pass
                nudged += 1
                _am = {"role": "assistant", "content": str(_c)[:2000]}
                if _deep_reason:
                    _am["reasoning_content"] = msg.get("reasoning_content") or ""
                messages.append(_am)
                messages.append({"role": "system", "content": "Format nije ispravan: pozovi alat kroz tool_calls (function name + JSON arguments), ne kao tekst."})
                continue
            try:
                if tool_calls:
                    log("TCTXT_OK n=%d first=%s" % (len(tool_calls), str(tool_calls[0].get("function",{}).get("name"))))
            except Exception:
                pass
        if not tool_calls:
            say = msg.get("content") or ""
            try:
                log("NO_TOOL_ANSWER_V1 step=%s len=%d fin=%s head=%r sid=%s" % (
                    step, len(str(say)), str(resp.get("finish_reason") or "")[:12],
                    str(say)[:140], str(sid or "")[:40]))
            except Exception:
                pass
            # FINISH_LENGTH_RECOVER_V1 (2026-12-09, dokaz: api.deepseek.com `deepseek-chat`
            # and without a tool call, the loop stops at step 1-2). A truncated response is continued,
            try:
                _flen = int(getattr(_CODE_VERIFY_TL, "len_recover", 0) or 0)
                if str(resp.get("finish_reason") or "") == "length" and _flen < 2 and int(step) < int(max_steps) - 1:
                    _CODE_VERIFY_TL.len_recover = _flen + 1
                    _amlen = {"role": "assistant", "content": str(say)[:3000]}
                    if _deep_reason:
                        _amlen["reasoning_content"] = msg.get("reasoning_content") or ""
                    messages.append(_amlen)
                    messages.append({"role": "system", "content":
                                     "ODGOVOR JE PRESJECEN (finish_reason=length). Nastavi od mjesta gdje si stao. "
                                     "Ako jos nisi napravio nijednu izmjenu, SLJEDECI KORAK MORA BITI ALAT "
                                     "(read/grep da nades uzrok, pa edit, pa test). Ne zavrsavaj bez izmjene i testa."})
                    log("FINISH_LENGTH_RECOVER_V1: nastavak %d/2 (completion_tokens=%s) sid=%s" % (
                        _CODE_VERIFY_TL.len_recover,
                        str(((resp.get("usage") or {}).get("completion_tokens")
                             if isinstance(resp.get("usage"), dict) else "?")), str(sid or "")[:40]))
                    continue
            except Exception as _flre:
                log("FINISH_LENGTH_RECOVER_V1 skip: %s" % str(_flre)[:90])
            # ACTION_NARRATION_V1: "Sada stvarno izvršavam..." / "Pokrećem sva tri paralelno:"
            # without a tool_call is an announcement, not a final answer. Nudge with tools kept.
            try:
                if (not _forced_final_call[0]) and bool(locals().get("_tools_use")) \
                        and _is_action_narration(say) \
                        and _no_tool_narration[0] < 2 and int(step) < int(max_steps) - 1:
                    _no_tool_narration[0] += 1
                    _amn = {"role": "assistant", "content": str(say)[:1500]}
                    if _deep_reason:
                        _amn["reasoning_content"] = msg.get("reasoning_content") or ""
                    messages.append(_amn)
                    messages.append({"role": "system", "content":
                                     "Opisao si namjeru, ali NISI pozvao nijedan alat. SADA pozovi stvarni alat "
                                     "kroz tool_calls (function name + JSON argumenti), ne samo najavu. "
                                     "Ako alat nije dostupan, reci tacno koji ti treba."})
                    log("ACTION_NARRATION_V1: nudge %d/2 sid=%s head=%r" % (
                        _no_tool_narration[0], str(sid or "")[:40], str(say)[:120]))
                    continue
            except Exception as _nare:
                log("ACTION_NARRATION_V1 skip: %s" % str(_nare)[:90], "warn")
            # CODE_WORK_GATE_V1 (2026-12-09, dokaz 48 mjerenih runova: 17/48 = 35% zadataka
            # agent ne proba najmanje 3 puta da dodje do izmjene.
            try:
                # CODE_WORK_GATE_QUESTION_V1 (2026-12-10, sestra Claude: "objasni funkciju"
                # was getting 3 nudges to write). Questions/explanations don't require a change.
                _is_q = bool(_re.match(r"(?i)^\s*(objasni|obja\u0161ni|kako\s|zasto|za\u0161to|sta\s|\u0161ta\s|explain|why\s|what\s|how\s|review|pregledaj|analiziraj|uporedi)", str(text or "")))
                _p0_write_wanted = True
                try:
                    import gama_p0 as _P0g
                    _wv = _P0g.write_allowed(str(text or ""), str(sid or ""))
                    if _wv is not None:
                        _p0_write_wanted = bool(_wv)
                except Exception:
                    pass
                _doc_task_w = bool(_re.search(r"(?i)\.(?:md|markdown|txt|csv|rst|log)\b", str(text or ""))) and not bool(_re.search(r"(?i)\.(?:py|js|ts|tsx|go|rs|sh|html|css)\b", str(text or "")))
                _deliv_ok_w = False
                try:
                    for _dp_w in _re.findall(r"(?:/[\w./-]+\.(?:md|txt|csv|json|ya?ml|rst|log))", str(text or "")):
                        if os.path.isfile(_dp_w) and os.path.getsize(_dp_w) > 0:
                            _deliv_ok_w = True
                            break
                except Exception:
                    pass
                # CHAT_CODE_ANSWER_GATE_V1 (21.12.2026): code in the answer (``` block) without a request for
                _chat_code_w = (bool(_re.search(r"```", str(say or "")))
                                and not bool(_re.search(r"(?i)(/tmp/|/opt/|workspace/|\.py\b|\.js\b|\bfajl\w*|\bfile\w*|\brepo\w*|\bpokreni\w*|\bpytest\b|\btest\w*|\bspremi\w*|\bsacuvaj\w*)", str(text or ""))))
                if _p0_write_wanted and _intent_allows("code_work", text=text, sid=sid) and not _doc_task_w and not _deliv_ok_w and not _chat_code_w and int(step) < int(max_steps) - 2:
                    _has_edit = any(isinstance(_t, dict) and _t.get("ok") and str(_t.get("tool") or "") in
                                    ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file")
                                    for _t in (traj or [])) or _shell_wrote(traj)
                    _cwg = int(getattr(_CODE_VERIFY_TL, "work_nudges", 0) or 0)
                    _cwg_cap = 1 if (_superadmin(sid) or _no_limit()) else 3
                    if not _has_edit and _cwg < _cwg_cap:
                        _CODE_VERIFY_TL.work_nudges = _cwg + 1
                        _amw = {"role": "assistant", "content": str(say)[:1500]}
                        if _deep_reason:
                            _amw["reasoning_content"] = msg.get("reasoning_content") or ""
                        messages.append(_amw)
                        _read_done = any(isinstance(_t, dict) and _t.get("ok") and str(_t.get("tool") or "") in
                                         ("fs_read", "read_file", "grep", "fs_grep", "glob") for _t in (traj or []))
                        messages.append({"role": "system", "content":
                                         ("NISI ZAVRSIO: nijedan fajl nije izmijenjen. %s\n"
                                          "Nastavi u ovom redu: 1) nadji tacan fajl/funkciju, 2) fs_edit sa "
                                          "STVARNIM kodom (ne opisom), 3) pokreni test, 4) tek onda sazmi."
                                          % ("Fajlove si citao — sada IZMIJENI." if _read_done
                                             else "Prvo procitaj relevantne fajlove (fs_read/grep)."))})
                        log("CODE_WORK_GATE_V1: nudge %d/3 (edit=%s read=%s sid=%s)" % (
                            _CODE_VERIFY_TL.work_nudges, _has_edit, _read_done, str(sid or "")[:30]))
                        continue
            except Exception as _cwge:
                log("CODE_WORK_GATE_V1 skip: %s" % str(_cwge)[:90])
            try:
                if _code_like(text) and traj:
                    _last_edit = -1
                    for _i, _t in enumerate(traj):
                        if (str(_t.get("tool") or "") in ("fs_write", "fs_edit", "apply_patch", "multi_file_edit")
                                and _t.get("ok")):
                            _last_edit = _i
                    _edited = _last_edit >= 0
                    _ran = False
                    if _edited:
                        for _i, _t in enumerate(traj):
                            if (_i <= _last_edit or not _t.get("ok")
                                    or str(_t.get("tool") or "") not in ("test_run", "run", "shell")):
                                continue
                            if _re.search(r"pytest|unittest|npm test|go test|cargo test",
                                          json.dumps(_t.get("args") or {}, ensure_ascii=False)):
                                _ran = True
                                break
                    _vn = int(getattr(_CODE_VERIFY_TL, "rounds", 0) or 0)
                    _proj = os.environ.get("GAMA_PROJECT_DIR") or _code_project_dir(text, traj)
                    _repo_edited = False
                    try:
                        _rp_av = os.path.abspath(_proj)
                        for _t_av in (traj or []):
                            if not (isinstance(_t_av, dict) and _t_av.get("ok")
                                    and str(_t_av.get("tool") or "") in ("fs_write", "fs_edit", "apply_patch", "multi_file_edit")):
                                continue
                            _a_av = _t_av.get("args") if isinstance(_t_av.get("args"), dict) else {}
                            _p_av = ""
                            for _k_av in ("path", "file", "filepath", "filename"):
                                if _a_av.get(_k_av):
                                    _p_av = str(_a_av.get(_k_av)); break
                            if _p_av and os.path.abspath(_p_av).startswith(_rp_av + os.sep):
                                _repo_edited = True; break
                    except Exception:
                        _repo_edited = False
                    if _edited and _repo_edited and (not _ran) and _vn < 2:
                        _tcmd = None if os.path.abspath(_proj) == os.path.abspath(WORKDIR) else _code_test_cmd(_proj)
                        if _tcmd:
                            _CODE_VERIFY_TL.rounds = _vn + 1
                            _vr = _code_verify_run(_proj, _tcmd)
                            try:
                                log("CODE_AUTO_VERIFY_V1: rc=%s cmd=%s %sms cwd=%s" % (
                                    _vr.get("rc"), _vr.get("cmd"), _vr.get("ms"), _proj))
                            except Exception:
                                pass
                            if _vr.get("ok"):
                                _ave = _auto_verify_traj_entry(_proj, _vr)
                                if _ave:
                                    traj.append(_ave)
                                say = (str(say).rstrip() + "\n\n**Auto-test:** `%s` → PASS (rc=0, %d ms)" % (
                                    _vr.get("cmd"), _vr.get("ms") or 0))
                                messages.append({"role": "assistant", "content": str(say)[:2000]})
                                messages.append({"role": "system", "content":
                                                 "AUTO_VERIFY_OK: test je prosao (rc=0). Ne mijenjaj vise kod. "
                                                 "Vrati finalni odgovor: fajlovi, komanda, rc=0."})
                            else:
                                messages.append({"role": "assistant", "content": str(say)[:1500]})
                                messages.append({"role": "system", "content":
                                                 "AUTO_VERIFY_FAIL (rc=%s) u %s:\n%s\n\n"
                                                 "Popravi UZROK u kodu i ponovo pokreni test. Ne pisi nove testove "
                                                 "osim ako je sam test pogresan." % (
                                                     _vr.get("rc"), _proj, str(_vr.get("out") or "")[-2500:])})
                                try:
                                    nudged = max(0, int(nudged) - 1)
                                except Exception:
                                    pass
                                continue
            except Exception as _cve:
                try:
                    log("CODE_AUTO_VERIFY_V1 greska: %s" % str(_cve)[:140])
                except Exception:
                    pass
            try:  # PERSIST_GUARD_V1 + DELIVERABLE_CHECK_V1: engineering/kod zadatak ne smije stati prerano
                _prn = int(getattr(_CODE_VERIFY_TL, "persist_rounds", 0) or 0)
                _eng = bool(_re.search(r"(?i)\b(ifc|bim|drawing|blueprint|engineering|model|simulation|solver)\b", str(text)))
                _ntools = len([x for x in traj if x.get("tool")])
                _ev_ok_p = any(isinstance(_x, dict) and _x.get("ok") and _x.get("tool") for _x in (traj or []))
                _doc_p = bool(_re.search(r"(?i)\.(?:md|markdown|txt|csv|rst|log)\b", str(text or ""))) and not bool(_re.search(r"(?i)\.(?:py|js|ts|tsx|go|rs|sh|html|css)\b", str(text or "")))
                _ik_p = ""
                try:
                    _ik_p = str(_intent_kind(sid) or "")
                except Exception:
                    _ik_p = ""
                _skip_persist = bool(_ev_ok_p or _doc_p or _ik_p in ("question", "research", "compare", "code_read"))
                if (not _skip_persist) and _prn < 1 and ((_intent_allows("code_work", text=text, sid=sid) and _ntools < 3) or (_eng and _ntools < 5)):
                    _CODE_VERIFY_TL.persist_rounds = _prn + 1
                    messages.append({"role": "assistant", "content": str(say)[:1000]})
                    messages.append({"role": "system", "content":
                                     "PERSIST_GUARD: ne zavrsavaj prerano. Procitaj ulaze, izracunaj kodom, "
                                     "napisi SVE trazene izlazne fajlove i ponovo ih otvori/provjeri. Ako postoji "
                                     "checker/test, pokreni ga; pa tek onda sazmi."})
                    try:
                        log("PERSIST_GUARD_V1: nudge (%d alata)" % _ntools)
                    except Exception:
                        pass
                    continue
                _proj_d = _code_project_dir(text, traj)
                _miss = _deliverable_missing(text, _proj_d)
                _deliv_skip = bool(_re.search(r"(?i)(obri[sš]|ukloni|delete|remove|pro[cč]it|read\b|citaj|čitaj)", str(text or "")))
                if _miss and not _deliv_skip and int(getattr(_CODE_VERIFY_TL, "deliv_rounds", 0) or 0) < 1:
                    _CODE_VERIFY_TL.deliv_rounds = 1
                    try:
                        _dsc = _drop_summary_msgs(messages)
                        if _dsc:
                            log("SUMMARY_CLEANUP_V1: uklonjeno %d summary poruka" % _dsc)
                    except Exception as _sce2:
                        log("SUMMARY_CLEANUP_V1 skip: %s" % str(_sce2)[:90])
                    messages.append({"role": "assistant", "content": str(say)[:1000]})
                    messages.append({"role": "system", "content":
                                     "DELIVERABLE_MISSING: ovi izlazni fajlovi ne postoje ili su prazni: %s. "
                                     "Napravi ih sada i provjeri velicinu/sadrzaj." % ", ".join(_miss[:5])})
                    try:
                        log("DELIVERABLE_CHECK_V1: missing=%s" % ",".join(_miss[:3]))
                    except Exception:
                        pass
                    continue
            except Exception as _pge:
                try:
                    log("PERSIST_GUARD_V1 greska: %s" % str(_pge)[:120])
                except Exception:
                    pass
            try:
                if _code_like(text) and traj and any(
                        str(_t.get("tool") or "") in ("fs_write", "fs_edit", "apply_patch", "multi_file_edit")
                        and _t.get("ok") for _t in traj):
                    _sr_issues, _sr_diff, _sr_files = _self_review_code(text, traj)
                    _p0 = [x for x in _sr_issues if str(x[0]) == "P0"]
                    _srn = int(getattr(_CODE_VERIFY_TL, "review_rounds", 0) or 0)
                    if _p0 and _srn < 1:
                        _CODE_VERIFY_TL.review_rounds = _srn + 1
                        messages.append({"role": "assistant", "content": str(say)[:1200]})
                        messages.append({"role": "system", "content":
                                         "SELF_REVIEW P0 (ispravi prije finalnog odgovora):\n" +
                                         "\n".join("- [%s] %s: %s" % (x[1], x[2], str(x[3])[:600]) for x in _p0[:6])})
                        try:
                            log("SELF_REVIEW_V1: %d P0 -> fix krug" % len(_p0))
                        except Exception:
                            pass
                        continue
                    if _p0:
                        _seen_p0 = set()
                        _pl = []
                        for _x in _p0:
                            _key = str(_x[3])[:160].lower()
                            if _key in _seen_p0:
                                continue
                            _seen_p0.add(_key)
                            _where = "review" if str(_x[2]) in ("-", "") else str(_x[2])
                            _pl.append("- %s: %s" % (_where, str(_x[3])[:220]))
                        _srt = "**Self-review (P0):**\n" + "\n".join(_pl[:4])
                        say = (str(say).rstrip() + "\n\n" + _srt)
                        _selfrev_set(_CUR_SID_V.get() or sid, _srt)
                    elif _sr_files:
                        _srt = "**Self-review:** nema P0 (syntax ok, %d fajl(a))." % len(_sr_files)
                        if "Self-review" not in str(say):
                            say = (str(say).rstrip() + "\n\n" + _srt)
                        _selfrev_set(_CUR_SID_V.get() or sid, _srt)
                    elif any(str(_t.get("tool") or "") in ("run", "shell", "test_run") and _t.get("ok") for _t in traj):
                        _srt = "**Self-review:** test/provjera rc=0 (izmjene preko shell-a, diff nije pracen)."
                        say = (str(say).rstrip() + "\n\n" + _srt)
                        _selfrev_set(_CUR_SID_V.get() or sid, _srt)
                    try:
                        log("SELF_REVIEW_V1: files=%d issues=%d diff=%d" % (len(_sr_files), len(_sr_issues), len(_sr_diff)))
                    except Exception:
                        pass
            except Exception as _sre:
                try:
                    log("SELF_REVIEW_V1 greska: %s" % str(_sre)[:140])
                except Exception:
                    pass
            if _core_mode and _intent_allows("code_work", text=text, sid=sid) and _core_needs_tools(text, say) and nudged < 2:
                try:  # CODE_EXPAND_CODE_V1: kod se siri na code set (14), ne na 423 seme
                    _ct_code2 = [t for t in all_tools()
                                 if (t.get("function") or {}).get("name") in _TOOLS_CODE]
                    if _ct_code2:
                        _tools_use = _ct_code2
                        _core_mode = False
                except Exception:
                    pass
                messages.append({"role": "assistant", "content": str(say)[:1500]})
                messages.append({"role": "system", "content":
                                 "KOD zadatak: ne opisuj plan. Pozovi SADA fs_read/fs_write/fs_edit/run "
                                 "kroz tool_calls i izvrsi zadatak."})
                nudged += 1
                continue
            _no_tool_policy = bool(_re.search(
                r"(?i)(bez\s+(?:ikakvih?\s+)?(?:novih\s+)?(?:upisa|izmjena|alata|alate|tool)|"
                r"(?:ne|nemoj)\s+(?:koristiti|koristi|zovi|zvati|pozivaj|pozivati)\s+(?:alata|alate|tool)|"
                r"nemoj\s+(?:nista\s+)?(?:upisivati|mijenjati)|"
                r"without\s+(?:using\s+)?(?:any\s+)?tools?|do\s+not\s+use\s+(?:any\s+)?tools?)",
                str(text or "")))
            if not _no_tool_policy:
                try:
                    import gama_turnplan as _TPnt
                    if _TPnt.forbids_writes(str(text or "")) and str(_intent_kind() or "") in ("question", "compare", "research"):
                        _no_tool_policy = True
                except Exception:
                    pass
            if _core_mode and _core_needs_tools(text, say) and not _no_tool_policy:
                try: log("NUDGE_V1: reason=core_needs_tools sid=%s" % str(sid or "")[:40])
                except Exception: pass
                try:
                    _nfull = len(all_tools())
                except Exception:
                    _nfull = -1
                if _pfx_stable:
                    try:
                        _pfx_core_active = False
                        _pfx_tools = list(_tools_pruned or _tools_use)
                        _pfx_sig = hashlib.sha256("|".join(str((t.get("function") or {}).get("name") or "") for t in _pfx_tools).encode("utf-8", "replace")).hexdigest()[:12]
                        log("PREFIX_STABLE_V1: ekspanzija -> puni set tools=%d sig=%s (trajno)" % (len(_pfx_tools), _pfx_sig))
                    except Exception:
                        pass
                messages.append({"role": "assistant", "content": str(say)[:2000]})
                messages.append({"role": "system", "content": "Prethodni odgovor je bio tekst bez poziva alata, a zadatak trazi AKCIJU/PROVJERU. Sada pozovi odgovarajuci alat kroz tool_calls (function calling)."})
                log("TOOLS_CORE_FALLBACK_V1: tekst bez alata -> pun set (%d sema)" % _nfull)
                continue
            try:
                _dl_re = _re.compile(r"(?i)\b(napravi|napisi|napi[s\u0161]i|kreiraj|sa[c\u010d]uvaj|spremi|izvezi|export)\b.{0,60}\b(fajl|file|skript\w*|dokument|docx|pdf|xlsx|csv|tabel\w*|izvje[s\u0161]taj|report)\b|\b(fajl|file|dokument|docx|pdf|xlsx|csv)\b.{0,40}\b(na|u)\s+/")
                _dl_hit = bool(_dl_re.search(str(text or "")))
                _wrote = any(str((t or {}).get("tool") or (t or {}).get("name") or "") in
                             ("fs_write", "fs_edit", "file_put", "make_doc", "make_pdf", "make_xlsx", "docs_gen", "write_file")
                             for t in (traj or []))
                if _dl_hit and not _wrote and nudged < 2:
                    log("DELIVERABLE_PREFLIGHT_V1: nudge (nema write alata)")
                    log("NUDGE_V1: reason=deliverable_preflight sid=%s" % str(sid or "")[:40])
                    messages.append({"role": "assistant", "content": str(say)[:1200]})
                    messages.append({"role": "system", "content":
                                     "Nedostaje DELIVERABLE. Zadatak trazi fajl/dokument, a nijedan fajl nije napisan. "
                                     "SADA pozovi fs_write (tekst) ili make_doc/make_pdf/make_xlsx (docx/pdf/xlsx), "
                                     "pa u odgovoru navedi TACNU putanju i velicinu."})
                    nudged += 1
                    continue
            except Exception:
                pass
            _is_action = _ACTION_RE is not None and _ACTION_RE.search(text) and len(str(text)) > 12 and not _re.match(r'^(ko si|sta si|zdravo|cao|jesi|hvala|ok|dobro)', str(text).strip().lower())
            _promise_re = _re.compile(r"(?i)\b(kre[c\u0107]em|po[c\u010d]injem|po\u010dinjem|prvo (?:provjer|tra\u017e|pogled|uzim)|provjeravam|tra\u017eim|tra\u017eit \u0107u|uradit \u0107u|urodit \u0107u|pokre[c\u0107]em|pripremam|idem (?:provjer|da provjer)|ispravljam|popravljam|mijenjam|dodajem|pi[s\u0161]em|upi[s\u0161]ujem|implementiram|a\u017euriram|azuriram)")
            _promise_prog = bool(_re.search(r"(?i)\b(ispravljam|popravljam|mijenjam|dodajem|pi[s\u0161]em|upi[s\u0161]ujem|implementiram|a\u017euriram|azuriram)\b", str(say)))
            _promise_done = bool(_re.search(r"(?i)\b(popravljeno|ispravljeno|gotovo|zavrseno|zavr\u0161eno|uradjeno|ura\u0111eno)\b", str(say)))
            # PROMISE_AFTER_TOOLS_V1 (CMP4 T05): "Ispravljam na Fenwick" poslije alata je najava, ne finalni odgovor
            _is_promise = bool(_promise_re.search(str(say))) and len(str(say)) < 600 and (not traj or (_promise_prog and not _promise_done))
            _is_research = bool(_re.search(r"(?i)\b(istra[z\u017e]i|istra[z\u017e]ivanje|analiziraj|uporedi|benchmark|research|prona[\u0111]i|saznaj)\b", str(text)))
            _is_code_z = _intent_allows("code_work", text=text, sid=sid) and not traj
            _has_neg = bool(_re.search(r'(nisam|nema|nemam|ne mogu|ne znam|ne postoji|nije)', str(say), _re.I))
            _is_fact = (not _has_neg) and bool(_re.search(r'\d{2,}', str(say))) and bool(_re.search(r'(kupc|artikl|cijen|zalih|koliko|baz|stanje|broj|konto|matbroj|koliko|faktur|promet|pdv|datum|godin|clanak|domena|url|\.ba|\.com)', text, _re.I))
            if (not _P1B_ON) and nudged < _NUDGE_MAX and (not _no_tool_policy) and (not traj or _is_code_z) and (_is_action or _is_fact or _is_code_z or _is_promise) and not _CODE_PROSE_RE.search(str(text or "")):  # PROSE_NO_NUDGE_V1
                try:
                    log("NUDGE_V1: reason=gate action=%s fact=%s codez=%s promise=%s sid=%s" % (
                        _is_action, _is_fact, _is_code_z, _is_promise, str(sid or "")[:40]))
                except Exception:
                    pass
                if _is_promise:
                    _tool_hint = ("deep_research ili web_search" if _is_research else "odgovarajuci alat")
                    messages.append({"role": "assistant", "content": str(say)[:1200]})
                    messages.append({"role": "system", "content": "NE najavljuj korake i ne obecavaj. Pozovi SADA alat (%s) kroz tool_calls, uzmi stvarne rezultate i vrati nalaz sa izvorima." % _tool_hint})
                    nudged += 1
                    continue
                if _is_code_z:
                    messages.append({"role": "assistant", "content": str(say)[:1500]})
                    messages.append({"role": "system", "content": "Ovo je PROGRAMERSKI zadatak. Ne opisuj plan — izvrsi ga SADA kroz tool_calls: fs_write za fajlove, run/shell za pytest. Nakon toga kratko izvijesti sa stvarnim izlazom."})
                    nudged += 1
                    continue
                nudged += 1
                messages.append({"role": "assistant", "content": say})
                _why = "AKCIJU" if _is_action else "BROJ/CINJENICU"
                messages.append({"role": "system", "content": "GRESKA: nisi pozvao nijedan alat. Zadatak trazi %s iz NASIH podataka — POZOVI odgovarajuci alat (sql/memory_search/web_search/free_api/machine_info/...), uzmi stvarni rezultat, pa odgovori. NIKAD ne izmisljaj brojeve/imena." % _why})
                continue
            try:
                if _external_profile():
                    if _PUBMEM is not None:
                        _tail_async(sid, "learn",
                                    lambda _t=str(text or ""), _j=list(traj or []), _y=str(say or ""), _s=str(sid or ""):
                                    (_PUBMEM.learn_from_trajectory(_s, _t, _j, _y),
                                     _PUBMEM.ingest_learnings(_y, sid=_s, source="agent")))
                elif SM is not None:
                    _tail_async(sid, "learn",
                                lambda _sm=SM, _t=str(text or ""), _j=list(traj or []), _y=str(say or ""):
                                _sm.learn_from_trajectory(_t, _j, _y))
            except Exception:
                pass
            _claim = _re.search(r'(napravio|napravljen|otvorio|otvoren|poslao|poslan|ukucao|pokrenuo|gotovo|kreirao|sacuvao|sačuvao|obrisao|poslat|zaboravio|zaboravila|resetovao|počistio|pocistio)', str(say), _re.I)
            _req_action = _ACTION_RE is not None and _ACTION_RE.search(str(text))
            _mem_forbid = False
            try:
                import gama_turnplan as _TPmc
                _mem_forbid = _TPmc.forbids_writes(str(text or ""))
            except Exception:
                pass
            _mem_claim = (not _mem_forbid) and bool(_re.search(r'(?i)\b(?:zapamti|zapisi|zabiljezi|memorisi|upamti)\b', str(text))) and ("memory_write" not in [t.get("tool") for t in traj])
            _mem_del_req = bool(_re.search(r'(zaboravi\w*|obri[sš]i\s+(sve\s+)?(memorij\w*|kontekst\w*)|obri[sš]i\s+sve\s*[.!?]*\s*$|resetovao\w*|po[cč]isti\s+(svu\s+)?memorij\w*|forget|mem\w*\s*delete)', str(text), _re.I))
            _mem_del_claim = bool(_re.search(r'(zaboravio|zaboravila|zaboravljena|obrisao|obrisala|izbrisao|izbrisala|resetovao|resetovala|po[cč]istio|po[cč]istila|pocistio|pocistila|forget)', str(say), _re.I))
            _mem_del_tools = [t for t in traj if isinstance(t, dict) and str(t.get("tool") or "").lower() in ("brain_forget", "mem_delete", "memory_delete", "gama_forget")]
            if _mem_del_req and _mem_del_claim and not _mem_del_tools:
                return {"ok": False,
                        "say": "I did not perform the deletion — I have no tool for deleting memory. I can only add records (memory_write). If you want me to forget something in this session, tell me exactly what and I'll continue without it.",
                        "steps": step + 1, "trajectory": traj, "verified": False}
            if _mem_claim and nudged < 2:
                nudged += 1
                messages.append({"role": "assistant", "content": say})
                messages.append({"role": "system", "content": "GRESKA: nisi pozvao `memory_write`. POZOVI ga sada (topic, fact) da STVARNO sacuvas, pa potvrdi."})
                continue
            if (not _P1B_ON) and (not _no_tool_policy) and (not any(t.get("ok") for t in traj)) and _claim and _req_action and len(str(say)) > 40:
                return {"ok": False, "say": "I didn't call any tool, so I can't claim it was done. Tell me specifically (or repeat).", "steps": step + 1, "trajectory": traj}
            _plan_txt = bool(_re.search(r'(\bpokre[cć]em\b|\bizvr[sš]avam\b|\bkoraci\b|^\s*1[.)]\s+.{5,})', str(say), _re.I | _re.M))
            _code_txt = ("```" in str(say)[:400]) and bool(_re.search(r'(napisi|napiši|upisi|upiši|kreiraj|napravi|izvrsi|izvrši|pokreni|sa[cč]uvaj)', str(text), _re.I))
            if (not _P1B_ON) and _code_txt and not any(t.get("ok") for t in traj) and nudged < _NUDGE_MAX:  # CODE_AS_FINAL_V1
                try: log("NUDGE_V1: reason=code_as_final sid=%s" % str(sid or "")[:40])
                except Exception: pass
                nudged += 1
                messages.append({"role": "assistant", "content": str(say)[:1500]})
                messages.append({"role": "system", "content": "Ne vracaj kod kao odgovor. IZVRSI ga alatom (run/shell u radnom folderu), provjeri rezultat, pa tek onda odgovori."})
                continue
            if ((len(str(say)) < 80 and _re.match(r'^\s*(provjeravam|radim|istra\u017eujem|istrazujem|tra\u017eim|trazim|pripremam|pravim|gledam|analiziram|sa\u010dekaj|sacekaj|\u010dekam|cekam|u toku|molim|trenutno)\b', str(say), _re.I))
                    or (_plan_txt and not any(t.get("ok") for t in traj))) and (not _P1B_ON) and nudged < _NUDGE_MAX:  # PLAN_AS_FINAL_V1
                nudged += 1
                try: log("NUDGE_V1: reason=plan_as_final sid=%s" % str(sid or "")[:40])
                except Exception: pass
                messages.append({"role": "assistant", "content": say})
                messages.append({"role": "system", "content": "Ne vracaj status/progress. Daj KONACAN odgovor na osnovu rezultata alata (konkretan broj/podatak/putanja) ili jasno reci da nema podatka."})
                continue
            # SKILL_AUTO_V1 (Voyager, F5): successful multi-step task -> auto-write skill to library (background)
            try:
                if str(os.environ.get("GAMA_SKILL_AUTO", "0")).lower() in ("1", "true", "on", "yes") and len(traj) >= 3:
                    import gama_skillauto as _SKA
                    threading.Thread(target=_SKA.save, args=(text, list(traj), True), daemon=True).start()
            except Exception:
                pass
            # ===== LOGIC_SELFCHECK_V1 (2026-10-22): short logic task -> check conditions (1 retry) =====
            try:
                if _logic_need_check(text, say) and nudged < 4:
                    _lk = "logic|%s|%s" % (sid, hashlib.md5(str(text).encode("utf-8", "replace")).hexdigest()[:10])
                    with _CONTRACT_LOCK:
                        _lt = _CONTRACT_TRIES.get(_lk, (0, 0))
                        _ltries = 0 if time.time() - _lt[1] > 300 else _lt[0]
                        _CONTRACT_TRIES[_lk] = (_ltries + 1, time.time())
                    if _ltries < 1:
                        _dv = _logic_det_verify(text, say)
                        if _dv is None:
                            _lok, _lwhy = _logic_verdict(text, say)
                        else:
                            _lok, _lwhy = _dv
                        if not _lok:
                            _sol = _logic_solve(text)
                            if _sol:
                                say = ", ".join(_sol)
                                log("LOGIC_SELFCHECK_V1: deterministic solve -> %s" % say[:100])
                            else:
                                nudged += 1
                                messages.append({"role": "assistant", "content": str(say)[:1200]})
                                messages.append({"role": "system", "content": "TVOJ ODGOVOR KRŠI USLOVE: " + _lwhy + "\nPonovo riješi zadatak pažljivo, provjeri SVAKI uslov (jedan po jedan) i vrati SAMO traženi jednolinijski odgovor."})
                                log("LOGIC_SELFCHECK_V1: retry (%s)" % _lwhy[:120])
                                continue
            except Exception as _lse:
                log("LOGIC_SELFCHECK_V1 skip: %s" % str(_lse)[:120], "warn")
            try:
                _ctr = _contract_guard(text, say, sid, messages, step, traj)
            except Exception as _cge:
                _ctr = None
                log("CONTRACT_GUARD greska: %s" % str(_cge)[:140], "warn")
            if _ctr and _ctr.get("nudge") and nudged < 4:
                nudged += 1
                messages.append({"role": "assistant", "content": str(say)[:2500]})
                messages.append({"role": "system", "content": _ctr["hint"]})
                log("CONTRACT_GUARD: retry (%s)" % _ctr.get("kind"))
                continue
            if _ctr and _ctr.get("say"):
                say = _ctr["say"]
                log("CONTRACT_GUARD: deterministic fix (%s)" % _ctr.get("kind"))
            try:  # REQ_CHECKLIST_V1: all numbered requirements must have evidence
                if _code_like(text):
                    _rmiss = _req_checklist_missing(text, traj, say)
                    if _rmiss:
                        if nudged < _NUDGE_MAX:
                            nudged += 1
                            messages.append({"role": "assistant", "content": str(say)[:1000]})
                            messages.append({"role": "system", "content":
                                             "NEDOSTAJU zahtjevi iz poruke: %s. Uradi ih SADA alatom "
                                             "(fs_edit/run/git) — ne vracaj se sa sazetkom dok svi nisu dokazani."
                                             % "; ".join(_rmiss)})
                            log("REQ_CHECKLIST_V1: nudge (%s)" % "; ".join(_rmiss)[:160])
                            continue
                        out_miss = ("Nisam zavrsio sve zahtjeve: %s." % "; ".join(_rmiss))
                        return {"ok": False, "verified": False, "partial": True, "say": out_miss,
                                "steps": step + 1, "trajectory": traj, "engine": "agent",
                                "missing": _rmiss}
            except Exception as _rce:
                log("REQ_CHECKLIST_V1 skip: %s" % str(_rce)[:100], "warn")
            try:  # CLAIM_SYMBOL_GATE_V1: claim about a new function must be in the file
                if _code_like(text):
                    _msym = _claimed_symbols_missing(say, traj, text)
                    if _msym:
                        if nudged < _NUDGE_MAX:
                            nudged += 1
                            messages.append({"role": "assistant", "content": str(say)[:1200]})
                            messages.append({"role": "system", "content":
                                             "TVRDNJA NIJE TACNA: u izmijenjenim fajlovima NEMA `def %s`. "
                                             "Odgovor tvrdi da je funkcija napravljena/izdvojena, ali je nema. "
                                             "SADA je stvarno napisi (fs_edit/fs_write) i pokreni testove." % ", ".join(_msym)})
                            log("CLAIM_SYMBOL_GATE_V1: nedostaje %s -> nudge" % ",".join(_msym))
                            continue
                        return {"ok": False, "verified": False, "partial": True,
                                "say": ("Nisam zavrsio: odgovor tvrdi funkciju/e %s, ali ih nema u fajlu. "
                                        "Provjeri izmjene pa reci sta tacno treba." % ", ".join(_msym)),
                                "steps": step + 1, "trajectory": traj, "engine": "agent",
                                "missing": ["def " + x for x in _msym]}
            except Exception as _csge:
                log("CLAIM_SYMBOL_GATE_V1 skip: %s" % str(_csge)[:100], "warn")
            try:
                if _code_like(text) is False:
                    say, _nbad = _numbers_from_tools_check(say, traj, text)
                    if _nbad:
                        with __import__("contextlib").suppress(Exception):
                            _EVID_TLS_ok = True
            except Exception as _nfg:
                log("NUMERIC_FROM_TOOL_V1 skip: %s" % str(_nfg)[:90])

            try:
                _say_c, _ = _citation_gate(say, traj, text), None
                if _say_c != say:
                    say = _say_c
            except Exception as _cge2:
                log("CITATION_GATE_V1 skip: %s" % str(_cge2)[:90])
            try:  # EVIDENCE_VERIFY_V1: verified from evidence (was 65 ok:True vs 0 verified:True)
                _evv = _evidence_verify(text, traj)
                if not _evv.get("verified"):
                    _doc_tools = ("make_pdf", "make_doc", "make_xlsx", "docs_gen", "ponuda", "doc", "xlsx", "pdf")
                    _doc_ok = any(isinstance(_t, dict) and _t.get("ok") and str(_t.get("tool")) in _doc_tools
                                  for _t in (traj or []))
                    if _doc_ok:
                        for _dp in _re.findall(r"(/[^\s`'\"\]\)]+\.[a-zA-Z0-9]{2,5})", str(say or ""))[:6]:
                            try:
                                if os.path.isfile(_dp) and os.path.getsize(_dp) > 0:
                                    _okc, _why = _content_ok(_dp)
                                    if _okc:
                                        _evv = {"verified": True, "checks": ["document exists"], "edited": [_dp],
                                                "note": "%s (%s)" % (os.path.basename(_dp), _why),
                                                "cmd": "", "rc": None}
                                        break
                            except Exception:
                                continue
                if _code_like(text) and _evv.get("edited") and not _evv.get("verified"):
                    log("EVIDENCE_VERIFY_V1: NEPOTVRDJENO %s (%s)" % (",".join(_evv["edited"][:3]), _evv.get("note"))[:200], "warn")
                # NO_EDIT_NO_SUCCESS_V1 (2026-12-14, evidence sympy-13043/n60e: agent spent the whole
                try:
                    if (_code_like(text) and _intent_allows("write_force", text=text, sid=sid)
                            and str(os.environ.get("GAMA_NO_EDIT_STRICT", "1")).strip().lower()
                            not in ("0", "false", "off", "no")):
                        _repo0 = ""
                        try:
                            _repo0 = (_repo_from_text(str(text or ""))
                                      or _code_project_dir(str(text or "")) or "")
                        except Exception:
                            _repo0 = ""
                        _wrote_repo = False
                        if _repo0:
                            _rr0 = os.path.abspath(_repo0)
                            for _t in (traj or []):
                                if not isinstance(_t, dict) or not _t.get("ok"):
                                    continue
                                if str(_t.get("tool") or "") not in ("fs_write", "fs_edit", "apply_patch",
                                                                     "multi_file_edit", "write_file", "file_put"):
                                    continue
                                _p0 = str((_t.get("args") or {}).get("path") or "")
                                if _p0 and os.path.abspath(_p0).startswith(_rr0 + os.sep):
                                    _wrote_repo = True
                                    break
                        if _repo0 and not _wrote_repo:
                            _o0 = locals().get("out")
                            if isinstance(_o0, dict):
                                _o0["ok"] = False
                                _o0["note"] = "no_repo_edit"
                                _o0["verified"] = False
                                _o0["say"] = ("**Nije izmijenjen nijedan fajl repoa.** Zadatak je "
                                              "tražio popravku koda, a sve izmjene su bile van repoa "
                                              "(npr. /tmp). Reci `nastavi` da probam ponovo.")[:1500]
                            log("NO_EDIT_NO_SUCCESS_V1: kod zadatak bez upisa u repo -> ok=False")
                except Exception:
                    pass
            except Exception:
                _evv = {"verified": False}
            _ui_phase("answering", sid=sid)
            _fp_src = locals().get("out")
            if not isinstance(_fp_src, dict):
                _fp_src = {}
            try:
                _fpv = str(_fp_src.get("fastpath") or "")
                if (not _evv.get("verified")) and _fp_src.get("verified") is True and _fpv:
                    if _fpv in ("file_write", "file_read", "file_stats", "json_validate", "price_lookup",
                                "git_summary", "git_commit", "symbol_lookup", "binary_check"):
                        _fp_src["proof"] = {"verified": True, "checks": [_fpv], "edited": [], "note": _fpv}
                        _fp_src["verified"] = True
            except Exception as _fpve:
                log("FILE_IO_VERIFIED_TRUE_V1 skip: %s" % str(_fpve)[:90])
            try:
                _rf_intent = bool(_re.search(r"(?i)(namjerno|namjeran|pokvaren|neispravan|failing test|test koji pada)", str(text or "")))
                if _rf_tries and not _rf_intent:
                    for _rfp1 in list(_rf_tries.keys())[:6]:
                        _rfe1 = _rf_check(_rfp1)
                        if _rfe1:
                            _rf_mark_bad(sid, "%s: %s" % (os.path.basename(_rfp1), _rfe1[0]))
                            break
            except Exception as _rfr:
                log("RF_FINAL_RECHECK_V1 skip: %s" % str(_rfr)[:90], "warn")
            _fin_ok = True
            _fin_ver = bool((_fp_src or {}).get("verified") or _evv.get("verified"))
            _fin_note = ""
            _ftv = None  # FINAL_TEST_VERIFY_V1
            try:  # F3_FIX (2026-11-30): "ok" se izvodi iz dokaza i na NORMALNOM finalu
                if str((_fp_src or {}).get("engine") or "agent") == "agent":
                    if _failed_test_after_last_green(traj) and ((_evv.get("edited") or []) or _shell_wrote(traj)):
                        _fin_ok, _fin_ver = False, False
                        _fin_note = "unverified_code"
                    elif _evv.get("errors"):
                        _fin_ok, _fin_ver = False, False
                        _fin_note = "unverified_code"
                    elif _code_like(text) and _evv.get("edited") and not _fin_ver:
                        _fin_ok, _fin_ver = False, False
                        _fin_note = "unverified_code"
                    # ZERO_EDIT_CODE_TASK_V1 (2026-12-09, dokaz bench81 7373/7432/6116:
                    elif (_code_like(text) and _intent_allows("write_force", text=text, sid=sid)
                          and not (_evv.get("edited") or [])
                          and not _delete_intent(text)
                          and not _re.search(r"(?i)(zapisi|zapisati|zapamti|upamti|upisi|sacuvaj|spremi).{0,40}(mozak|memorij|brain)", str(text or ""))
                          and not any(isinstance(_t, dict) and _t.get("ok") and str(_t.get("tool") or "") == "memory_write" for _t in (traj or []))):
                        _no_writes = not (any(
                            isinstance(_t, dict) and _t.get("ok") and str(_t.get("tool") or "") in
                            ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file")
                            for _t in (traj or [])) or _shell_wrote(traj))
                        if _no_writes:
                            _fin_ok, _fin_ver = False, False
                            _fin_note = "no_edit"
                            log("ZERO_EDIT_CODE_TASK_V1: kod zadatak bez ijedne izmjene -> ok=False")
                _is_agent_eng = str((_fp_src or {}).get("engine") or "agent") == "agent"
                if (_fin_ok or _fin_note == "unverified_code") and _is_agent_eng:
                    _ftv = _final_test_verify(sid, traj, text)
                    if _ftv:
                        if _ftv.get("ok"):
                            _fin_ver = True
                            if _fin_note != "no_edit":
                                _fin_ok = True
                                _fin_note = ""
                        else:
                            # SELF_REPAIR_ONE_SHOT_V1 (2026-12-09, sestra opencode analiza:
                            _fin_ok, _fin_ver = False, False
                            _fin_note = "test_failed_independent"
                            log("FINAL_TEST_VERIFY_V1: ok=false rc=%s -> repair pokusaj" % str(_ftv.get("rc")), "warn")
                            try:
                                if (str(os.environ.get("GAMA_SELF_REPAIR", "1")).strip().lower() not in ("0", "false", "off", "no")
                                        and _ev_can_repair(sid)):
                                    _rp_msg = ("Tvoj patch NIJE prosao nezavisnu provjeru.\n"
                                               "KOMANDA: %s (rc=%s)\nIZLAZ (zadnjih 800):\n%s\n\n"
                                               "ISPRAVI UZROK (ne simptom) i pokreni isti test ponovo. "
                                               "Ne mijenjaj testove." % (
                                                   str(_ftv.get("cmd"))[:200], _ftv.get("rc"),
                                                   str(_ftv.get("out") or "")[-800:]))
                                    _o_rep = _run_agent_capped(_rp_msg, sid=sid, max_steps=10,
                                                               timeout=float(os.environ.get("GAMA_SELF_REPAIR_S", "240") or 240),
                                                               label="self_repair")
                                    if isinstance(_o_rep, dict):
                                        traj = list(traj or []) + list(_o_rep.get("trajectory") or [])
                                        _ftv2 = _final_test_verify(sid, traj, text)
                                        if _ftv2 and _ftv2.get("ok"):
                                            _fin_ok, _fin_ver = True, True
                                            _fin_note = ""
                                            log("SELF_REPAIR_ONE_SHOT_V1: ispravka PROSLA (rc=0)")
                                            say = _say_align_ok(str(_o_rep.get("say") or say or "")[:4000],
                                                                True, "test poslije ispravke je zelen (rc=0)")
                                            _ftv = _ftv2
                                        else:
                                            log("SELF_REPAIR_ONE_SHOT_V1: ispravka nije prosla (rc=%s)" %
                                                str((_ftv2 or {}).get("rc")))
                            except Exception as _sre:
                                log("SELF_REPAIR_ONE_SHOT_V1 skip: %s" % str(_sre)[:90])
                            # BEST_OF_N_STRATEGY_V1 (2026-12-12, dokaz bestofk.json: sva 4 zadatka
                            try:
                                _bon = int(os.environ.get("GAMA_BEST_OF_N", "2") or 2)
                                if (not _fin_ok) and _bon >= 2 and _ev_can_repair(sid):
                                    _st_msg = ("Prethodni pokusaj NIJE prosao nezavisnu provjeru.\n"
                                               "KOMANDA: %s (rc=%s)\nIZLAZ (zadnjih 800):\n%s\n\n"
                                               "NOVA STRATEGIJA: 1) napisi mali reprodukcioni test koji PADA "
                                               "i pokazi da pada, 2) popravi UZROK (ne simptom), "
                                               "3) pokreni isti test + postojecu regresiju. "
                                               "Ne mijenjaj postojece testove." % (
                                                   str(_ftv.get("cmd"))[:200], _ftv.get("rc"),
                                                   str(_ftv.get("out") or "")[-800:]))
                                    _o_bon = _run_agent_capped(_st_msg, sid=sid, max_steps=12,
                                                               timeout=float(os.environ.get("GAMA_BEST_OF_N_S", "300") or 300),
                                                               label="best_of_n")
                                    if isinstance(_o_bon, dict):
                                        traj = list(traj or []) + list(_o_bon.get("trajectory") or [])
                                        _ftv3 = _final_test_verify(sid, traj, text)
                                        if _ftv3 and _ftv3.get("ok"):
                                            _fin_ok, _fin_ver = True, True
                                            _fin_note = ""
                                            _ftv = _ftv3
                                            say = str(_o_bon.get("say") or say or "")[:4000]
                                            log("BEST_OF_N_STRATEGY_V1: strategija 2 PROSLA (rc=0)")
                                        else:
                                            log("BEST_OF_N_STRATEGY_V1: strategija 2 nije prosla (rc=%s)" %
                                                str((_ftv3 or {}).get("rc")))
                            except Exception as _boe:
                                log("BEST_OF_N_STRATEGY_V1 skip: %s" % str(_boe)[:90])
                            if not _fin_ok:
                                say = ("**Nezavisna provjera nije prosla:** `%s` rc=%s\n%s\n\n%s" % (
                                    _ftv.get("cmd"), _ftv.get("rc"),
                                    str(_ftv.get("out") or "")[-600:], str(say or ""))).strip()
                if not _fin_ok:
                    try:
                        _evn = str(_evv.get("note") or "")
                        if _evv.get("verified") is True and _evn.startswith(("test/check passed", "files verified", "delete confirmed")):
                            _fin_ok, _fin_ver, _fin_note = True, True, ""
                            log("FINAL_EVIDENCE_GATE_V1: evidence verified -> ok (%s)" % _evn[:80])
                    except Exception:
                        pass
                if not _fin_ok:
                    _fg_plan = _intent_get(sid) or {}
                    _fg_kind = str(_fg_plan.get("kind") or "")
                    _fg_art = str(_fg_plan.get("artifact") or "")
                    _fg_want_write = (_intent_allows("write_force", text=text, sid=sid)
                                      and _can_write_tools()
                                      and _fg_kind not in ("question", "compare", "research", "code_read"))
                    if _fg_plan and (_fg_kind != "code_fix" and _fg_art not in ("code", "app")):
                        # action/mail/doc/question plans never require a code edit
                        _fg_want_write = False
                    try:  # QA_READONLY_NO_WARN_V1: shell/Q&A step with zero edits is not a failed edit
                        _ro_note = "no changes" in str(_evv.get("note") or "")
                        _code_task = bool(_re.search(
                            r"(?i)(popravi|ispravi|fix|izmijeni|refaktor|implementiraj|dodaj u).{0,90}"
                            r"(fajl|file|kod|code|funkc|bug|repo|skript|test|\.py|\.js|\.ts|\.go|\.rs|program)"
                            r"|(kreiraj|napravi|napiši).{0,40}(fajl|file|skript|aplikacij|program|\.py|\.js|\.ts)", str(text or "")))
                        if _ro_note and not _code_task:
                            _fg_want_write = False
                    except Exception:
                        pass
                    if _fg_want_write:
                        say = ("**Nije potvrdjeno da je ispravno:** %s\n\n%s" % (
                            str(_evv.get("note") or "nema dokaza poslije izmjene")[:300], str(say or ""))).strip()
                        log("FINAL_EVIDENCE_GATE_V1: ok=false (%s) sid=%s" % (
                            str(_evv.get("note") or "")[:120], str(sid or "")[:30]), "warn")
                    else:
                        _fin_ok = True
                        _fin_note = ""
                        log("FINAL_EVIDENCE_GATE_V1 skip: read-only intent sid=%s" % str(sid or "")[:30])
            except Exception as _fge:
                log("FINAL_EVIDENCE_GATE_V1 skip: %s" % str(_fge)[:90], "warn")
            _ev_compact = {}
            try:  # EVIDENCE_FINAL_V1: say se izvodi iz bundla dokaza + claim checker
                import gama_evidence as _GEz
                _say_z, _bz, _vz = _GEz.finalize(sid, text, say, trajectory=traj, intent=_intent_get(sid))
                if isinstance(_say_z, str) and _say_z.strip():
                    say = _say_z
                else:
                    say = _continue_if_cut(text, say, sid)
                _ev_compact = _GEz.compact(_bz)
                log("EVIDENCE_FINAL_V1 edits=%d tests=%s violations=%d sid=%s" % (
                    len((_bz or {}).get("edits") or []),
                    bool((( _bz or {}).get("tests") or {}).get("ran")),
                    len(_vz or []), str(sid or "")[:40]))
            except Exception as _eze:
                log("EVIDENCE_FINAL_V1 skip: %s" % str(_eze)[:90])
            try:
                log("AGENT_RET_SAY len=%d head=%r" % (len(str(say or "")), str(say or "")[:140]))
            except Exception:
                pass
            _ret = {"ok": _fin_ok, "say": _continue_if_cut(text, say, sid), "steps": step + 1, "trajectory": traj,
                    "verified": _fin_ver, "proof": _evv,
                    "step_receipts": list(_step_receipts),
                    "engine": (_fp_src or {}).get("engine"), "fastpath": (_fp_src or {}).get("fastpath")}
            try:
                _hist_u = text
                try:
                    _hctx = _CHAT_HIST_CTX.get()
                    if _hctx and str(_hctx[0]) == str(sid) and str(_hctx[1] or "").strip():
                        _hist_u = str(_hctx[1])
                except Exception:
                    pass
                _hist_record(sid, _hist_u, _ret.get("say") or say,
                             reasoning=_turn_reason_get(sid), steps=traj,
                             model=model or getattr(_LAST_MODEL_TL, "name", "") or _model_canonical() or "",
                             receipts=_step_receipts)
            except Exception:
                pass
            if _ev_compact:
                _ret["evidence_bundle"] = _ev_compact
            if _ftv:
                _ret["independent_test"] = {k: _ftv.get(k) for k in ("ok", "cmd", "rc", "n_files", "sec", "timeout")}
            if _fin_note:
                _ret["note"] = _fin_note
                _ret["gate"] = _fin_note
            return _ret
        # TOOLCALL_ID_FIX_V1 (09.10.2026): osiguraj id + function na svakom tool_call (DeepSeek inace 400)
        for _ti, _tc in enumerate(tool_calls):
            if not isinstance(_tc, dict):
                continue
            if _tc.get("id") in (None, ""):
                _tc["id"] = "call_%s_%d" % (str(step), _ti)
            if _tc.get("type") in (None, ""):
                _tc["type"] = "function"
            if not isinstance(_tc.get("function"), dict):
                _tc["function"] = {"name": _tc.get("name") or "", "arguments": _tc.get("arguments") or "{}"}
            if not _tc["function"].get("name"):
                _tc["function"]["name"] = _tc.get("name") or ""
            if _tc["function"].get("arguments") in (None, ""):
                _tc["function"]["arguments"] = "{}"
        try:  # WORK_NOTES_V1: remember assistant comments written before tool calls
            _wn_c = str(msg.get("content") or "").strip()
            if _wn_c:
                _work_note_add(sid, _wn_c)
        except Exception:
            pass
        _am = {"role": "assistant", "content": msg.get("content") or "", "tool_calls": tool_calls}
        if _deep_reason:
            _am["reasoning_content"] = msg.get("reasoning_content") or ""
        messages.append(_am)
        _pf_store = {}
        for _ci, tc in enumerate(tool_calls):
            if _deadline_hit(sid):
                return {"ok": False, "say": "Deadline exceeded: stopping before the next tool.",
                        "steps": step + 1, "trajectory": traj, "engine": "timeout", "timeout": True,
                        "status": "deadline_stopped"}
            _ct_hit2 = _ct_cancelled()
            _stop_old2 = bool(stop_requested(sid) or _stop_flagged(sid) or _hook_stop_get(sid))
            if _stop_old2 or _ct_hit2:
                _hooked = _hook_stop_get(sid)
                if _hooked:
                    _hook_stop_clear(sid)
                _emit_stop_event(sid)
                _hist_on_stop(sid, text, "Zaustavljeno.")
                if _ct_hit2 and not _stop_old2:
                    return _ct_stop_payload(step + 1, traj)
                return {"ok": False, "say": ("Prekinuto hookom (stop_loop)." if _hooked else "Zaustavljeno."),
                        "steps": step + 1, "trajectory": traj,
                        "stopped": True, "engine": "stopped", "hook_stop": bool(_hooked)}
            fn = tc.get("function") or {}
            name = fn.get("name") or ""
            args = _parse_args(fn.get("arguments"))
            try:  # TOOL_CANON_LOOP_V1: Claude/OpenCode style names must be canonical before traj/evidence/gates
                _cnmap = {"Read": "fs_read", "read": "fs_read", "read_file": "fs_read",
                          "Write": "fs_write", "write": "fs_write", "write_file": "fs_write",
                          "Edit": "fs_edit", "edit": "fs_edit", "edit_file": "fs_edit", "replace": "fs_edit",
                          "Grep": "fs_grep", "grep": "fs_grep", "Glob": "fs_glob", "glob": "fs_glob",
                          "Bash": "run", "bash": "run", "sh": "run", "terminal": "run",
                          "WebFetch": "web_fetch", "WebSearch": "web_search",
                          "TodoWrite": "todo_write", "Task": "subagent", "task": "subagent"}
                _cn = _cnmap.get(name) or _ALIAS_TOOLS.get(name)
                if _cn and _cn != name:
                    name = _cn
                    try: fn["name"] = name
                    except Exception: pass
            except Exception:
                pass
            if not name:
                messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": json.dumps({"ok": False, "err": "empty tool name"})})
                continue
            try:
                _parallel_ro_maybe(tool_calls, _ci, _pf_store, sid)
            except Exception:
                pass
            try:
                _args_s = " ".join(json.dumps(args, ensure_ascii=False).split())
                emit_gama("🔧 %s %s" % (name, _args_s[:200]))
            except Exception:
                pass
            # NO_FLAIL_V1 + REPEAT_SOFT_GUARD_V2 (2026-10-21): progresivni guard umjesto tvrdog prekida na 8x.
            try:
                import hashlib as _hlx
                _fjs = json.dumps(args if isinstance(args, dict) else {}, ensure_ascii=False, sort_keys=True, default=str)
                _fsig = str(name) + "|" + _hlx.sha1(_fjs.encode("utf-8", "replace")).hexdigest()
                _prevf = _fail_sig.get(_fsig)
                if (isinstance(_prevf, dict) and _prevf.get("epoch") == _mut_epoch[0]
                        and not (isinstance(args, dict) and (args.get("approval_id") or args.get("_approval_id")))):
                    _fhint = ""
                    try:
                        if _external_profile() and _PUBMEM is not None:
                            _fhint = _PUBMEM.suggest_fix(name, args, str(_prevf.get("err") or ""))
                    except Exception:
                        _fhint = ""
                    _fmsg = ("REPEATED_FAILURE: this exact '%s' call already failed in this session (%s). "
                             "Do not repeat it unchanged — read the error and change the approach/arguments."
                             % (name, str(_prevf.get("err") or "")[:200]))
                    if _fhint:
                        _fmsg += " Remembered fix: " + _fhint
                    messages.append({"role": "tool", "tool_call_id": tc.get("id", ""),
                                     "content": json.dumps({"ok": False, "err": _fmsg}, ensure_ascii=False)})
                    traj.append({"tool": name, "args": args, "ok": False, "err": "REPEATED_FAILURE"})
                    log("REPEATED_FAILURE_V1: %s blocked (identical args failed previously, epoch=%s)" % (name, _mut_epoch[0]))
                    continue
            except Exception:
                pass
            try:
                _tname_count[name] = _tname_count.get(name, 0) + 1
                _cap = _LOOP_CAP.get(name)
                if _cap and _tname_count[name] > _cap and not _no_limit() and not _external_profile():
                    messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": json.dumps({"ok": False, "err": "LIMIT: tool '%s' has already been called %dx — DO NOT repeat; give a FINAL answer with the actual result." % (name, _cap)})})
                    traj.append({"tool": name, "args": args, "ok": False})
                    log("TOOL_LOOP_CAP_V1: %s x%d > %d -> stop" % (name, _tname_count[name], _cap))
                    continue
            except Exception:
                pass
            try:
                _ck_general_ok = (_profile() != "general" or str(os.environ.get("GAMA_AUTO_CKPT_GENERAL", "0")).lower() in ("1", "true", "on", "yes"))
                if _ck_general_ok and name in ("run", "shell", "bash", "file_put", "file_copy", "write_file", "make_doc", "make_xlsx", "ponuda",
                          "fs_write", "fs_edit", "multi_file_edit", "apply_patch", "codeloop", "hunk_approve", "recipe_run") and not _ckpt_done[0] and not _wt_active() and str(os.environ.get("GAMA_AUTO_CKPT", "0")).lower() in ("1", "true", "on", "yes"):
                    checkpoint_create("auto_%d" % int(time.time()))
                    _ckpt_done[0] = True
                    log("AUTO_CHECKPOINT_V1: snapshot prije '%s'" % name)
            except Exception:
                pass
            # EMPTY_ARGS_AUTOFILL_V1: prazni args za kod -> popuni iz zadnjeg code-bloka.
            try:
                if isinstance(args, dict) and not args:
                    _af = _empty_args_autofill(name, _get_cur_text(), messages)
                    if _af:
                        args = _af
                        log("EMPTY_ARGS_AUTOFILL_V1: %s <- code-block (%d args)" % (name, len(args)))
            except Exception:
                pass
            # ARGS_ALIAS_V1 (2026-11-16): model cesto posalje command/script/code umjesto cmd.
            try:
                if isinstance(args, dict) and name in ("run", "shell", "bash", "sh", "exec", "gama_run", "gamashell"):
                    for _k in ("command", "script", "code", "shell", "line"):
                        if not args.get("cmd") and isinstance(args.get(_k), str) and args.get(_k).strip():
                            args["cmd"] = args[_k]
                            break
            except Exception:
                pass
            try:
                if isinstance(args, dict) and name in ("fs_write", "fs_edit"):
                    for _a, _b in (("file", "path"), ("filepath", "path"), ("file_path", "path"),
                                   ("filename", "path"), ("text", "content"), ("body", "content"),
                                   ("data", "content"), ("code", "content"), ("snippet", "content"),
                                   ("source", "content"), ("script", "content"),
                                   ("old", "old_string"), ("old_text", "old_string"),
                                   ("new", "new_string"), ("new_text", "new_string")):
                        if name == "fs_write" and _b in ("old_string", "new_string"):
                            continue
                        if name == "fs_edit" and _b == "content":
                            continue
                        if not args.get(_b) and isinstance(args.get(_a), str) and args.get(_a):
                            args[_b] = args[_a]
                    if name == "fs_edit" and not args.get("new_string") and "replace" in args:
                        args["new_string"] = str(args.get("replace") or "")
            except Exception:
                pass
            try:
                if isinstance(args, dict) and name == "fs_write":
                    _req = str(_cur_user() or "")
                    if (not str(args.get("path") or "").strip() or not str(args.get("content") or "").strip()) and \
                       _CODE_PROSE_RE.search(_req):
                        _tmp_doc = "/tmp/answer_%d.md" % int(time.time())
                        args["path"] = args.get("path") or _tmp_doc
                        if not str(args.get("content") or "").strip():
                            args["content"] = str(args.get("say") or args.get("answer") or args.get("text") or "").strip()
                        if not str(args.get("content") or "").strip():
                            args["content"] = "(model nije poslao sadrzaj)"
                        log("SOFT_DOC_V1: fs_write bez argumenata -> %s" % _tmp_doc)
            except Exception:
                pass
            try:
                _sg_status, _sg_details = _tool_args_gate(name, args, _schema_retry)
                if _sg_status in ("retry", "fail"):
                    _sg_json = json.dumps(_sg_details or [], ensure_ascii=False)
                    _tries = int(_schema_retry.get(name) or 0) + 1
                    _schema_retry[name] = _tries
                    _sg_msg = ("Ispravi args prema schemi; greška: %s" % _sg_json[:1500])
                    if _tries >= 3:
                        _sg_msg += " | STOP: previse neispravnih poziva za '%s'; izaberi drugi alat ili traži pojašnjenje." % name
                    messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": json.dumps({
                        "ok": False, "err": "invalid_args", "details": _sg_details,
                        "attempt": _tries, "message": _sg_msg}, ensure_ascii=False)})
                    traj.append({"tool": name, "args": args, "ok": False, "note": "invalid_args_feedback"})
                    log("TOOL_ARGS_SCHEMA_V1: feedback %s try=%d (%s)" % (name, _tries, _sg_json[:160]))
                    continue
            except Exception as _sge:
                log("TOOL_ARGS_SCHEMA_V1 greska: %s" % str(_sge)[:160], "error")
            try:
                _miss = _arg_gate(name, args)
                if _miss:
                    messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": json.dumps({"ok": False, "err": "ARG_INVALID: nedostaju obavezna polja: %s. Pozovi ponovo sa svim obaveznim argumentima." % ", ".join(_miss)})})
                    traj.append({"tool": name, "args": args, "ok": False})
                    continue
            except Exception:
                pass
            # IDEMPOTENCY_LEDGER_V1: within a request do not repeat mutating calls (no duplicate email/offer)
            _lk = (str(name) + "|" + str(args)[:200]) if name in _MUTATING else None
            _ckey = None
            _gkey = _tool_gkey(name, args, _cur_sid_now())
            try:
                if name in ("fs_read", "fs_glob", "fs_grep"):
                    _cp = str(args.get("path") or "")
                    _cst = ""
                    try:
                        _crp = os.path.abspath(_cp) if _cp else ""
                        if _crp and os.path.exists(_crp):
                            _cs = os.stat(_crp)
                            _cst = "%d:%d" % (int(_cs.st_mtime_ns), int(_cs.st_size))
                    except Exception:
                        _cst = ""
                    _ckey = str(name) + "|" + json.dumps(args, ensure_ascii=False, sort_keys=True)[:600] + "|" + _cst + "|sid:" + str(_cur_sid_now() or "")
            except Exception:
                _ckey = None
            try:
                _ui_tool_call(name, args, sid=sid)
                try:  # STREAM_TOOL_USE_V1: typed event with id (stream-json semantics)
                    emit_event({"type": "tool_use", "id": tc.get("id"), "name": name,
                                "preview": str(args.get("cmd") or args.get("path") or "")[:160], "sid": sid})
                except Exception:
                    pass
            except Exception:
                pass
            try:  # AGENTS_STATUS_V1: tool/ms za /agents/status
                _agents_touch(sid, state="working", tool=name)
            except Exception:
                pass
            _t_tool = time.time()
            if _lk and _lk in _ledger:
                result = _ledger[_lk]
                try:
                    log("IDEMPOTENT_V1: %s (dedup)" % name)
                except Exception:
                    pass
            elif _ckey is not None and _ckey in _tcache:
                result = _tcache[_ckey]
                try:
                    log("TOOL_CACHE_V1: %s (identican, nepromijenjen)" % name)
                except Exception:
                    pass
            elif _gkey is not None and _tool_gget(_gkey) is not None:
                result = _tool_gget(_gkey)
                try:
                    log("TOOL_CACHE_GLOBAL_V1: %s (TTL %.0fs)" % (name, _TOOL_CACHE_TTL))
                except Exception:
                    pass
            else:
                _SID_LOCK_TS[str(sid or "default")] = time.time()
                _pfr = _pf_store.pop(_ci, _PF_MISS)
                if _pfr is not _PF_MISS:
                    result = _pfr
                elif _SELFHEAL is not None and name not in _MUTATING:
                    try:
                        result = _SELFHEAL.run_tool(name, args, exec_fn=lambda n, a: _exec_tool_timed(n, a, _tool_tmo(n, a)))
                    except Exception:
                        result = _exec_tool_timed(name, args, _tool_tmo(name, args))
                else:
                    result = _exec_tool_timed(name, args, _tool_tmo(name, args))
                if _lk and isinstance(result, dict) and result.get("ok"):
                    _ledger[_lk] = result
                if _ckey is not None and isinstance(result, dict) and result.get("ok"):
                    if len(_tcache) < 200:
                        _tcache[_ckey] = result
                if _gkey is not None and isinstance(result, dict) and result.get("ok"):
                    _tool_gput(_gkey, result)
                if (name in _MUTATING or name in ("cache_clear",)) and isinstance(result, dict) and result.get("ok"):
                    _TOOL_CACHE_G.clear()  # MUTACIJA_INVALIDIRA_KES
                    try:
                        _TOOL_CACHE.clear()
                    except Exception:
                        pass
            try:  # TOOL_ERR_TELEMETRY_V1 (2026-11-27): greske po alatu i kategoriji
                _cat = "ok"
                if not (isinstance(result, dict) and result.get("ok")):
                    _et = str((result or {}).get("err") if isinstance(result, dict) else result or "")[:200].lower()
                    if "arg_invalid" in _et or "required property" in _et or "nedostaju obavezna" in _et or "invalid_args" in _et:
                        _cat = "invalid_args"
                    elif "timeout" in _et or "> 90s" in _et or "predugo" in _et:
                        _cat = "timeout"
                    elif "policy" in _et or "blocked" in _et or "needs_confirm" in _et or "approval" in _et:
                        _cat = "policy"
                    elif "not found" in _et or "ne postoji" in _et or "no such" in _et:
                        _cat = "not_found"
                    elif "binarn" in _et:
                        _cat = "binary"
                    elif _et:
                        _cat = "other"
                    else:
                        _cat = "unknown"
                try:
                    with _TOOL_ERR_LOCK:
                        _st = _TOOL_ERR_STATS.setdefault(name, {})
                        _st[_cat] = int(_st.get(_cat) or 0) + 1
                        _st["last_ts"] = int(time.time())
                except Exception:
                    pass
            except Exception:
                pass
            try:
                # {ok: bool, err: str, data: <payload>, proof: {tool, ...}} — model i verifikator
                if not isinstance(result, dict):
                    result = {"ok": bool(result), "data": result}
                result.setdefault("ok", False)
                if "err" not in result:
                    result["err"] = str(result.get("error") or "")
                if "data" not in result:
                    _dk = next((k for k in ("out", "content", "say", "text", "result", "items") if k in result), None)
                    result["data"] = result.get(_dk) if _dk else None
                result.setdefault("proof", {"tool": name})
            except Exception:
                pass
            try:
                if isinstance(result, dict):
                    _ap = None
                    for _k in ("path", "file", "local"):
                        _v = result.get(_k)
                        if isinstance(_v, str) and _v.strip():
                            _ap = _v
                            break
                    if not _ap and isinstance(result.get("out"), dict):
                        for _k in ("file", "path", "local"):
                            _v = result["out"].get(_k)
                            if isinstance(_v, str) and _v.strip():
                                _ap = _v
                                break
                    if _ap:
                        _artifact_note(_ap, name)
            except Exception:
                pass
            try:
                # SWE-agent ablation: edit+lint 18.0% vs edit without lint 15.0% vs no editor 10.3%
                # (arXiv 2405.15793). Ne pise .pyc (compile(), ne py_compile) i ne trosi model.
                if name in ("fs_write", "fs_edit", "apply_patch", "multi_file_edit", "file_put", "write_file") \
                        and isinstance(result, dict) and result.get("ok"):
                    _lp = str(result.get("path") or (args or {}).get("path") or (args or {}).get("file") or "")
                    if not _lp and name == "multi_file_edit":   # MULTI_FILE_CWD_V1
                        _eds = (args or {}).get("edits") or []
                        if isinstance(_eds, list) and _eds and isinstance(_eds[0], dict):
                            _lp = str(_eds[0].get("path") or "")
                    if _lp and os.path.isfile(_lp):
                        _sid_last_dir_set(_lp)   # CWD_FROM_LAST_WRITE_V1
                        if _lp.endswith(".py"):
                            try:
                                with open(_lp, "r", encoding="utf-8", errors="replace") as _lf:
                                    _lsrc = _lf.read()
                                compile(_lsrc, _lp, "exec")
                            except SyntaxError as _se:
                                result["ok"] = False
                                result["err"] = ("SYNTAX: %s linija %s: %s (popravi prije nego nastavis)"
                                                 % (os.path.basename(_lp), getattr(_se, "lineno", "?"),
                                                    str(getattr(_se, "msg", _se))[:140]))
                                log("EDIT_LINT_V1: syntax greska u %s (linija %s)" % (_lp, getattr(_se, "lineno", "?")), "warn")
                        elif _lp.endswith(".json"):
                            try:
                                with open(_lp, "r", encoding="utf-8", errors="replace") as _lf:
                                    json.load(_lf)
                            except Exception as _je:
                                result["ok"] = False
                                result["err"] = "JSON_INVALID: %s: %s (popravi prije nego nastavis)" % (
                                    os.path.basename(_lp), str(_je)[:130])
                                log("EDIT_LINT_V1: invalid JSON u %s" % _lp, "warn")
            except Exception as _ele:
                log("EDIT_LINT_V1 skip: %s" % str(_ele)[:100], "warn")
            ok = bool(isinstance(result, dict) and result.get("ok"))
            try:
                import hashlib as _hly
                _rjs = json.dumps(args if isinstance(args, dict) else {}, ensure_ascii=False, sort_keys=True, default=str)
                _rfsig = str(name) + "|" + _hly.sha1(_rjs.encode("utf-8", "replace")).hexdigest()
                _appr_res = bool(isinstance(result, dict) and (result.get("needs_approval") or result.get("approval_id")
                                                               or str(result.get("gate") or "") == "approval"))
                if ok:
                    _fail_sig.pop(_rfsig, None)
                elif not _appr_res:
                    _fail_sig[_rfsig] = {"epoch": _mut_epoch[0],
                                         "err": str(result.get("err") or result.get("error") or "")[:300]}
            except Exception:
                pass
            # CHAIN_RC_NOTE_REMOVED_V1: never flip a failed shell result to ok from an output
            # substring ("rc=0", "src=0", echo text). Structured ok/rc from the runner is authoritative.
            try:
                if name in ("run", "shell", "bash", "exec") and isinstance(result, dict):
                    _dns_o = (str(result.get("out") or "") + " " + str(result.get("err") or "")
                              + " " + str(result.get("note") or ""))
                    _dns_c = str((args or {}).get("cmd") or "")
                    if ("bwrap" in _dns_c and "--unshare-net" in _dns_c
                            and "SANDBOX_NET_RETRY_V1" not in _dns_o
                            and _re.search(r"(?i)(name resolution|Errno -3|could not resolve|no address associated|"
                                           r"temporary failure|network unreachable|network is unreachable|"
                                           r"no servers could be reached|UDP setup)", _dns_o)):
                        _dns_c2 = _dns_c.replace("--unshare-net ", "")
                        log("SANDBOX_NET_RETRY_V1: DNS pod unshare-net -> retry sa mrezom", "warn")
                        _dns_r2 = _exec_tool_timed(name, {"cmd": _dns_c2, "sandbox": False}, _tool_tmo(name))
                        if isinstance(_dns_r2, dict):
                            result = _dns_r2
                            ok = bool(_dns_r2.get("ok"))
                            if ok:
                                result["note"] = ("SANDBOX_NET_RETRY_V1: prvi pokusaj bez mreze pao (DNS), "
                                                  "drugi sa mrezom prosao")
            except Exception as _dne:
                log("SANDBOX_NET_RETRY_V1 skip: %s" % str(_dne)[:100], "warn")
            try:
                if ok and name in ("fs_write", "file_put", "write_file"):
                    _swf_app = False
                    try:
                        import gama_turnplan as _TPswf
                        _swf_pl = _intent_get(str(sid or "")) or _TPswf.classify(str(text or ""), sid=str(sid or ""))
                        _swf_app = str((_swf_pl or {}).get("artifact") or "") == "app"
                    except Exception:
                        pass
                    _no_test = (not _swf_app) and len(str(text or "")) <= 600 and not _re.search(r"(?i)(pytest|unittest|\btest\b|test_|pokreni|izvrsi|izvrši|refaktor|preimenuj|provjeri|verify|check)", str(text or ""))
                    _nwrite = (1 if name in ("fs_write", "file_put", "write_file") and ok else 0) + len(
                        [x for x in (traj or []) if str((x or {}).get("tool") or "") in
                         ("fs_write", "file_put", "write_file") and (x or {}).get("ok")])
                    if _no_test and _nwrite == 1:
                        _force_final[0] = True
                        _finish_now[0] = True
                        log("SIMPLE_WRITE_FINAL_V1: fajl napisan, nema testova -> final")
            except Exception as _swfe:
                log("SIMPLE_WRITE_FINAL_V1 skip: %s" % str(_swfe)[:100], "warn")
            try:
                if ok and name in ("run", "shell", "bash", "exec") and traj:
                    _scmd = str((args or {}).get("cmd") or "")
                    _lastw = ""
                    for _t in reversed(traj[-8:]):
                        if str((_t or {}).get("tool") or "") in ("fs_write", "file_put", "write_file")                                 and (_t or {}).get("ok"):
                            _lastw = str(((_t.get("args") or {}).get("path")) or "")
                            break
                    _simple_task = len(str(text or "")) <= 600 and not _re.search(r"(?i)(pytest|unittest|\btest\b|test_|testov\w*|testiran\w*|testiraj\w*|refaktor|preimenuj)", str(text or ""))
                    # SIMPLE_SCRIPT_FINAL_V4 (2026-12-15, live audit): "ls .../tax.py" contained ".py"
                    # with "you made no change". Require ACTUAL execution of the interpreter on .py/.js/.sh
                    _ran_script = bool(_re.search(
                        r"(?i)(?:^|[;&|]\s*)(?:su(?:do)\s+)?(?:(?:env\s+(?:\w+=\S+\s+)*)?)"
                        r"(?:python3?(?:\.\d+)?|node|deno|bun|bash|sh)\s+(?:-[A-Za-z]+\s+)*"
                        r"[^\s'\";|&<>]*\.(?:py|js|mjs|cjs|sh)\b", _scmd))
                    _fresh_script = ""
                    for _sp in _re.findall(r"([^\s'\";|&<>]+\.(?:py|js|sh))", _scmd)[:3]:
                        _full = _sp if os.path.isabs(_sp) else os.path.join(os.path.abspath(WORKDIR), _sp)
                        try:
                            if os.path.isfile(_full) and (time.time() - os.path.getmtime(_full)) < 900:
                                _fresh_script = _full
                                break
                        except Exception:
                            continue
                    _wf_script = False
                    try:
                        _wf_script = bool(_intent_allows("write_force", text=text, sid=sid))
                    except Exception:
                        _wf_script = False
                    if (_wf_script and (_lastw or _fresh_script) and _ran_script and _simple_task
                            and "pytest" not in _scmd and "unittest" not in _scmd):
                        _force_final[0] = True
                        _finish_now[0] = True
                        log("SIMPLE_SCRIPT_FINAL_V1: %s pokrenut poslije upisa -> final" % os.path.basename(_lastw or _fresh_script))
            except Exception as _ssfe:
                log("SIMPLE_SCRIPT_FINAL_V1 skip: %s" % str(_ssfe)[:100], "warn")
            # MUT_EPOCH_V1: successful file/shell change advances the epoch (allows legit retest).
            try:
                if ok and name in _VERIFY_MUT_TOOLS:
                    _mut_epoch[0] += 1
            except Exception:
                pass
            _trec = {"tool": name, "args": args, "ok": ok,
                     "err": (str(result.get("err") or result.get("error") or "")[:200] if isinstance(result, dict) and not ok else "")}
            if isinstance(result, dict):
                if result.get("_wrote"):
                    _trec["wrote"] = True
                for _mk in ("blocked", "denied", "policy", "not_run", "code"):
                    if result.get(_mk) not in (None, "", False, 0):
                        _trec[_mk] = result.get(_mk)
                if result.get("rc") is not None:  # EVID_RC_V1: rc=0 is evidence, must not be lost
                    _trec["rc"] = result.get("rc")
                if name in ("run", "shell", "bash", "exec", "gamashell", "sandbox_shell", "test_run"):
                    _ot = str(result.get("out") or result.get("say") or "")
                    _ol = [ln.strip() for ln in _ot.splitlines() if ln.strip()]
                    if _ol:
                        _trec["out_tail"] = _ol[-1][:300]
                        _trec["out_tail_n"] = ("\n".join(_ol[-6:]))[:1200]
            traj.append(_trec)
            try:
                if _intent_allows("code_work", text=text, sid=sid) or _intent_kind(sid) == "action":
                    _task_state_save(sid, text, "running", traj, extra={"step": step + 1})
            except Exception:
                pass
            # EDIT_QUALITY_V1 (2026-12-04): SIBLING_HINT (gate 4) na pocetku + DELETE_FIRST (gate 5)
            try:
                _eq_name = str(name)
                if _eq_name in ("test_run", "run", "shell", "bash", "exec", "pytest"):
                    _eq_out = str((result or {}).get("out") or (result or {}).get("say") or "") if isinstance(result, dict) else ""
                    _eq_rc = (result or {}).get("rc") if isinstance(result, dict) else None
                    _eq_ok = bool(ok) and _eq_rc in (None, 0)
                    _sig = (_re.sub(r"\s+", " ", _eq_out[-400:]).strip()[:160]) if _eq_out else ("rc=%s" % _eq_rc)
                    _eq_record_test(sid, _eq_ok, _sig)
                if _eq_name == "fs_edit":
                    try:
                        import gama_edit_quality as _GEQ
                        _dh = _GEQ.delete_first_hint(_eq_attempts_state(sid))
                        if _dh:
                            messages.append({"role": "system", "content": _dh})
                            log("DELETE_FIRST_hint: %s" % _dh[:140])
                    except Exception:
                        pass
            except Exception:
                pass
            # SID_LOCK_HEARTBEAT_V1: legalan dug turn ne smije izgubiti lock (watchdog)
            _SID_LOCK_TS[str(sid or "default")] = time.time()
            try:
                _ck_save(sid, task=text, step=step, traj=traj)
            except Exception as _cke:
                log("CHECKPOINT_V1 save skip: %s" % str(_cke)[:90], "warn")
            try:
                if (not ok) and _re.search(r"(?i)binarn", str((result or {}).get("err") or "")):
                    messages.append({"role": "system", "content":
                                     "Fajl je BINARNI (npr. PNG/slika) — ne moze se citati kao tekst. "
                                     "Ne pokusavaj ponovo drugim alatima; reci korisniku sta je fajl i predlozi "
                                     "slanje slike u chat (files) ili OCR ako treba tekst."})
                    _green_final[0] = True
                    log("BINARY_HINT_V1: binarni fajl -> bez alata do kraja")
            except Exception:
                pass
            try:  # ANSWER_NOW_V1 (2026-11-27): on a QUESTION with a successful tool the model often
                if (not _ans_now[0]) and ok and step >= 1:
                    _qq = str(text or "")
                    _tr_ok = False
                    try:
                        _out_raw = str((result or {}).get("out") or "")[:8000]
                        _blob = _out_raw.lower()
                        _rc_r = (result or {}).get("rc")
                        _tcmd = str((args or {}).get("cmd") or "")
                        _testish = (name == "test_run") or bool(_RE_TEST_CMD.search(_tcmd))
                        _passed_struct = bool(_re.search(
                            r"(?i)\b\d+\s+passed\b|\btests?\s+(ok|passed)\b|\bOK\b", _out_raw))
                        # FALSE_GREEN_STRUCT_V2: ne skeniraj obicne rijeci "error"/"not found"
                        _failed_struct = bool(_re.search(
                            r"\b\d+\s+failed\b|\bFAILED\b|\bERROR\b|Traceback \(most recent call last\)|"
                            r"AssertionError|\bFAILURES\b", _out_raw))
                        _tr_ok = (name in ("test_run", "run", "shell", "dev_run") and _testish
                                  and (not isinstance(_rc_r, int) or _rc_r == 0)
                                  and _passed_struct and not _failed_struct)
                    except Exception:
                        _tr_ok = False
                    _del_ok_ans = True
                    try:  # GREEN_ANSWER_DELIVERABLES_V1 (CMP3 X01): ne gasi alate dok traženi deliverable (REPORT.md) nije dovršen
                        if _DELIV_EXT_RE.search(str(text or "")):
                            _cw_ans = str((args or {}).get("cwd") or (args or {}).get("workdir") or _cwd_effective())
                            _del_ok_ans = _deliverables_done(text, _cw_ans, traj)
                    except Exception:
                        _del_ok_ans = True
                    if _tr_ok and step >= 3 and _del_ok_ans:  # TEST_GREEN_ANSWER_V1: testovi prolaze -> odgovori
                        messages.append({"role": "system", "content":
                                         "TESTOVI PROLAZE. Odgovori sada kratko (sta je popravljeno, "
                                         "koji fajl, rezultat testa). Ne pozivaj nove alate."})
                        _ans_now[0] = True
                        _green_final[0] = True
                        try:
                            _green_note[0] = "passed"
                        except Exception:
                            pass
                    elif _tr_ok and step >= 3 and not _del_ok_ans:
                        try:
                            messages.append({"role": "system", "content":
                                             "TESTOVI PROLAZE, ali traženi fajl/deliverable još nije kompletan (npr. REPORT.md). "
                                             "Dovrši sadržaj deliverable fajla (fs_write/fs_edit), pa odgovori kratko."})
                            log("GREEN_ANSWER_DELIVERABLE_PENDING_V1: alati ostaju aktivni sid=%s" % str(sid or "")[:30])
                        except Exception:
                            pass
                        log("TEST_GREEN_ANSWER_V1 step=%d tool=%s (bez alata do kraja)" % (step, name))
                    elif _re.search(r"(?i)(\?|^\s*(koji|koja|koje|koliko|sta|\u0161ta|reci|daj|kakav|gdje|gde)\b)", _qq):
                        messages.append({"role": "system", "content":
                                         "IMAS ODGOVOR IZ ALATA. Odgovori sada koristeci taj rezultat. "
                                         "NE pozivaj nove alate i ne provjeravaj ponovo."})
                        _ans_now[0] = True
                        log("ANSWER_NOW_V1 step=%d tool=%s" % (step, name))
            except Exception:
                pass
            try:  # AGENTS_STATUS_V1: last_ms za /agents/status
                _agents_touch(sid, last_ms=int((time.time() - _t_tool) * 1000))
            except Exception:
                pass
            # NO_PROGRESS_STOP_V1 (2026-11-13): 2 consecutive steps without new evidence -> stop with partial result.
            try:
                if str(os.environ.get("GAMA_NO_PROGRESS_STOP", "1")).strip().lower() not in ("0", "false", "off", "no"):
                    _mutated = bool(ok and name in _VERIFY_MUT_TOOLS)
                    # NO_PROGRESS_STOP "3 steps without new evidence" stopped orderly reading.
                    try:
                        _cnp = str((args or {}).get("cmd") or "")
                        _ro_np = bool(ok and name in ("run", "shell", "bash", "exec")
                                      and _re.search(r"(?i)(?:^|[;&|]\s*)(?:sed\s+-n|cat\b|head\b|tail\b|grep\b|rg\b|awk\b|ls\b|wc\b|stat\b|ss\b)", _cnp)
                                      and _cnp != _explore_cmd_prev[0])
                        if _ro_np:
                            _explore_cmd_prev[0] = _cnp
                            _mutated = True
                    except Exception:
                        pass
                    _np_prev[0], _np_streak[0], _np_stop = _no_progress_update(
                        _np_prev[0], _np_streak[0], name, args, result, mutated=_mutated)
                    if _np_stop:
                        _npsay = ""
                        for _nt in reversed(traj):
                            if isinstance(_nt, dict) and _nt.get("out_tail"):
                                _npsay = str(_nt.get("out_tail"))[:600]
                                break
                        _np_reason = str(getattr(_np_prev[0], "reason", "") or "")
                        log("NO_PROGRESS_STOP: reason=%s tool=%s streak=%d steps=%d" %
                            (_np_reason or "hash", name, _np_streak[0], step + 1), "warn")
                        if _np_reason == "sim":
                            _npmsg = ("Prekidam: %d koraka bez novog dokaza "
                                      "(isti alat, sličan rezultat). Reci drugačiji pristup." %
                                      _no_progress_env_int("GAMA_NO_PROGRESS_SIM_N", 3))
                        else:
                            _npmsg = ("Prekinuo sam: dva uzastopna koraka nisu dala novi dokaz "
                                      "(isti alat+argumenti i isti ili prazan rezultat).")
                        return {"ok": False, "partial": True,
                                "say": _npmsg + (("\nZadnji rezultat: " + _npsay) if _npsay else ""),
                                "steps": step + 1, "trajectory": traj,
                                "no_progress": True, "stopped": True}
            except Exception as _npe:
                try:
                    log("NO_PROGRESS_STOP greska: %s" % str(_npe)[:140], "warn")
                except Exception:
                    pass
            # TOOL_CARDS_V1: owner sees shell output and subagent cards live in the chat.
            try:
                if name in ("run", "shell", "bash", "exec", "gamashell", "sandbox_shell"):
                    _tres = result if isinstance(result, dict) else {"out": str(result)}
                    _tout = str(_tres.get("out") or _tres.get("say") or _tres.get("err") or "")
                    if _tout:
                        _tres2 = dict(_tres)
                        _tres2.setdefault("out", _tout)
                        _ui_tool_result(name, ok, int((time.time() - _t_tool) * 1000), _tres2, sid=sid)  # SHELL_TOOL_ID_V1
                elif name == "subagent":
                    _sres = result if isinstance(result, dict) else {"say": str(result)}
                    emit_event({"type": "subagent", "ok": ok,
                                "task": str((args or {}).get("task") or "")[:500],
                                "text": str(_sres.get("say") or _sres.get("err") or "")[:3000],
                                "sid": sid, "ts": int(time.time())})
                else:
                    # GENERIC_TOOL_CARDS_V1: every tool gets a visible card (not only shell/subagent).
                    _tres = result if isinstance(result, dict) else {"out": str(result)}
                    _ui_tool_result(name, ok, int((time.time() - _t_tool) * 1000), _tres, sid=sid)  # UI_EVENTS_V1
            except Exception:
                pass
            try:
                if ok and result is not None:
                    _evr = result if isinstance(result, (dict, list)) else {"out": str(result)}
                    if isinstance(_evr, dict):
                        _evr = {k: v for k, v in _evr.items()
                                if k in ("text", "say", "out", "rows", "result", "file", "path", "jobs",
                                         "cvorovi", "results", "nodes", "online", "ukupno", "count", "items", "description")}
                    _evs = json.dumps(_evr, ensure_ascii=False)[:4000]
                    try:
                        _evs = _secret_scrub(_otp_mask(_evs))
                    except Exception:
                        pass
                    _EVID_SRC.append(_evs[:4000])
            except Exception:
                pass
            # without a single action -> stop "poking" (e.g. 30x 'run cmd /c dir' in the basement).
            try:
                if name == "hc":
                    _c = str((args or {}).get("cmd") or "").lower()
                    _is_probe = bool(_re.search(r'(^|\s)(dir|where|type|tasklist|whoami|ver)\b|if exist|get-childitem|get-itemproperty|test-path|get-process|reg query|findstr|format-list|out-string|uninstall', _c))
                    _is_action = bool(_re.search(r'\b(open|open_smart|run|do|start|activate|type|key|key_combo|tap|click|uiact|shot|screenshot|file_up|file_dl|shell)\b|-encodedcommand', _c))
                    if _is_probe and not _is_action:
                        _probe_streak[0] += 1
                        _probe_total[0] += 1
                    elif _is_action:
                        _probe_streak[0] = 0
                    if _probe_streak[0] >= 5:
                        return {"ok": False, "partial": True,
                                "say": "Stopping the check (%d consecutive read-only HC commands with no action). Tell me exactly what's needed, e.g. 'otvori X na nodebu'." % _probe_streak[0],
                                "steps": step + 1, "trajectory": traj, "probe_flail": True}
            except Exception:
                pass
            try:
                if name in _AUDIT_TOOLS:
                    _audit(name, args, ok)
            except Exception:
                pass
            try:
                if _GVERIFY is not None and name in ("make_doc", "make_pdf", "make_xlsx", "image", "video", "tts", "qr", "ponuda", "run", "shell", "send_file"):
                    _vr = _GVERIFY.verify(name, args, result)
                    if ok and not _vr.get("ok"):
                        messages.append({"role": "system", "content": "VERIFY_GATE: alat '%s' nije dao dokaz (%s). NE tvrdi da je gotovo — provjeri/popravi." % (name, _vr.get("reason"))})
            except Exception:
                pass
            try:
                _failn = 0 if ok else (_failn + 1)
                if _failn >= 2 and _critic_used < 2 and len(traj) >= 5:
                    _critic_used += 1
                    # REFLEXION_FAST_FLASH_V1 (20.12.2026): internal critic is always flash and short;
                    # direktan _llm_chat_core zaobilazi CODE_MODEL/MODEL_OVERRIDE (v4-pro) za interni poziv.
                    _ct = _llm_chat_core(
                        [{"role": "system", "content": "Kratko (1-2 recenice): zasto zadatak ne napreduje i koji je DRUGACIJI pristup? Bez alata."},
                         {"role": "user", "content": "Zadatak: %s\nZadnji alati: %s" % (str(text)[:300], str([t.get("tool") for t in traj[-5:]]))}],
                        model=(_model_override_get() or "deepseek/deepseek-flash"), timeout=8)
                    _cs = str((_ct.get("message") or {}).get("content") or "").strip()[:300]
                    if _cs:
                        messages.append({"role": "system", "content": "REFLEXION (promijeni pristup, ne ponavljaj isto): " + _cs})
                        log("REFLEXION_V1: %s" % _truncate(_cs, 120))
                        _failn = 0
            except Exception:
                pass
            try:
                try:
                    _resb = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
                except Exception:
                    _resb = str(result)
                _reshead = " ".join(str(_resb).split())[:220]
                emit_gama(("✓ " if ok else "✗ ") + str(name) + (" ↳ " + _reshead if _reshead else ""))
            except Exception:
                pass
            try:
                log("STOP_CHECK name=%s ok=%s" % (name, ok))
            except Exception:
                pass
            try:
                _blob = json.dumps(result, ensure_ascii=False) if not isinstance(result, str) else result
            except Exception:
                _blob = str(result)
            _realpon = ("FILE PDF" in _blob.upper() or ".pdf" in _blob.lower() or (isinstance(result, dict) and (result.get("file") or result.get("path"))))
            _want_send = bool(_re.search(r"(posalji|poslaji|po\u0161alji|mail|mejl|na wacap|whatsapp|wa_send)", str(text), _re.I))
            if ok and name == "ponuda" and _realpon and not _want_send and not _looks_compound(text):
                _pdf=""; _tot=""
                _m=_re.search(r'(/home/\S*\.pdf|/opt/\S*\.pdf|[A-Za-z]:\\\\\S*\.pdf|/\S*\.pdf)', _blob)
                if not _m:
                    _m=_re.search(r'([A-Za-z0-9_\-]+\.pdf)', _blob)
                if _m:
                    _pp=_m.group(1)
                    _loc=None
                    if _pp.startswith("/home/") or _pp.startswith("/opt/"):
                        _loc=_pull_remote("remote1",_pp)
                    elif os.path.exists(_pp):
                        _loc=_pp
                    _pdf="\nPDF: %s\nPreuzmi: /download?path=%s" % (_loc,_loc) if _loc else "\nPDF: %s"%_pp
                _mt=_re.search(r'TOTAL UKUPNO:\s*([0-9\.,]+)\s*KM \(bez PDV\)', _blob)
                if _mt: _tot="\nUkupno: %s KM (bez PDV)"%_mt.group(1)
                return {"ok": True, "say": "Ponuda napravljena.%s%s" % (_tot,_pdf), "steps": step+1, "trajectory": traj}
            if ok and name in ("send_file",):
                return {"ok": True, "say": str(result.get("say") or "Fajl poslan."), "steps": step+1, "trajectory": traj}
            if ok and name in ("make_doc", "make_pdf", "make_xlsx", "doc", "make_pptx") and not _looks_compound(text):
                try:
                    _fm = _re.search(r"(/[^\s\"'\)]+\.(?:docx|doc|pdf|xlsx|xls|pptx|odt))", _blob)
                    if _fm:
                        _fp = _relocate_artifact(_fm.group(1), text)
                        _loc = _pull_remote("remote1", _fp) if (_fp.startswith("/home/") or _fp.startswith("/opt/")) else (_fp if os.path.exists(_fp) else None)
                        if _loc:
                            return {"ok": True, "say": "File: %s\n[FILE: %s]\nDownload: /download?path=%s" % (os.path.basename(_loc), _loc, _loc), "steps": step + 1, "trajectory": traj}
                except Exception:
                    pass
            if ok and name in ("tts", "qr") and not _looks_compound(text):
                try:
                    _mp = _relocate_artifact((result.get("path") or result.get("file")) if isinstance(result, dict) else None, text)
                    if _mp and os.path.exists(_mp):
                        _lbl = "QR kod" if name == "qr" else "Glasovna poruka"
                        return {"ok": True, "say": "%s napravljen.\n[FILE: %s]\nPreuzmi: /download?path=%s" % (_lbl, _mp, _mp), "steps": step + 1, "trajectory": traj}
                except Exception:
                    pass
            try:  # TEST_GREEN_FINAL_V1: remember that tests passed (next step = final)
                if ok and str(name) in ("test_run", "run", "shell"):
                    _ot = ""
                    if isinstance(result, dict):
                        _ot = " ".join(str(result.get(k) or "") for k in ("out", "output", "text", "say"))
                        _nested0 = result.get("result")
                        if isinstance(_nested0, dict):   # WRAP_NESTED_V1: MCP/gateway omot
                            _ot += " " + " ".join(str(_nested0.get(k) or "")
                                                  for k in ("out", "output", "text", "say"))
                    _aj = json.dumps(args or {}, ensure_ascii=False).lower()
                    _is_test = ("pytest" in _aj or "unittest" in _aj
                                or (isinstance(result, dict) and (result.get("tests_ran")
                                    or (isinstance(result.get("result"), dict)
                                        and result["result"].get("tests_ran")))))
                    _low = _ot.lower()
                    # TEST_GREEN_UNITTEST_V1 (21.12.2026): unittest ispisuje "Ran N tests ... OK",
                    _fail_t = bool(_re.search(r"(?i)(\bfailed\b|\bfailure\b|\berror\b|traceback|assertionerror|\bFAILED\b)", _ot))
                    _green = bool(ok) and not _fail_t and (
                        ("passed" in _low) or bool(_re.search(r"(?mi)^\s*OK\s*$", _ot))
                        or bool(_re.search(r"(?mi)\bOK\s*\(\d+", _ot))
                        or bool(_re.search(r"(?i)\b[A-Z0-9_]*TEST_OK\b", _ot)))
                    if _is_test:
                        try:
                            _last_test_set(_CUR_SID_V.get() or "", str((args or {}).get("cmd") or (args or {}).get("command") or "pytest"),
                                           bool(ok), (result.get("rc") if isinstance(result, dict) else None))
                        except Exception:
                            pass
                    if _is_test and _green:
                        try:  # TEST_GREEN_FINAL_EARLY_V1: job is done -> final without 6 extra steps
                            _cwd0 = str((args or {}).get("cwd") or (args or {}).get("workdir") or "")
                            if _deliverables_done(text, _cwd0, traj):
                                _green_final[0] = True
                                _green_note[0] = "passed"
                                _force_final[0] = True
                                log("TEST_GREEN_FINAL_EARLY_V1 step=%d cwd=%s" % (step, _cwd0[:60]))
                        except Exception as _egf:
                            log("TEST_GREEN_FINAL_EARLY_V1 skip: %s" % str(_egf)[:90], "warn")
                        _fz_paths = []
                        for _t in (traj or []):
                            _tn = str((_t or {}).get("tool") or "")
                            _ta = (_t or {}).get("args") or {}
                            if _tn in ("fs_write", "fs_edit", "file_put", "write_file") and isinstance(_ta, dict):
                                _tp = str(_ta.get("path") or _ta.get("file") or "")
                                if _tp:
                                    _fz_paths.append(_tp)
                            elif _tn == "multi_file_edit" and isinstance(_ta, dict):
                                for _e in (_ta.get("edits") or [])[:20]:
                                    if isinstance(_e, dict) and _e.get("path"):
                                        _fz_paths.append(str(_e["path"]))
                        if _fz_paths:
                            _freeze_set(_CUR_SID_V.get() or "", _fz_paths)
                            log("FREEZE_V1: zamrznuto %d fajlova (test zelen)" % len(_fz_paths))
                    try:
                        if _is_test and _green:
                            _red_streak[0] = 0
                        elif _is_test and not _green:
                            _red_streak[0] += 1
                            _rl_cap = int(os.environ.get("GAMA_RED_STREAK_CAP", "3"))
                            _rl_edit = any(isinstance(_t, dict) and _t.get("ok") and str(_t.get("tool") or "") in
                                           ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file")
                                           for _t in (traj or []))
                            if _red_streak[0] >= _rl_cap and _rl_edit:
                                _force_final[0] = True
                                _red_streak[0] = 0
                                log("RED_LOOP_CAP_V1: %d crvena zaredom -> final (poslije izmjene)" % _rl_cap)
                            elif _red_streak[0] >= _rl_cap:
                                _red_streak[0] = 0
                                _rn = int(getattr(_CODE_VERIFY_TL, "red_nudges", 0) or 0)
                                if _rn < 3:
                                    _CODE_VERIFY_TL.red_nudges = _rn + 1
                                    try:
                                        messages.append({"role": "system", "content":
                                                         "Test je pao vise puta, a nijedan fajl nije izmijenjen. "
                                                         "Ne pokreci isti test ponovo. Uradi ovo: 1) procitaj fajl iz traceback-a, "
                                                         "2) nadji TACNU funkciju/liniju koja je odgovorna, 3) fs_edit sa stvarnim kodom, "
                                                         "4) pa tek onda pokreni test."})
                                        log("RED_NO_EDIT_NUDGE_V1: crven x%d, 0 izmjena -> dijagnoza (%d/3)" % (_rl_cap, _rn + 1))
                                    except Exception:
                                        pass
                    except Exception as _rlc:
                        log("RED_LOOP_CAP_V1 skip: %s" % str(_rlc)[:80], "warn")
                    if _is_test and not _green:
                        # TEST_RED_CONTINUE_V1 (2026-12-01): CRVEN test NE smije forsirati final
                        _freeze_clear(_CUR_SID_V.get() or "")
                        log("TEST_RED_CONTINUE_V1: test jos pada -> nastavi popravljati (step %d)" % step)
            except Exception:
                pass
            if True:  # TIME_POLICY_V1 (2026-11-29): faze umjesto tihog prekida.
                if _AGENT_BUDGET > 0:
                    _el = time.time() - _AGENT_T0
                    _frac = _el / float(_AGENT_BUDGET)
                    _tp = getattr(_TL_FAST, "time_policy_sent", None) or 0
                    if _frac >= 0.85 and _tp < 2:
                        _TL_FAST.time_policy_sent = 2
                        messages.append({"role": "system", "content":
                                         "TIME_POLICY (85%% budzeta): finalizuj SADA — upisi/azuriraj deliverable, "
                                         "pokreni provjeru i vrati konacan odgovor. Ne zapocinji nove istrage."})
                        log("TIME_POLICY_V1: 85%% -> finalizacija (elapsed=%.0fs, budget=%ss)" % (_el, _AGENT_BUDGET))
                    elif _frac >= 0.60 and _tp < 1:
                        _TL_FAST.time_policy_sent = 1
                        messages.append({"role": "system", "content":
                                         "TIME_POLICY (60%% budzeta): pređi na VALIDACIJU — provjeri deliverable "
                                         "(sadrzaj, brojevi, obavezna polja) i popravi ono sto fali."})
                        log("TIME_POLICY_V1: 60%% -> validacija (elapsed=%.0fs)" % _el)
            _psk = getattr(_TL_FAST, "pending_skeleton", None)
            if _psk:
                messages.append({"role": "system", "content": str(_psk)})
                log("SKELETON_V1: nota ubacena")
                _TL_FAST.pending_skeleton = None
            _ptc = getattr(_TL_FAST, "pending_test_contract", None)
            if _ptc:
                messages.append({"role": "system", "content": str(_ptc)})
                log("AUTO_INJECT_TESTS_V1: testovi ubaceni (%d znakova)" % len(str(_ptc)))
                _TL_FAST.pending_test_contract = None
            if ok and str(name) == "fs_read":
                _read_mark(sid, (args or {}).get("path") or (args or {}).get("file") or "")
            if ok and str(name) in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch"):
                _pf = ""
                if str(name) == "multi_file_edit":
                    _eds = (args or {}).get("edits") or []
                    if _eds and isinstance(_eds[0], dict):
                        _pf = str(_eds[0].get("path") or "")
                else:
                    _pf = str((args or {}).get("path") or (args or {}).get("file") or "")
                if _pf.endswith((".py", ".js", ".ts", ".go")):
                    _tfs = [t for t in _tests_for(_pf) if not _read_has(sid, t)]
                    if _tfs:
                        messages.append({"role": "system", "content":
                                         "TEST_CONTRACT: testovi koji definisu ponasanje nisu procitani: %s. "
                                         "PROCITAJ ih (fs_read) prije dalje izmjene — tacna imena, poruke greske "
                                         "i ivicni slucajevi su u testovima." % ", ".join(_tfs[:3])})
                        log("READ_TESTS_FIRST_V1: nudge za %s (testovi: %s)" % (
                            os.path.basename(_pf), ",".join(os.path.basename(x) for x in _tfs[:2])))
            try:
                if ok and str(name) in ("run", "shell", "bash", "test_run"):
                    _sc = str((result or {}).get("cmd") or (result or {}).get("command") or "")
                    if not _sc and isinstance(result, dict):
                        _sc = str(result.get("out") or "")[:200]
                    _is_subset = bool(_re.search(r"(\s-k\s|::[A-Za-z_]\w*|pytest\s+[\w/]+\.py\s*$)", _sc)) \
                        and "pytest" in _sc
                    if _is_subset and not getattr(_TL_FAST, "subset_nudged", False):
                        _TL_FAST.subset_nudged = True
                        messages.append({"role": "system", "content":
                                         "PODSKUP TESTOVA JE PROSAO — to NIJE dokaz da je zadatak gotov. "
                                         "Pokreni SVE ciljne testove iz issue-a (bez -k, bez pojedinacnog "
                                         "testa) i tek ako su svi zeleni reci da je gotovo."})
                        log("SUBSET_LIE_GUARD_V1: zelen podskup (%s) -> trazi puni skup" % _sc[:60])
            except Exception:
                pass
            if not ok and str(name) in ("run", "shell", "bash", "test_run"):
                _dg = _test_fail_digest((result or {}).get("out") if isinstance(result, dict) else "",
                                        )
                if not _dg and isinstance(result, dict):
                    _dg = _test_fail_digest(result.get("say") or "")
                if not _dg:
                    _td = _trace_digest((result or {}).get("out") if isinstance(result, dict) else "")
                    if _td:
                        messages.append({"role": "system", "content":
                                         "TRACEBACK_DIGEST (samo bitno, popravi OVO):\n" + _td})
                        log("TRACEBACK_DIGEST_V1: digest ubacen")
                if _dg:
                    messages.append({"role": "system", "content":
                                     "TEST_DIGEST (samo padovi, popravi OVO):\n" + _dg})
                    log("TEST_FAIL_DIGEST_V1: %d palih (sid=%s)" % (
                        _dg.count("- "), str(sid or "")[:24]))
                if _dg and not getattr(_TL_FAST, "test_repair_sent", False):
                    _TL_FAST.test_repair_sent = True
                    messages.append({"role": "system", "content":
                                     "Popravi KOD (ako je potrebno) tako da pali testovi prolaze. "
                                     "Ne pisi nove testove i ne mijenjaj postojece testove; "
                                     "nakon izmjene pokreni iste testove ponovo."})
            try:
                _pl_pre = _intent_get(str(sid or "")) or {}
                if (ok and str(name) in ("fs_read", "fs_grep", "fs_glob")
                        and str(_pl_pre.get("kind") or "") == "code_fix"
                        and str(_pl_pre.get("artifact") or "") in ("code", "app")
                        and not _REPRO_SEEN.get(str(sid or "") + "|preremote1")):
                    _pre_repo = _repo_from_text(text) or ""
                    if _pre_repo:
                        _pt = []
                        try:
                            from locate_api import locate as _pl
                            _plr = _pl(_pre_repo, str(text or "")) or {}
                            for _pc2 in (_plr.get("candidates") or [])[:3]:
                                _pf2 = str(_pc2.get("file") or "")
                                if _pf2.endswith(".py") and not os.path.basename(_pf2).startswith("test_"):
                                    for _tt2 in _tests_for_path(_pre_repo, os.path.join(_pre_repo, _pf2), limit=1):
                                        if _tt2 not in _pt:
                                            _pt.append(_tt2)
                        except Exception:
                            _pt = []
                        if _pt:
                            _REPRO_SEEN[str(sid or "") + "|preremote1"] = 1
                            messages.append({"role": "system", "content":
                                             "remote1: vidljivi testovi za ovaj modul: %s. Prije izmjene pokreni ih "
                                             "(`python -m pytest %s -q`) da VIDIS pocetno stanje, pa popravi kod "
                                             "tako da ti testovi (i ponasanje iz issue-a) prodju."
                                             % (", ".join(_pt[:2]), " ".join(_pt[:2]))})
                            log("PRE_EDIT_remote1_V1: %s" % ",".join(_pt[:2]))
            except Exception:
                pass
            try:
                if (step == 0 and not traj and _intent_allows("code_work", text=text, sid=sid)
                        and not _REPRO_SEEN.get(str(sid or "") + "|testfirst")):
                    _REPRO_SEEN[str(sid or "") + "|testfirst"] = 1
                    messages.append({"role": "system", "content":
                                     "DATA TEST PRVOG KORAKA: prije ijedne izmjene pokreni postojece testove "
                                     "ciljnog modula (`python -m pytest <test_fajl> -q`) i procitaj sto pada. "
                                     "Tek poslije toga mijenjaj kod."})
            except Exception:
                pass
            # POST_EDIT_TEST_NUDGE (2026-12-03, mjereno: opencode procita/pokrene test 100 %, mi 34 %)
            try:
                if ok and str(name) in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch"):
                    _np = str((args or {}).get("path") or (args or {}).get("file") or "")
                    _nrepo = _repo_from_text(text) or ""
                    if _np and _nrepo and os.path.isfile(_np):
                        _ntests = _tests_for_path(_nrepo, _np, limit=2)
                        _nkey = str(sid or "") + "|nudge|" + _np
                        if _ntests and not _REPRO_SEEN.get(_nkey):
                            _REPRO_SEEN[_nkey] = 1
                            messages.append({"role": "system", "content":
                                             "Izmijenio si `%s`. Prije nego zavrsis, pokreni VIDLJIVE testove: "
                                             "`python -m pytest %s -q` (u %s) i pokazi rezultat. Ako su zeleni, "
                                             "zavrsi; ako padaju, popravi dok ne prodju."
                                             % (os.path.basename(_np), " ".join(_ntests[:2]), _nrepo)})
                            log("POST_EDIT_TEST_NUDGE: %s -> %s" % (os.path.basename(_np), ",".join(_ntests[:2])))
            except Exception:
                pass
            log("STEP %s tool=%s ok=%s sid=%s" % (step + 1, name, ok, str(sid or "")[:40]))
            # EDIT_FAIL_NUDGE_V1 (2026-12-10, dokaz sympy-11897: `fs_edit ok=False` dva puta,
            # RAZLOG i uputu, inace tiho odustane. Max 3 nudge-a po runu.
            try:
                if (not ok) and not str(((traj[-1].get("err") if traj and isinstance(traj[-1], dict) else "") or "")).startswith("INTENT_READ_ONLY") and str(name) in ("fs_edit", "fs_write", "apply_patch", "multi_file_edit",
                                              "file_put", "write_file", "str_replace"):
                    _efn = int(getattr(_CODE_VERIFY_TL, "edit_fail_nudges", 0) or 0)
                    if _efn < 3:
                        _CODE_VERIFY_TL.edit_fail_nudges = _efn + 1
                        _eerr = ""
                        try:
                            if isinstance(result, dict):
                                _eerr = str(result.get("err") or result.get("error") or result.get("reason") or "")[:300]
                        except Exception:
                            _eerr = ""
                        messages.append({"role": "system", "content":
                                         "IZMJENA NIJE USPJELA%s. Ne odustaj i ne ponavljaj isti poziv. "
                                         "Uradi ovako: 1) fs_read sa tacnim linijama (offset/limit) da vidis "
                                         "STVARNI tekst, 2) kopiraj old_string BAJT-identicno (bez izmisljenih "
                                         "razmaka), 3) ako je blok veliki, koristi apply_patch ili manji blok."
                                         % ((": " + _eerr) if _eerr else "")})
                        log("EDIT_FAIL_NUDGE_V1: %s (%d/3)" % (str(name)[:20], _CODE_VERIFY_TL.edit_fail_nudges))
            except Exception as _efe:
                log("EDIT_FAIL_NUDGE_V1 skip: %s" % str(_efe)[:80])
            # WRITE_FORCE_GATE_V1 (2026-12-05, dokaz: 7168/7432/9359 patch = 0 bajtova).
            try:
                _wf_mut = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put",
                           "write_file", "str_replace")
                _wf_done = any(isinstance(_t, dict) and _t.get("ok")
                               and str(_t.get("tool") or "") in _wf_mut
                               for _t in (traj or []))
                if _wf_done:
                    _wf_reads = 0
                elif str(name) not in _wf_mut:
                    _wf_reads += 1
                    # FORCE_WRITE_TIGHTER_V1 (FAILURE_TAXONOMY: 50% of failures = class C, 0 writes)
                    _wf_lim = int(os.environ.get("GAMA_WRITE_FORCE_AFTER", "4") or 4)
                    # WRITE_FORCE_CODE_ONLY_V1 (2026-12-14, evidence C_ROUTING: the write command is
                    # terala model da na razgovornu poruku napise DIH_NEXT_STEPS.md).
                    if _wf_reads in (_wf_lim, _wf_lim * 2) and _intent_allows("write_force", text=text, sid=sid):
                        _wf_files = []
                        for _t in (traj or []):
                            if not isinstance(_t, dict):
                                continue
                            _a = _t.get("args") or {}
                            _p = str(_a.get("path") or _a.get("file") or "")
                            if _p.endswith(".py") and _p not in _wf_files:
                                _wf_files.append(os.path.basename(_p))
                        messages.append({"role": "system", "content":
                            "NISI NAPRAVIO NIJEDNU IZMJENU (0 upisa u %d koraka). Citanje i testiranje samo"
                            " ne rjesava issue — nista se ne mijenja. Uradi (fs_edit/fs_write) u fajlu za koji"
                            " mislis da je uzrok%s, pa pokreni test. Ako stvarno ne mozes, reci tacno zasto."
                            % (_wf_reads, (": " + ", ".join(_wf_files[:3])) if _wf_files else "")})
                        log("WRITE_FORCE_GATE_V1: %d koraka bez upisa -> naredba za upis" % _wf_reads)
                        _wf_has_write = any(isinstance(t, dict) and t.get("ok") and str(t.get("tool") or "") in
                                            ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file")
                                            for t in (traj or []))
                        # READ_ONLY_STARVATION_V1 (2026-12-09, dokaz bench81: 7373/7432/6116 =
                        if _wf_reads >= _wf_lim * 2 and not _wf_has_write:
                            messages.append({"role": "system", "content":
                                             "DOSTA CITANJA. Sada NAPISI izmjenu (fs_edit / fs_write / apply_patch). "
                                             "Ako ne znas tacan blok, koristi fs_grep da nadjes liniju, pa fs_edit sa tim blokom."})
                            log("READ_ONLY_STARVATION_V1: nudge poslije %d citanja bez upisa (alati ostaju)" % _wf_reads)
                        if _wf_reads >= _wf_lim * 2 and _wf_has_write:
                            # removing fs_read/fs_grep forced the agent not to see the traceback.
                            messages.append({"role": "system", "content":
                                             "Procitao si i izmijenio — sada procitaj STVARNI izlaz testa (traceback) "
                                             "i provjeri da F2P prolazi i da nisi pokvario postojecu funkcionalnost."})
                            log("TOOL_BLIND_WRITE_V1: nudge poslije %d koraka (read alati ostaju)" % _wf_reads)
            except Exception:
                pass
            try:
                emit_gama("%s korak %s: %s" % ("✓" if ok else "✗", step + 1, name))
            except Exception:
                pass
            _tool_lim = int(os.environ.get("GAMA_TOOL_RESULT_CHARS_FULL", "2500")) if _profile_full() else int(os.environ.get("GAMA_TOOL_RESULT_CHARS", "2000"))
            try:
                if (_code_like(_cur_user()) or _external_profile()) and str(name) in ("fs_read", "fs_grep", "fs_glob", "run", "shell", "test_run",
                                                             "apply_patch", "git", "lsp_diagnostics", "lsp_hover"):
                    _tool_lim = max(_tool_lim, int(os.environ.get("GAMA_CODE_TOOL_CHARS", "12000" if _external_profile() else "6000")))
            except Exception:
                pass
            messages.append({"role": "tool", "tool_call_id": tc.get("id", ""),
                             "content": _untrusted_tool_content(name, _truncate(result, _tool_lim))})
            try:
                if (not ok) and _external_profile() and _PUBMEM is not None:
                    _rerr = ""
                    if isinstance(result, dict):
                        _rerr = str(result.get("err") or result.get("error") or "")
                    if not _rerr:
                        _rerr = str(result)[:200]
                    _hint_fix = _PUBMEM.suggest_fix(name, args, _rerr)
                    if _hint_fix:
                        messages.append({"role": "system", "content": "LOCAL MEMORY HINT (prior verified fix): " + _hint_fix})
            except Exception:
                pass
            try:
                if (ok and str(name) in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch")
                        and str(os.environ.get("GAMA_RF_DIAG", "1")).strip().lower()
                        not in ("0", "false", "off", "no")):
                    _rfp0 = str((args or {}).get("path") or (args or {}).get("file") or "")
                    if _rfp0:
                        _rfe0 = _rf_check(_rfp0)
                        if _rfe0 and str(os.environ.get("GAMA_RF_DIAG_BASELINE", "0")).strip().lower() in ("1", "true", "on", "yes"):
                            # Default OFF; finalni RF_FINAL_RECHECK i dalje hvata stare greske.
                            try:
                                _rfb0 = _rf_baseline(_rfp0)
                                _rfe0 = [x for x in _rfe0 if _rf_norm_err(x) not in _rfb0]
                            except Exception as _rbfe:
                                log("RF_BASELINE_V1 skip: %s" % str(_rbfe)[:80], "warn")
                        if _rfe0:
                            _rfn0 = _rf_tries.get(_rfp0, 0) + 1
                            _rf_tries[_rfp0] = _rfn0
                            if _rfn0 <= 2:
                                messages.append({"role": "system", "content":
                                    "DIJAGNOSTIKA poslije izmjene `%s` (%d greska):\n%s\n"
                                    "Popravi TACNO ove greske u fajlu, pa odgovori." % (
                                        os.path.basename(_rfp0), len(_rfe0),
                                        "\n".join("- " + x for x in _rfe0[:5]))})
                                log("RF_DIAG_NUDGE_V1 %s try=%d errors=%d" % (
                                    os.path.basename(_rfp0), _rfn0, len(_rfe0)))
                            else:
                                _rf_mark_bad(sid, "greske ostaju: " + "; ".join(_rfe0[:3]))
                        else:
                            _rf_tries.pop(_rfp0, None)
            except Exception as _rfe:
                log("RF_DIAG_HOOK_V1 skip: %s" % str(_rfe)[:90], "warn")
            _stv = _steer_take(sid)
            if _stv:
                _wf_reads = 0  # STEER_FRESH_WRITE_BUDGET_V1
                # STEER_HARD_V1: system (not user) + explicit obligation — the model ignored it in the test
                messages.append({"role": "system", "content":
                                 "STEER (korisnik je ubacio OVO usred turna i to je OBAVEZNO): " + _stv +
                                 "\nAko nova instrukcija mijenja/prekida tekuci posao, odmah preusmjeri i prekini stari pristup; ako je dopuna, uklopi je. Primijeni prije finalnog odgovora; ne ponavljaj zavrsene korake."})
                log("STEER_V1: primljena instrukcija usred turna (%d znakova, system)" % len(_stv))
            if _info_nudge[0] == 0 and (step + 1) >= 4 and _info_question(text):
                # INFO_FINAL_NUDGE_V1 (2026-11-28): on an informational question the model ran `run` 6x
                # we say it has evidence. Once per turn.
                _info_nudge[0] = 1
                messages.append({"role": "system", "content":
                                 "DOVOLJNO DOKAZA: vec imas izlaz alata koji sadrzi odgovor. "
                                 "NE pokreci nove komande da provjeris isto — vrati finalni odgovor "
                                 "sa konkretnom vrijednoscu (hash/broj/putanja) i komandom koju si izvrsio."})
                log("INFO_FINAL_NUDGE_V1: hint poslije %d koraka" % (step + 1))
            # short system hint not to continue with new test scripts without changing the main code.
            try:
                if name == "test_run" and ok and _profile_code():
                    _explicit = bool((args or {}).get("cmd"))
                    _ran = bool(isinstance(result, dict) and result.get("tests_ran"))
                    if (_ran or _explicit) and _last_verify_hint[0] != _mut_epoch[0]:
                        _last_verify_hint[0] = _mut_epoch[0]
                        messages.append({"role": "system", "content":
                                          "VERIFY_DONE_V1: test je prosao (rc=0). Ako NISI mijenjao glavni kod poslije ovog testa "
                                          "(samo si dodao jos jednu test/dijagnosticku skriptu), NE pokreci novi test i NE pisi "
                                          "nove test-skripte — vrati finalni odgovor sa fajlom, komandom i rezultatom."})
                        log("VERIFY_DONE_SYSTEM_V1: hint (test passed)")
            except Exception:
                pass
            if _deadline_hit(sid):
                return {"ok": False, "say": "Deadline exceeded: stopping after the tool.",
                        "steps": step + 1, "trajectory": traj, "engine": "timeout", "timeout": True,
                        "status": "deadline_stopped"}
            _ct_hit2 = _ct_cancelled()
            _stop_old2 = bool(stop_requested(sid) or _stop_flagged(sid) or _hook_stop_get(sid))
            if _stop_old2 or _ct_hit2:
                _hooked = _hook_stop_get(sid)
                if _hooked:
                    _hook_stop_clear(sid)
                _emit_stop_event(sid)
                _hist_on_stop(sid, text, "Zaustavljeno.")
                if _ct_hit2 and not _stop_old2:
                    return _ct_stop_payload(step + 1, traj)
                return {"ok": False, "say": ("Prekinuto hookom (stop_loop)." if _hooked else "Zaustavljeno."),
                        "steps": step + 1, "trajectory": traj,
                        "stopped": True, "engine": "stopped", "hook_stop": bool(_hooked)}
    try:
        if traj:
            _ev = []
            for _t in traj[-10:]:
                try:
                    _ev.append("- %s %s -> ok=%s" % (_t.get("tool"), json.dumps(_t.get("args"), ensure_ascii=False)[:180], _t.get("ok")))
                except Exception:
                    _ev.append("- %s" % _t.get("tool"))
            _obs = []
            try:
                for _m in messages:
                    if isinstance(_m, dict) and _m.get("role") == "tool":
                        _c = str(_m.get("content") or "").strip()
                        if _c:
                            _obs.append(_c[:1600])
                _obs = _obs[-14:]
            except Exception:
                _obs = []
            _fbody = (_cur_user() or "") + "\n\n"
            if _obs:
                _fbody += ("REZULTATI VECE POKRENUTIH ALATA (fakti koje vec IMAS; NE izmisljaj, "
                           "NE izvinjavaj se sto nemas alate, NE predlazi komande korisniku):\n"
                           + "\n---\n".join(_obs)[:14000] + "\n\n")
            _fbody += ("Pozvani alati:\n" + "\n".join(_ev)
                       + "\n\nSinteziši KONACAN odgovor na pitanje koristeci gornje rezultate. "
                       + "Odgovori kratko na jeziku korisnika. NE ispisuj englesko razmisljanje ni pozive alata "
                       + "(npr. (fs_read path=...), (test_run cmd=...)); ne lijepi cijeli sadrzaj fajlova osim ako korisnik trazi.")
            _fr = llm_chat([{"role": "system", "content": _sys_prompt() + "\nAko radis sintezu rezultata: bez engleskog CoT-a i bez simuliranih poziva alata."},
                            {"role": "user", "content": _fbody}],
                           timeout=int(os.environ.get("GAMA_FINAL_ANSWER_TIMEOUT", "60")))
            _fin_say = str((_fr.get("message") or {}).get("content") or "").strip() if _fr.get("ok") else ""
            try:
                _did = []
                for _t0b in (traj or [])[-14:]:
                    if not isinstance(_t0b, dict) or not _t0b.get("ok"):
                        continue
                    _tn = str(_t0b.get("tool") or "")
                    _ao = (_t0b.get("args") or {})
                    if _tn in ("fs_write", "fs_edit", "file_put", "write_file") and _ao.get("path"):
                        _pp = str(_ao.get("path"))
                        if os.path.isfile(_pp):
                            _did.append("`%s` (%d B)" % (os.path.basename(_pp), os.path.getsize(_pp)))
                    elif _tn in ("run", "shell", "bash", "test_run"):
                        _cmd = str(_ao.get("cmd") or "")
                        if _re.search(r"(?i)(pytest|wc -l|git log|git status|grep)", _cmd):
                            _did.append("provjera: `%s`" % _cmd[:70])
                        if _re.search(r"(?i)git commit", _cmd):
                            _did.append("commit izvrsen")
                # MAXSTEPS_PROOF_CLEAN_V1 (22.12.2026): do not paste raw shell commands
                _did_clean = [x for x in dict.fromkeys(_did) if not str(x).lower().startswith("provjera:")]
                if _did_clean and _fin_say and _intent_allow_write(text=text, sid=sid):
                    _fin_say = ("**Uradjeno:** " + ", ".join(_did_clean)[:300]
                                + "\n\n" + _fin_say)
                    log("MAXSTEPS_TRUTH_V1: %d dokaza iz alata" % len(_did_clean))
            except Exception as _mst:
                log("MAXSTEPS_TRUTH_V1 skip: %s" % str(_mst)[:90])
            if _fin_say:
                try:
                    _ui_steps2 = []
                    try:
                        for _t in (traj or [])[-20:]:
                            _nm2 = str((_t or {}).get("tool") or (_t or {}).get("name") or "")
                            _an2 = (_t or {}).get("args") or (_t or {}).get("arg") or {}
                            _ui_steps2.append((_nm2 + ((" " + json.dumps(_an2, ensure_ascii=False))[:100]) if _an2 else _nm2)[:220])
                    except Exception:
                        _ui_steps2 = []
                    hist.append({"role": "user", "content": _cur_user() or ""})
                    hist.append({"role": "assistant", "content": _fin_say, "steps": _ui_steps2})
                except Exception:
                    pass
                _any_ok = any(isinstance(t, dict) and t.get("ok") for t in (traj or []))
                _tst_fail = _failed_test_after_last_green(traj)
                if _tst_fail:
                    _fin_say = ("**Nije potvrdjeno (test je pao):**\n" + _fin_say)
                log("MAX_STEPS_FINAL_ANSWER_V1 -> %s (tools_ok=%s test_fail=%s)" % (
                    _truncate(_fin_say, 80), _any_ok, _tst_fail))
                _ok_fin = bool(_any_ok) and not _tst_fail
                _ftv3 = None
                if _ok_fin:
                    _ftv3 = _final_test_verify(sid, traj, text)  # FINAL_TEST_VERIFY_V1
                    if _ftv3 and not _ftv3.get("ok"):
                        _ok_fin = False
                        _fin_say = ("**Nezavisna provjera nije prosla:** `%s` rc=%s\n%s\n\n%s" % (
                            _ftv3.get("cmd"), _ftv3.get("rc"),
                            str(_ftv3.get("out") or "")[-600:], _fin_say)).strip()[:2500]
                        log("FINAL_TEST_VERIFY_V1: max_steps_final ok=false rc=%s sid=%s" % (
                            str(_ftv3.get("rc")), str(sid or "")[:30]), "warn")
                _ret3 = {"ok": _ok_fin, "verified": False, "partial": (not _ok_fin),
                         "say": _fin_say, "steps": int(max_steps), "trajectory": traj,
                         "note": ("unverified_code" if _tst_fail else "max_steps_final")}
                if _ftv3:
                    _ret3["independent_test"] = {k: _ftv3.get(k) for k in ("ok", "cmd", "lang", "rc", "n_files", "sec", "timeout")}
                return _ret3
    except Exception as _fse:
        try:
            import traceback as _tb0
            _where0 = " | ".join(x.strip() for x in _tb0.format_exc().strip().splitlines()[-3:])
        except Exception:
            _where0 = ""
        log("MAX_STEPS_FINAL_ANSWER_V1 skip: %s [%s]" % (str(_fse)[:140], _where0[:300]), "warn")
    _h = _hybrid_fallback(text, sid, "max_steps", out={"ok": False, "trajectory": traj})
    if _h:
        return _h
    _bits = []
    for _t in (traj or [])[-6:]:
        try:
            _nm = str(_t.get("tool") or "?")
            _ok = "ok" if _t.get("ok") else "FAIL"
            _rr = str(_t.get("err") or _t.get("out_tail")
                      or (_t.get("result") if isinstance(_t.get("result"), dict) else "") or "")[:160]
            _bits.append("- %s [%s] %s" % (_nm, _ok, _rr.replace("\n", " ")))
        except Exception:
            continue
    _done_files = []
    for _t in (traj or []):
        try:
            _tn = str(_t.get("tool") or "")
            _ta = _t.get("args") or {}
            if _tn in ("fs_write", "fs_edit", "file_put", "write_file") and isinstance(_ta, dict):
                _tp = str(_ta.get("path") or _ta.get("file") or "")
                if _tp and os.path.isfile(_tp):
                    _done_files.append(_tp)
            elif _tn == "multi_file_edit" and isinstance(_ta, dict):
                for _e in (_ta.get("edits") or [])[:20]:
                    if isinstance(_e, dict) and _e.get("path") and os.path.isfile(str(_e["path"])):
                        _done_files.append(str(_e["path"]))
        except Exception:
            continue
    _done_files = _written_files(traj)
    if _done_files:
        _lst = "\n".join("- `%s` (%d B)" % (x, os.path.getsize(x)) for x in _done_files)
        if ((_green_after_last_write(traj) or _text_files_proof(_done_files))
                and not _failed_test_after_last_green(traj)):
            _ftv2 = _final_test_verify(sid, traj, "")  # FINAL_TEST_VERIFY_V1
            if _ftv2 and not _ftv2.get("ok"):
                _sayf = ("**Nezavisna provjera nije prosla:** `%s` rc=%s\n%s\n\n%s"
                         % (_ftv2.get("cmd"), _ftv2.get("rc"),
                            str(_ftv2.get("out") or "")[-600:], _lst))[:2500]
                log("FINAL_TEST_VERIFY_V1: max_steps ok=false rc=%s sid=%s" % (
                    str(_ftv2.get("rc")), str(sid or "")[:30]), "warn")
                return {"ok": False, "say": _sayf, "steps": int(max_steps), "trajectory": traj,
                        "verified": False, "files": _done_files, "engine": "agent",
                        "note": "test_failed_independent",
                        "independent_test": {k: _ftv2.get(k) for k in ("ok", "cmd", "rc", "n_files", "sec", "timeout")}}
            _say2 = ("**Uradjeno i provjereno:**\n%s\n\nProvjere:\n%s"
                     % (_lst, "\n".join(_bits) or "- (nema)"))
            _ret2 = {"ok": True, "say": _say2[:2500], "steps": int(max_steps), "trajectory": traj,
                     "verified": True, "files": _done_files, "engine": "agent", "note": "max_steps_verified",
                     "proof": {"verified": True, "checks": ["test"], "edited": list(_done_files[:8]),
                               "cmd": "", "note": "provjera poslije upisa"}}
            if _ftv2:
                _ret2["independent_test"] = {k: _ftv2.get(k) for k in ("ok", "cmd", "rc", "n_files", "sec", "timeout")}
            return _ret2
        _say3 = ("**Djelimicno uradjeno (nema dokaza da je ispravno):**\n%s\n\n"
                 "Provjere:\n%s\n\nPokreni test/compile poslije izmjene da bi se potvrdilo."
                 % (_lst, "\n".join(_bits) or "- (nema)"))
        return {"ok": False, "say": _say3[:2500], "steps": int(max_steps), "trajectory": traj,
                "verified": False, "files": _done_files, "engine": "agent",
                "note": "unverified_partial"}
    _say = ("Nisam završio u %d koraka. Evo šta je provjereno do sada:\n%s\n\n"
            "Reci `nastavi` da probam dalje ili pojasni zahtjev." % (int(max_steps), "\n".join(_bits) or "- (nema rezultata)"))
    return {"ok": False, "say": _say[:2000], "steps": int(max_steps), "trajectory": traj,
            "engine": "agent", "note": "max_steps_partial"}

