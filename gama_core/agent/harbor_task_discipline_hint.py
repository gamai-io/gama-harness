"""Extracted from gama_harness (_harbor_task_discipline_hint) into gama_core.agent.harbor_task_discipline_hint; live harness context resolved at call time."""


def _harbor_task_discipline_hint(harness):
    """HARBOR_HINTS_EXTERNAL_V1: load Harbor task discipline from the adapter file (cached)."""
    h = harness
    os = h.os
    __file__ = h.__file__
    try:
        pth = str(os.environ.get("GAMA_HARBOR_HINTS_FILE")
                  or os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts", "harbor_task_hints.txt"))
        mt = os.path.getmtime(pth)
        ck = vars(harness).get("_HARBOR_HINTS_CACHE")
        if ck and ck[0] == pth and ck[1] == mt:
            return ck[2]
        with open(pth, encoding="utf-8", errors="replace") as f:
            txt = f.read()
        vars(harness)["_HARBOR_HINTS_CACHE"] = (pth, mt, txt)
        return txt
    except Exception:
        return ""

