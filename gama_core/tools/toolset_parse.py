"""Extracted from gama_harness (_toolset_parse) into gama_core.tools.toolset_parse; live harness context resolved at call time."""


def _toolset_parse(harness, spec):
    """'sql,fs_read' | ['sql'] | 'core' -> (set imena | None, unknown lista)."""
    h = harness
    TOOLSET_BUNDLES = h.TOOLSET_BUNDLES
    _known_tool_names = h._known_tool_names
    _tool_canon = h._tool_canon
    if spec is None:
        return None, []
    if isinstance(spec, str):
        raw = [x.strip() for x in spec.split(",")]
    elif isinstance(spec, (list, tuple)):
        raw = [str(x).strip() for x in spec]
    else:
        return {"__none__"}, ["invalid"]
    raw = [x for x in raw if x]
    if not raw:
        return {"__none__"}, []
    names = set()
    try:
        known = set(_known_tool_names() or ())
    except Exception:
        known = set()
    for it in raw:
        b = it.strip().lower()
        # BUNDLE_TOOL_COLLISION_V1: a real tool named "code" must not expand the "code" bundle
        # (which would re-add fs_write/fs_edit/run despite explicit tools_deny).
        if b in TOOLSET_BUNDLES and b not in known:
            names |= set(TOOLSET_BUNDLES[b])
        else:
            names.add(_tool_canon(it))
    unknown = sorted(n for n in names if known and n not in known)
    return names, unknown

