"""Extracted from gama_harness (swarm) into gama_core.agent.swarm; live harness context resolved at call time."""


def swarm(harness, goal, agents=8):
    h = harness
    SWARM_LLM_SYS = h.SWARM_LLM_SYS
    SWARM_SYS = h.SWARM_SYS
    _exec_plan = h._exec_plan
    _folda = h._folda
    _re = h._re
    exec_dag = h.exec_dag
    is_machine_goal = h.is_machine_goal
    plan_dag = h.plan_dag
    swarm_fast = h.swarm_fast
    try:
        goal = _re.sub(r'^\s*swarm\s*\d*\s*agenata\s*:?\s*', '', str(goal or ''), flags=_re.I).strip() or goal
    except Exception:
        pass
    _bizgoal = False
    try:
        _gsw = _folda(str(goal).lower())
        _bizgoal = any(k in _gsw for k in ("kupac", "kupci", "sql", "baza", "pdv", "cijen", "ponud", "faktur", "gpu", "disk", "prostor", "marz"))
    except Exception:
        pass
    if is_machine_goal(goal) and not _bizgoal:  # SWARM_BIZ_V1 (2026-10-31): B2B ide na tool-swarm
        try:
            subs, err = plan_dag(goal, sys_prompt=SWARM_SYS.replace("{N}", str(int(agents))))
        except Exception:
            subs, err = None, "greska"
        if not subs:
            return exec_dag(goal, max_workers=int(agents))
        return _exec_plan(goal, subs, max_workers=int(agents), timeout=200, label="SWARM")
    if not _re.search(r'(duboki|detaljni|kvalitet)\s+swarm', goal, _re.I):
        return swarm_fast(goal, agents=agents)
    try:
        subs, err = plan_dag(goal, sys_prompt=SWARM_LLM_SYS.replace("{N}", str(max(2, int(agents) - 1))))
    except Exception:
        subs, err = None, "greska"
    if not subs:
        return exec_dag(goal, max_workers=int(agents))
    return _exec_plan(goal, subs, max_workers=int(agents), timeout=200, label="SWARM")

