"""Extracted from gama_harness (_fsundo_paths) into gama_core.storage.fsundo_paths; live harness context resolved at call time."""


def _fsundo_paths(harness, args):
    h = harness
    out = []
    for _k in ("path", "file", "repo", "cwd", "target"):
        _v = args.get(_k) if isinstance(args, dict) else None
        if isinstance(_v, str) and _v:
            out.append(_v)
    return out

