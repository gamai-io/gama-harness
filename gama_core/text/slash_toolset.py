"""Batch 192: enforce custom slash command `allowed-tools` on the request toolset.

The command allowlist can only narrow the caller's existing toolset; it never
widens it. Unknown names and `*` fail closed (the allowlist contains only
unresolvable names, so no real tool matches). Built-in commands are expanded
by `_slash_expand` returning None and never reach this helper.
"""


def slash_combine_spec(harness, base_spec, allowed_list):
    """Intersect a command `allowed-tools` list with the request raw spec.

    Returns (combined_spec|None, unknown_names, applied_bool). `combined_spec`
    is a list of canonical names (or [] to deny all). If allowed_list is empty
    or unsupported, returns (base_spec, [], False) unchanged.
    """
    h = harness
    _toolset_parse = h._toolset_parse
    if not allowed_list:
        return base_spec, [], False
    if isinstance(allowed_list, str):
        items = [x.strip() for x in allowed_list.replace(",", " ").split() if x.strip()]
    elif isinstance(allowed_list, (list, tuple)):
        items = [str(x).strip() for x in allowed_list if str(x).strip()]
    else:
        return base_spec, ["invalid"], False
    if not items:
        return base_spec, [], False
    cmd_names, cmd_unk = _toolset_parse(items)
    if cmd_names is None:
        return base_spec, [], False
    unknown = list(cmd_unk or [])
    if base_spec is not None:
        base_names, base_unk = _toolset_parse(base_spec)
        unknown = sorted(set(unknown) | set(base_unk or []))
        if base_names is None:
            names = set(cmd_names)
        elif "__none__" in base_names:
            return [], unknown, True
        else:
            names = set(cmd_names) & set(base_names)
    else:
        names = set(cmd_names)
    # fail closed: unknown-only or '*' allowlist leaves only unresolvable names,
    # so no real tool matches (an empty intersection returns an explicit [] spec)
    real = sorted(n for n in names if n and n != "__none__")
    if not real:
        return [], unknown, True
    return real, unknown, True


def slash_apply_toolset(harness, allowed_list):
    """Write the narrowed toolset spec to the current thread's _TOOLSPEC_TLS.

    Returns an info dict for logging/response; never raises on missing harness
    fields (caller may safely ignore)."""
    h = harness
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    base = getattr(_TOOLSPEC_TLS, "raw", None)
    combined, unknown, applied = slash_combine_spec(h, base, allowed_list)
    if applied:
        try:
            _TOOLSPEC_TLS.raw = combined
        except Exception:
            return {"applied": False, "allowed_tools": [], "unknown": unknown}
    return {"applied": bool(applied),
            "allowed_tools": list(combined) if applied and isinstance(combined, list) else [],
            "unknown": unknown}
