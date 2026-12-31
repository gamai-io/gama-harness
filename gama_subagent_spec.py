"""Extracted from gama_harness (gama_subagent_spec); live harness context resolved at call time."""


def subagent_spec(harness, tools_allow=None, tools_deny=None, sandbox="auto"):
    """Compute toolset spec for sub-agent -> (spec|None, unknown, sandbox).

    spec=None means "no restriction". Empty string means "nothing is allowed".
    """
    h = harness
    _SUBAGENT_RESTRICTED_ALLOW = h._SUBAGENT_RESTRICTED_ALLOW
    _SUBAGENT_RESTRICTED_TOOLS = h._SUBAGENT_RESTRICTED_TOOLS
    _known_tool_names = h._known_tool_names
    _tool_canon = h._tool_canon
    _toolset_parse = h._toolset_parse
    _alias_sub = {"bash": "run", "sh": "run", "shell": "run", "terminal": "run", "execute": "run",
                  "cmd": "run", "execute_command": "run", "run_command": "run", "write": "fs_write",
                  "edit": "fs_edit", "str_replace": "fs_edit", "write_file": "fs_write",
                  "file_put": "fs_write", "delete_file": "fs_delete", "file_delete": "fs_delete",
                  "file_move": "fs_move", "fs_move": "fs_move", "file_copy": "fs_copy", "fs_copy": "fs_copy"}
    def _csub(x):
        n = str(x or "").strip()
        if n.lower() in _alias_sub:
            n = _alias_sub[n.lower()]
        return _tool_canon(n)
    sb = str(sandbox or "auto").strip().lower()
    if sb not in ("auto", "restricted", "none"):
        sb = "auto"
    deny = set()
    if isinstance(tools_deny, str):
        tools_deny = tools_deny.split(",")
    if isinstance(tools_deny, (list, tuple)):
        for x in tools_deny:
            if str(x).strip():
                deny.add(_csub(str(x).strip()))
    if sb == "restricted":
        deny |= {_csub(x) for x in _SUBAGENT_RESTRICTED_TOOLS}
    unknown = []
    if tools_allow is not None:
        if isinstance(tools_allow, str):
            _ta_list = [_csub(x) for x in tools_allow.split(",") if x.strip()]
        elif isinstance(tools_allow, (list, tuple)):
            _ta_list = [_csub(x) for x in tools_allow if str(x).strip()]
        else:
            _ta_list = []
        if not _ta_list:
            return "", [], sb
        base, unknown = _toolset_parse(_ta_list)
        if base is None:
            return None, unknown, sb
    else:
        if not deny:
            return None, [], sb
        try:
            if sb == "restricted":
                base = set(_SUBAGENT_RESTRICTED_ALLOW)
            else:
                base = set(_known_tool_names())
        except Exception:
            base = None
        if base is None:
            return None, [], sb
    eff = sorted(n for n in base if _csub(n) not in deny)
    if not eff:
        return "", unknown, sb
    return ",".join(eff), unknown, sb


