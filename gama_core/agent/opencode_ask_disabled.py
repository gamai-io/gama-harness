"""Extracted from gama_harness (_opencode_ask_disabled) into gama_core.agent.opencode_ask_disabled; live harness context resolved at call time."""


def _opencode_ask_disabled(harness, text, timeout=900):
    """(mrtvo) stara verzija — ne poziva se."""
    h = harness
    _re = h._re
    import subprocess as _sp
    try:
        _p = _sp.run(["opencode", "run"], input=str(text), capture_output=True, text=True,
                     timeout=max(30, int(timeout)), cwd="/tmp/opencode")
        _out = (_p.stdout or "").strip()
        _out = _re.sub(r'\x1b\[[0-9;]*m', '', _out)
        _out = _re.sub(r'^>\s*build.*\n', '', _out)
        return _out[-6000:] if _out else ""
    except Exception:
        return ""

