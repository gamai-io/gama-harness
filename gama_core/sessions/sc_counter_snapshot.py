"""Extracted from gama_harness (_sc_counter_snapshot) into gama_core.sessions.sc_counter_snapshot; live harness context resolved at call time."""


def _sc_counter_snapshot(harness):
    """Thread-safe metrika short-circuita za /health i /metrics."""
    h = harness
    _SC_COUNTER = h._SC_COUNTER
    _SC_LOCK = h._SC_LOCK
    try:
        with _SC_LOCK:
            return {"shortcircuits": int(_SC_COUNTER["shortcircuits"]),
                    "saved_tokens_est": int(_SC_COUNTER["saved_tokens_est"]),
                    "by_pattern": dict(_SC_COUNTER.get("by_pattern") or {})}
    except Exception:
        return {"shortcircuits": 0, "saved_tokens_est": 0, "by_pattern": {}}

