"""Extracted from gama_harness (_hook_env) into gama_core.hooks.hook_env; live harness context resolved at call time."""


def _hook_env(harness, sid=None, tool=None):
    h = harness
    _HOOK_ENV_SENS = h._HOOK_ENV_SENS
    os = h.os
    try:
        e = {k: v for k, v in os.environ.items() if not _HOOK_ENV_SENS.search(k)}
    except Exception:
        e = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    e.update({"GAMA_HOOK": "1", "GAMA_HOOK_SID": str(sid or "")[:120],
              "GAMA_HOOK_TOOL": str(tool or ""), "GAMA_HOOK_CWD": os.getcwd()})
    return e

