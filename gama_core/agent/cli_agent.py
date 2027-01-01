"""Extracted from gama_harness (_cli_agent) into gama_core.agent.cli_agent; live harness context resolved at call time."""


def _cli_agent(harness, args):
    h = harness
    a = args or {}
    act = str(a.get("action") or "run").lower()
    try:
        import gama_cliagents as _ca
        if act == "list":
            return {"ok": True, "agents": _ca.list_agents()}
        if act == "run":
            return _ca.run(str(a.get("agent") or ""), str(a.get("prompt") or ""),
                           model=a.get("model"), timeout=a.get("timeout"),
                           cwd=a.get("cwd"), provider=a.get("provider"))
        if act == "run_chain":
            _pr = a.get("providers")
            if isinstance(_pr, str):
                _pr = [x.strip() for x in _pr.split(",") if x.strip()]
            return _ca.run_chain(str(a.get("agent") or ""), str(a.get("prompt") or ""),
                                 providers=_pr, model=a.get("model"),
                                 timeout=a.get("timeout"), cwd=a.get("cwd"))
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "cli_agent: %s" % str(e)[:200]}

