"""Extracted from gama_harness (_undo_persist_load) into gama_core.storage.undo_persist_load; live harness context resolved at call time."""


def _undo_persist_load(harness, sid):
    h = harness
    _undo_file = h._undo_file
    json = h.json
    os = h.os
    try:
        _fp = _undo_file(sid)
        if os.path.isfile(_fp):
            return json.load(open(_fp, "r", encoding="utf-8")) or []
    except Exception:
        pass
    return []

