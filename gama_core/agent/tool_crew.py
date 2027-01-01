"""Extracted from gama_harness (tool_crew) into gama_core.agent.tool_crew; live harness context resolved at call time."""


def tool_crew(harness, goal, n=4, timeout=120):
    """GAMA_CREW_V1: vise eksperata (persona) paralelno obradi isti cilj, spoji misljenja."""
    h = harness
    g = str(goal or "").strip()
    if not g:
        return {"ok": False, "err": "no goal"}
    try:
        import gama_persona_ondemand as _PA
        import concurrent.futures as _cf
        d = _PA._load()
        scored = sorted(d.keys(), key=lambda k: _PA._score(g, k, d[k]), reverse=True)[:max(1, int(n))]

        def _one(p):
            try:
                r = _PA.ask(g, p)
                return (p, str(r.get("out") or "").strip())
            except Exception:
                return (p, "")

        with _cf.ThreadPoolExecutor(max_workers=max(1, len(scored))) as _ex:
            res = list(_ex.map(_one, scored))
        parts = ["### %s\n%s" % (p, t) for p, t in res if t]
        if not parts:
            return {"ok": False, "err": "crew: no results"}
        out = "**GAMA Crew** — %d eksperata na: %s\n\n%s" % (len(parts), g[:70], "\n\n".join(parts))
        return {"ok": True, "engine": "crew", "experts": [p for p, t in res if t], "out": out}
    except Exception as e:
        return {"ok": False, "err": "crew: %s" % str(e)[:150]}

