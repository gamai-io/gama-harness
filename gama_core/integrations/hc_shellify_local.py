"""Extracted from gama_harness (_hc_shellify_local) into gama_core.integrations.hc_shellify_local; live harness context resolved at call time."""


def _hc_shellify_local(harness, cmd):
    """HC_LOCAL_RUN_OUTPUT_V1: on the local node 'run <cli>' returns the actual output.
    HC 'run' on Linux only launches the program (returns ran/display, without out) -> for CLI programs
    and shell expressions send HC 'shell <cmd>' which returns {ok,rc,out,err}."""
    h = harness
    _HC_SHELL_PROGS = h._HC_SHELL_PROGS
    _re = h._re
    try:
        _c = str(cmd or "")
        _m = _re.match(r"(?i)^\s*run\s+(.+)$", _c)
        if not _m:
            return _c
        _rest = _m.group(1).strip()
        if not _rest:
            return _c
        if _re.search(r"[|&;<>$`]", _rest):
            return "shell " + _rest
        _first = _re.split(r"\s+", _rest, 1)[0].strip().strip('"').strip("'").lower()
        if (_first in _HC_SHELL_PROGS or _first.startswith("/") or _first.startswith("./")
                or _first.endswith(".sh") or _first.endswith(".py")):
            return "shell " + _rest
        return _c
    except Exception:
        return cmd

