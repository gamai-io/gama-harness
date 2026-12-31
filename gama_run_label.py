"""Extracted from gama_harness (gama_run_label); live harness context resolved at call time."""


def run_label(harness, out):
    """RUN_LABEL_V1 (2026-11-27): one cause label per finished run.

    Research (Cognition/Anthropic/Cursor): the distribution of causes by week is the only
    metric that shows whether the harness is becoming more reliable. Without it, fixes are random.
    """
    h = harness
    try:
        o = out if isinstance(out, dict) else {}
        tr = [t for t in (o.get("trajectory") or []) if isinstance(t, dict)]
        ok_tools = [t for t in tr if t.get("ok")]
        if o.get("ok") and o.get("verified"):
            return "ok_verified"
        if o.get("ok"):
            return "ok_unverified"
        if o.get("stopped"):
            return "stopped"
        if o.get("probe_flail"):
            return "probe_flail"
        if str(o.get("note") or "") in ("max_steps_final", "max_steps_partial"):
            return "max_steps"
        if o.get("timeout"):
            return "timeout"
        if o.get("missing"):
            return "unverified_claim"
        if tr and not ok_tools:
            return "tools_failed"
        if not tr:
            return "no_tool"
        if o.get("engine") == "failstreak_best_effort":
            return "failstreak"
        return "other"
    except Exception:
        return "unknown"


