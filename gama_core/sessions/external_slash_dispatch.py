"""Extracted from gama_harness (_external_slash_dispatch) into gama_core.sessions.external_slash_dispatch; live harness context resolved at call time."""


def _external_slash_dispatch(harness, sid, text):
    """If gama_slash.py exists, forward /command (try/except fallback to built-ins)."""
    h = harness
    MCP_TOOLS = h.MCP_TOOLS
    SESSIONS = h.SESSIONS
    TOOLS = h.TOOLS
    _AGENT_TYPES = h._AGENT_TYPES
    _BOOT_TS = h._BOOT_TS
    _SLASH_NAMES = h._SLASH_NAMES
    _ct_tool_changes = h._ct_tool_changes
    _hist_tokens = h._hist_tokens
    _nt_test_run = h._nt_test_run
    _opencode_cli = h._opencode_cli
    _profile = h._profile
    _rewind_apply = h._rewind_apply
    _sess_compact = h._sess_compact
    _sess_deque = h._sess_deque
    _session_cost_24h = h._session_cost_24h
    _session_rename = h._session_rename
    _slash_init_impl = h._slash_init_impl
    _slash_mcp_names = h._slash_mcp_names
    _slash_memory_impl = h._slash_memory_impl
    _slash_model_get = h._slash_model_get
    _slash_model_set = h._slash_model_set
    list_models = h.list_models
    os = h.os
    time = h.time
    _s = str(text or "").strip()
    if not _s.startswith("/") or len(_s) < 2:
        return None
    # Evidence: human bench task 8 -> "Unknown command: /tmp/.../p.csv".
    _first = _s.split(None, 1)[0]
    if _first.count("/") >= 2 or os.path.exists(_first):
        return None
    try:
        _name = _s[1:].split(None, 1)[0].lower()
    except Exception:
        return None
    if _name in _SLASH_NAMES or _name in ("compact", "undo", "redo", "rewind", "clear"):
        return None
    try:
        import gama_slash as _GS
    except Exception:
        return None

    def _cost_row(_s):
        try:
            _c24 = _session_cost_24h(_s)
        except Exception:
            _c24 = 0.0
        try:
            from gama_core.sessions.session_cost_lifetime import session_cost_lifetime as _scl
            _life = float(_scl(h, _s))
        except Exception:
            _life = 0.0
        return {"ok": True, "session_cost_usd": _c24,
                "lifetime_cost_usd": _life, "session_cost_total_usd": _life}

    _ctx = {
        "sid": sid, "session_id": sid, "cwd": os.getcwd(),
        "clear": lambda _s: {"ok": True, "say": "Kontekst je obrisan."},
        "compact": lambda _s: _sess_compact(_s, force=True),
        "set_model": lambda _s, _m: (_slash_model_set(_s, _m) or {"ok": True}),
        "model_get": lambda _s: (_slash_model_get(_s) or None),
        "models": lambda: list_models(),
        "stats": lambda: {"ok": True, "uptime_s": int(time.time() - _BOOT_TS),
                          "sessions": len(SESSIONS), "tools": len(TOOLS) + len(MCP_TOOLS)},
        "cost": _cost_row,
        "context": lambda _s: {"ok": True, "messages": len(_sess_deque(_s)),
                               "tokens_est": _hist_tokens(list(_sess_deque(_s)))},
        "mcp_list": lambda: _slash_mcp_names(),
        "permissions": lambda: {"ok": True, "profile": _profile()},
        "rewind": lambda _s, _n=1: _rewind_apply(_s, _n),
        "undo": lambda _s: _ct_tool_changes({"op": "undo", "sid": _s}),
        "redo": lambda _s: _ct_tool_changes({"op": "redo", "sid": _s}),
        "rename": lambda _s, _n: _session_rename(_s, _n),
        "stop": lambda _s: {"ok": True, "say": "stop"},
        "sessions": lambda: {"ok": True, "count": len(SESSIONS)},
        "session": lambda _s: {"ok": True, "sid": _s, "messages": len(_sess_deque(_s))},
        "init": lambda _cwd="": _slash_init_impl(_cwd),
        "memory": lambda _q="": _slash_memory_impl(_q),
        "test": lambda _cmd="": _nt_test_run({"cmd": _cmd} if _cmd else {}),
        "agents": lambda: _AGENT_TYPES,
        "opencode": lambda _prompt="": _opencode_cli({"action": "run", "prompt": _prompt}),
    }
    try:
        return _GS.handle(_s, _ctx)
    except Exception:
        return None

