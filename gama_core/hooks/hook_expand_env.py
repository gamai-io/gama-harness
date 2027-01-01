"""Extracted from gama_harness (_hook_expand_env) into gama_core.hooks.hook_expand_env; live harness context resolved at call time."""


def _hook_expand_env(harness, s):
    """CORE_D_HTTP_HOOKS: "${VAR}" -> env value (secrets stay out of hooks.json)."""
    h = harness
    _HOOK_ENV_SENS = h._HOOK_ENV_SENS
    _re = h._re
    os = h.os
    def _r(m):
        if _HOOK_ENV_SENS.search(m.group(1) or ""):
            return ""
        return os.environ.get(m.group(1), "")
    try:
        return _re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", _r, str(s))
    except Exception:
        return str(s)

