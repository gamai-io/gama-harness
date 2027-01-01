"""Extracted from gama_harness (_plan_open_items) into gama_core.agent.plan_open_items; live harness context resolved at call time."""


def _plan_open_items(harness, sid, o):
    """PLAN_OPEN_GATE_V1: a plan/todo with open items must not end as "done"."""
    h = harness
    _COMPLETE_CLAIM_RE = h._COMPLETE_CLAIM_RE
    _todo_read = h._todo_read
    os = h.os
    try:
        if str(os.environ.get("GAMA_PLAN_OPEN", "1")).strip().lower() in ("0", "false", "off", "no"):
            return []
        if str(o.get("engine") or "") not in ("agent", "code_mode"):
            return []
        _td = (_todo_read(sid).get("items") or [])
        _open = [x for x in _td if not x.get("done")]
        if not _open:
            return []
        if not _COMPLETE_CLAIM_RE.search(str(o.get("say") or "")):
            return []
        return [str(x.get("text") or "")[:70] for x in _open[:5]]
    except Exception:
        return []

