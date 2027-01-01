"""Extracted from gama_harness (_ctx_tail) into gama_core.sessions.ctx_tail; live harness context resolved at call time."""


def _ctx_tail(harness, hist, n=6, limit=1500):
    """CTX_PRENOUN_V1: last n messages of the session (newest first) for pronoun resolution."""
    h = harness
    try:
        seq = [str(m.get("content")) for m in list(hist or [])[-n:]
               if isinstance(m, dict) and m.get("content")]
        parts = list(reversed(seq))
        return ("\n".join(parts))[-limit:]
    except Exception:
        return ""

