"""Extracted from gama_harness (_work_notes_reset) into gama_core.memory.work_notes_reset; live harness context resolved at call time."""


def _work_notes_reset(harness, sid):
    h = harness
    _WORK_NOTES_BY_SID = h._WORK_NOTES_BY_SID
    _WORK_NOTES_LOCK = h._WORK_NOTES_LOCK
    try:
        with _WORK_NOTES_LOCK:
            _WORK_NOTES_BY_SID[str(sid or "")] = []
    except Exception:
        pass

