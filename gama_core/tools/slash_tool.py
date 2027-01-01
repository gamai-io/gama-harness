"""Extracted from gama_harness (_slash_tool) into gama_core.tools.slash_tool; live harness context resolved at call time."""


def _slash_tool(harness, args):
    h = harness
    _slash_files = h._slash_files
    _slash_render_prompt = h._slash_render_prompt
    action = str((args or {}).get("action") or "list").strip().lower()
    cmds = _slash_files()
    if action == "list":
        return {"ok": True, "action": "list", "count": len(cmds),
                "commands": [{"name": v["name"], "description": v["description"],
                              "source": v.get("source") or "custom",
                              "argument_hint": v.get("argument_hint") or "",
                              "model": v.get("model") or "",
                              "allowed_tools": v.get("allowed_tools_list") or []}
                             for _, v in sorted(cmds.items())]}
    if action == "run":
        name = str((args or {}).get("name") or "").strip().lstrip("/")
        c = cmds.get(name)
        if not c:
            return {"ok": False, "action": "run", "err": "unknown command: %s" % name,
                    "available": sorted(cmds)}
        raw_args = str((args or {}).get("args") or "")
        prompt = _slash_render_prompt(c.get("body") or "", raw_args)
        return {"ok": True, "action": "run", "name": name, "args": raw_args, "prompt": prompt,
                "source": c.get("source") or "custom", "model": c.get("model") or "",
                "allowed_tools": c.get("allowed_tools_list") or []}
    return {"ok": False, "err": "unknown action: %s" % action}

