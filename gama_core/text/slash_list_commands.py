"""Extracted from gama_harness (_slash_list_commands) into gama_core.text.slash_list_commands; live harness context resolved at call time."""


def _slash_list_commands(harness):
    """SLASH_LIST_V1: built-in slash commands + custom commands for UI autocomplete."""
    h = harness
    _slash_files = h._slash_files
    out = {}
    try:
        import gama_slash as _GS
        for _row in getattr(_GS, "HELP_TABLE", []) or []:
            _nm = str((_row or {}).get("name") or "").strip()
            if not _nm:
                continue
            if not _nm.startswith("/"):
                _nm = "/" + _nm
            _ent = getattr(_GS, "SLASH", {}).get(_nm)
            _min_args = int(_ent[0]) if isinstance(_ent, tuple) and _ent else 0
            out[_nm.lower()] = {"name": _nm, "description": str(_row.get("description") or ""),
                                "example": str(_row.get("example") or _nm),
                                "min_args": _min_args, "source": "builtin"}
    except Exception:
        pass
    for _name, _c in (_slash_files() or {}).items():
        _nm = "/" + str(_name)
        if _nm.lower() in out:
            continue
        _hint = str(_c.get("argument_hint") or "")
        out[_nm.lower()] = {"name": _nm, "description": str(_c.get("description") or ""),
                            "example": (_nm + (" " + _hint if _hint else "")).strip(),
                            "argument_hint": _hint, "min_args": 0,
                            "source": str(_c.get("source") or "custom"),
                            "model": str(_c.get("model") or ""),
                            "allowed_tools": _c.get("allowed_tools_list") or []}
    return sorted(out.values(), key=lambda x: x.get("name", "").lower())

