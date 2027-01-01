"""Extracted from gama_harness (_journal_reset) into gama_core.storage.journal_reset; live harness context resolved at call time."""


def _journal_reset(harness):
    h = harness
    _EDIT_JOURNAL = h._EDIT_JOURNAL
    try:
        with _EDIT_JOURNAL.lock:
            _EDIT_JOURNAL.items = []
    except Exception:
        pass

