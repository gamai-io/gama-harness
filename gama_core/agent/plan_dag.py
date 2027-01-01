"""Extracted from gama_harness (plan_dag) into gama_core.agent.plan_dag; live harness context resolved at call time."""


def plan_dag(harness, goal, sys_prompt=None, timeout=90, model=None):
    h = harness
    DAG_SYS = h.DAG_SYS
    _iter_json_objs = h._iter_json_objs
    json = h.json
    llm_chat = h.llm_chat
    try:
        r = llm_chat([{"role": "system", "content": sys_prompt or DAG_SYS},
                      {"role": "user", "content": "Cilj: " + str(goal)}], model=model, timeout=timeout)
        if not r.get("ok"):
            return None, "LLM: %s" % r.get("err")
        content = (r.get("message") or {}).get("content") or ""
        plan = None
        try:
            plan = json.loads(content)
        except Exception:
            objs = _iter_json_objs(content)
            for o in objs:
                if isinstance(o, dict) and (o.get("subtasks") or o.get("steps")):
                    plan = o
                    break
        if not plan or not (plan.get("subtasks") or plan.get("steps")):
            return None, "nema plana u: " + content[:200]
        subs = plan.get("subtasks") or plan.get("steps")
        norm = []
        for i, s in enumerate(subs):
            if not isinstance(s, dict):
                continue
            norm.append({"id": int(s.get("id", i + 1)),
                         "node": str(s.get("node") or "auto").strip().lower(),
                         "cmd": str(s.get("cmd") or s.get("task") or "").strip(),
                         "deps": [int(d) for d in (s.get("deps") or []) if str(d).isdigit()]})
        return (norm if norm else None), None
    except Exception as e:
        return None, str(e)

