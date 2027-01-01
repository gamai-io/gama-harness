"""Extracted from gama_harness (_plugin_resolve_cmd) into gama_core.plugins.plugin_resolve_cmd; live harness context resolved at call time."""


def _plugin_resolve_cmd(harness, pdir, cmd):
    h = harness
    os = h.os
    sys = h.sys
    out = []
    for i, c in enumerate(cmd):
        if i == 0 and c in ("python", "python3", "py"):
            out.append(sys.executable)
            continue
        if c.endswith((".py", ".sh")) and not os.path.isabs(c):
            out.append(os.path.join(pdir, c))
            continue
        out.append(c)
    return out

