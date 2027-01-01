"""Extracted from gama_harness (_policy_text) into gama_core.security.policy_text; live harness context resolved at call time."""


def _policy_text(harness, args):
    """Flatten all strings from args (depth 4) for dangerous command detection."""
    h = harness
    parts = []

    def _walk(v, d=0):
        if d > 4:
            return
        if isinstance(v, str):
            parts.append(v)
        elif isinstance(v, (list, tuple)):
            for x in v:
                _walk(x, d + 1)
        elif isinstance(v, dict):
            for x in v.values():
                _walk(x, d + 1)

    try:
        _walk(args if isinstance(args, dict) else {})
    except Exception:
        pass
    return "\n".join(parts)

