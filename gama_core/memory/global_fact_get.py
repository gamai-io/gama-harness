"""Extracted from gama_harness (_global_fact_get) into gama_core.memory.global_fact_get; live harness context resolved at call time."""


def _global_fact_get(harness):
    h = harness
    _GLOBAL_FACTS_F = h._GLOBAL_FACTS_F
    _GLOBAL_FACTS_LOCK = h._GLOBAL_FACTS_LOCK
    json = h.json
    os = h.os
    try:
        import gama_session as _GSGg
        _GSGg.migrate_json(_GLOBAL_FACTS_F, 'global')
        _gv = _GSGg.facts('', include_global=True, history=False)
        if _gv:
            return list(_gv)
    except Exception:
        pass
    try:
        if os.path.isfile(_GLOBAL_FACTS_F):
            with _GLOBAL_FACTS_LOCK:
                h._GLOBAL_FACTS = json.load(open(_GLOBAL_FACTS_F, encoding='utf-8'))
        return list(h._GLOBAL_FACTS)[-300:]
    except Exception:
        return []
