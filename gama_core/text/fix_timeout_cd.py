"""Extracted from gama_harness (_fix_timeout_cd) into gama_core.text.fix_timeout_cd; live harness context resolved at call time."""


def _fix_timeout_cd(harness, cmd):
    """SHELL_TIMEOUT_CD_FIX_V1: `timeout 15 cd DIR && rest` -> `cd DIR && timeout 15 rest`
    (`cd` is a shell builtin — `timeout` cannot execute it: 'failed to run command cd')."""
    h = harness
    _re = h._re
    re = h.re
    try:
        c = str(cmd or "")
        m = _re.match(r"^\s*timeout\s+(\d+(?:\.\d+)?)\s+cd\s+([^\s;&|]+)\s*(&&|;)\s*(.+)$", c, re.S)
        if m:
            return "cd %s %s timeout %s %s" % (m.group(2), m.group(3), m.group(1), m.group(4))
        m2 = _re.match(r"^\s*timeout\s+(\d+(?:\.\d+)?)\s+cd\s+([^\s;&|]+)\s*$", c)
        if m2:
            return "cd %s" % m2.group(2)
        return c
    except Exception:
        return cmd

