"""Extracted from gama_harness (_work_notes_get) into gama_core.memory.work_notes_get; live harness context resolved at call time."""


def _work_notes_get(harness, sid):
    h = harness
    _WORK_NOTES_BY_SID = h._WORK_NOTES_BY_SID
    _WORK_NOTES_LOCK = h._WORK_NOTES_LOCK
    try:
        with _WORK_NOTES_LOCK:
            return list(_WORK_NOTES_BY_SID.get(str(sid or "")) or [])
    except Exception:
        return []

