"""Extracted from gama_harness (_sc_candidate) into gama_core.sessions.sc_candidate; live harness context resolved at call time."""


def _sc_candidate(harness, name, text):
    h = harness
    _SC_CANDIDATES = h._SC_CANDIDATES
    _SC_LOCK = h._SC_LOCK
    log = h.log
    try:
        with _SC_LOCK:
            _SC_CANDIDATES[name] = int(_SC_CANDIDATES.get(name) or 0) + 1
        log("STRUCTURED_SHORTCIRCUIT_V1 candidate=%s text=%s" % (name, str(text or "")[:120]))
    except Exception:
        pass

