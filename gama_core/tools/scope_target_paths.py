"""Extracted from gama_harness (_scope_target_paths) into gama_core.tools.scope_target_paths; live harness context resolved at call time."""


def _scope_target_paths(harness, args):
    h = harness
    a = args if isinstance(args, dict) else {}
    out = []
    for k in ("path", "file", "filename", "target", "dst"):
        v = a.get(k)
        if isinstance(v, str) and v.strip():
            out.append(v.strip())
    for x in (a.get("paths") or []):
        if isinstance(x, str) and x.strip():
            out.append(x.strip())
    return out

