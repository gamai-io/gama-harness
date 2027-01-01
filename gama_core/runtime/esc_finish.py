"""Extracted from gama_harness (_esc_finish) into gama_core.runtime.esc_finish; live harness context resolved at call time."""


def _esc_finish(harness, out, before_cost=None):
    """After escalation: actual cost > cap -> escalate_over_cap:true (response remains)."""
    h = harness
    _ESC_SPENT = h._ESC_SPENT
    _esc_limits = h._esc_limits
    _esc_req_id = h._esc_req_id
    _esc_used_usd = h._esc_used_usd
    log = h.log
    _rid = _esc_req_id()
    _maxc, _maxu = _esc_limits()
    _after = _esc_used_usd()
    try:
        _b = float(before_cost if before_cost is not None else (_ESC_SPENT.get(_rid) or 0.0))
    except Exception:
        _b = 0.0
    _delta = max(0.0, _after - _b)
    if isinstance(out, dict):
        out["escalate_cost_usd"] = round(_delta, 6)
        if _maxu > 0 and _delta > _maxu:
            out["escalate_over_cap"] = True
            log("ESCALATE_CAP_V1 over_cap delta=%.6f cap=%.6f" % (_delta, _maxu), "warn")
    return out

