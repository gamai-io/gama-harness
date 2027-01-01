"""Extracted from gama_harness (_nt3_code_preexec) into gama_core.tools.nt3_code_preexec; live harness context resolved at call time."""


def _nt3_code_preexec(harness, cpu_s):
    """NATIVE_TOOLS_3_V1: rlimit + drop na nobody (delegirano u gama_codeexec, root fallback)."""
    h = harness
    try:
        import gama_codeexec as _GCE
        return _GCE.code_preexec(cpu_s)
    except Exception:
        return None

