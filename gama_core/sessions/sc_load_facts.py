"""Extracted from gama_harness (_sc_load_facts) into gama_core.sessions.sc_load_facts; live harness context resolved at call time."""


def _sc_load_facts(harness):
    h = harness
    WORKDIR = h.WORKDIR
    json = h.json
    os = h.os
    try:
        _p = os.path.join(WORKDIR, "config", "FACTS.json")
        with open(_p, encoding="utf-8") as _f:
            _d = json.load(_f)
        return _d if isinstance(_d, dict) else None
    except Exception:
        return None

