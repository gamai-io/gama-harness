"""Extracted from gama_harness (gama_exec_tool_cua); live harness context resolved at call time."""


def exec_tool_cua(harness, name, args):
    h = harness
    _CUA_ACTION_RE = h._CUA_ACTION_RE
    _ORIG_EXEC_TOOL = h._ORIG_EXEC_TOOL
    _ast_rename = h._ast_rename
    _ci_run = h._ci_run
    _cli_agent = h._cli_agent
    _code_index = h._code_index
    _code_search_hybrid = h._code_search_hybrid
    _codeloop = h._codeloop
    _cua_mod = h._cua_mod
    _deps_scan = h._deps_scan
    _docs_gen = h._docs_gen
    _episode = h._episode
    _fix_until_green = h._fix_until_green
    _gama_learn = h._gama_learn
    _hook_events = h._hook_events
    _hunk_approve = h._hunk_approve
    _interop = h._interop
    _llm_fix = h._llm_fix
    _lsp_live = h._lsp_live
    _mandate = h._mandate
    _market = h._market
    _mcp_scope = h._mcp_scope
    _metrics = h._metrics
    _models_tool = h._models_tool
    _pr_review = h._pr_review
    _recipe_run = h._recipe_run
    _repo_context = h._repo_context
    _review_diff = h._review_diff
    _sandbox_run = h._sandbox_run
    _skills_import = h._skills_import
    _snapshot = h._snapshot
    _testgen = h._testgen
    json = h.json
    log = h.log
    os = h.os
    if str(name) == "deps_scan":
        return _deps_scan(args if isinstance(args, dict) else {})
    if str(name) == "testgen":
        return _testgen(args if isinstance(args, dict) else {})
    if str(name) == "docs_gen":
        return _docs_gen(args if isinstance(args, dict) else {})
    if str(name) == "gama_learn":
        return _gama_learn(args if isinstance(args, dict) else {})
    if str(name) == "mandate":
        return _mandate(args if isinstance(args, dict) else {})
    if str(name) == "codeloop":
        return _codeloop(args if isinstance(args, dict) else {})
    if str(name) == "hunk_approve":
        return _hunk_approve(args if isinstance(args, dict) else {})
    if str(name) == "recipe_run":
        return _recipe_run(args if isinstance(args, dict) else {})
    if str(name) == "code_index":
        return _code_index(args if isinstance(args, dict) else {})
    if str(name) == "snapshot":
        return _snapshot(args if isinstance(args, dict) else {})
    if str(name) == "sandbox_run":
        return _sandbox_run(args if isinstance(args, dict) else {})
    if str(name) == "llm_fix":
        return _llm_fix(args if isinstance(args, dict) else {})
    if str(name) == "fix_until_green":
        return _fix_until_green(args if isinstance(args, dict) else {})
    if str(name) == "review_diff":
        return _review_diff(args if isinstance(args, dict) else {})
    if str(name) == "ci_run":
        return _ci_run(args if isinstance(args, dict) else {})
    if str(name) == "market":
        return _market(args if isinstance(args, dict) else {})
    if str(name) == "metrics":
        return _metrics(args if isinstance(args, dict) else {})
    if str(name) == "cli_agent":
        return _cli_agent(args if isinstance(args, dict) else {})
    if str(name) == "ast_rename":
        return _ast_rename(args if isinstance(args, dict) else {})
    if str(name) == "repo_context":
        return _repo_context(args if isinstance(args, dict) else {})
    if str(name) == "code_search_hybrid":
        return _code_search_hybrid(args if isinstance(args, dict) else {})
    if str(name) == "interop":
        return _interop(args if isinstance(args, dict) else {})
    if str(name) == "episode":
        return _episode(args if isinstance(args, dict) else {})
    if str(name) == "lsp_live":
        return _lsp_live(args if isinstance(args, dict) else {})
    if str(name) == "mcp_scope":
        return _mcp_scope(args if isinstance(args, dict) else {})
    if str(name) == "hook_events":
        return _hook_events(args if isinstance(args, dict) else {})
    if str(name) == "models":
        return _models_tool(args if isinstance(args, dict) else {})
    if str(name) == "skills_import":
        return _skills_import(args if isinstance(args, dict) else {})
    if str(name) == "pr_review":
        return _pr_review(args if isinstance(args, dict) else {})
    if os.environ.get("GAMA_CUA") == "1" and str(name) == "hc" and isinstance(args, dict):
        _cmd = str(args.get("cmd") or "")
        _node = str(args.get("host") or "")
        if _node and _cmd and _CUA_ACTION_RE.match(_cmd):
            _g = _cua_mod()
            if _g is not None:
                try:
                    _rec = _g.wrap(_node, _cmd, goal=str(args.get("goal") or ""),
                                   wait=float(os.environ.get("GAMA_CUA_WAIT", "0.7")))
                    try:
                        _res = json.loads(_rec.get("action_result") or "{}")
                    except Exception:
                        _res = {"ok": _rec.get("action_ok"), "raw": str(_rec.get("action_result"))[:400]}
                    if not isinstance(_res, dict):
                        _res = {"ok": bool(_rec.get("action_ok")), "result": _res}
                    _res["_cua"] = {"changed": _rec.get("changed"), "file": _rec.get("file")}
                    if not (_rec.get("action_ok") is True or (isinstance(_res, dict) and _res.get("ok") is True)):
                        log("CUA_WRAP_V1: wrap nije izvrsio (%s) -> original hc" % str(_res)[:100], "warn")
                        return _ORIG_EXEC_TOOL(name, args)
                    return _res
                except Exception as _e:
                    log("CUA_WRAP_V1: wrap pao %s: %s -> fallback na originalni alat" % (_cmd[:80], str(_e)[:160]), "warn")
                    return _ORIG_EXEC_TOOL(name, args)
    return _ORIG_EXEC_TOOL(name, args)


