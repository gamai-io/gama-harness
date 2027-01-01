"""Extracted from gama_harness (_sess_store_mod) into gama_core.sessions.sess_store_mod; live harness context resolved at call time."""


def _sess_store_mod(harness):
    h = harness
    try:
        import gama_session_store as _SS
        return _SS
    except Exception:
        return None

