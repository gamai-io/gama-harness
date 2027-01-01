"""Extracted from gama_harness (tool_gama_script) into gama_core.tools.tool_gama_script; live harness context resolved at call time."""


def tool_gama_script(harness, script, args="", node="workstation"):
    h = harness
    _shell_arg_ok = h._shell_arg_ok
    fleet_shell = h.fleet_shell
    script = str(script or "").strip()
    if not script:
        return {"ok": False, "err": "no script"}
    if not script.lower().endswith(".py"):
        script += ".py"
    if not _shell_arg_ok(script):
        return {"ok": False, "err": "ARG_INJECTION_BLOCK: nedozvoljen naziv skripte"}
    if not _shell_arg_ok(args):
        return {"ok": False, "err": "ARG_INJECTION_BLOCK: nedozvoljeni argumenti"}
    if str(node).lower() in ("local", "127.0.0.1", "", "kuca", "kuća"):
        node = "kuca"  # PONUDA_PATH_FIX_V1: nase .py skripte zive na Windows cvorovima u ~/scripts
    cmd = "python ~/scripts/%s %s" % (script, str(args or ""))
    return fleet_shell(node, cmd)

