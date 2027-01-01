"""Extracted from gama_harness (_policy_first_string) into gama_core.security.policy_first_string; live harness context resolved at call time."""


def _policy_first_string(harness, args):
    """PERMISSION_RULES_V1: first string arg (command/path) for fnmatch pattern."""
    h = harness
    try:
        if isinstance(args, dict):
            for _k in ("command", "cmd", "path", "file", "target", "query", "pattern",
                       "args", "text", "prompt", "url", "name"):
                _v = args.get(_k)
                if isinstance(_v, str) and _v.strip():
                    return _v
            for _v in args.values():
                if isinstance(_v, str) and _v.strip():
                    return _v
                if isinstance(_v, (list, tuple)):
                    for _x in _v:
                        if isinstance(_x, str) and _x.strip():
                            return _x
        elif isinstance(args, (list, tuple)):
            for _x in args:
                if isinstance(_x, str) and _x.strip():
                    return _x
    except Exception:
        pass
    return ""

