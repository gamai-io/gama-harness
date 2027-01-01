"""Extracted from gama_harness (_sc_p6_greeting) into gama_core.sessions.sc_p6_greeting; live harness context resolved at call time."""


def _sc_p6_greeting(harness, t, raw=None):
    h = harness
    _SC_P6_RE = h._SC_P6_RE
    _agent_first = h._agent_first
    try:
        if _agent_first():
            return None
    except Exception:
        pass
    if not _SC_P6_RE.match(t):
        return None
    return {"say": ("Zdravo! Tu sam. Mogu: screenshot i status remote, broj alata/modela, "
                    "novosti, čitanje fajlova i mailova, dokumente/slike, računanje (PDV 17%), "
                    "SQL i ponude. Šta treba?"), "kind": "greeting"}

