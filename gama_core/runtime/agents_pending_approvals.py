"""Extracted from gama_harness (_agents_pending_approvals) into gama_core.runtime.agents_pending_approvals; live harness context resolved at call time."""


def _agents_pending_approvals(harness):
    h = harness
    _approvals_read = h._approvals_read
    time = h.time
    out = {}
    try:
        now = time.time()
        d = _approvals_read()
        for it in (d.get("items") or {}).values():
            if not isinstance(it, dict):
                continue
            if it.get("used") or it.get("approved"):
                continue
            if int(it.get("expires") or 0) <= int(now):
                continue
            s = str(it.get("sid") or "default")
            out[s] = out.get(s, 0) + 1
    except Exception:
        pass
    return out

