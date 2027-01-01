"""Extracted from gama_harness (_rf_baseline) into gama_core.validation.rf_baseline; live harness context resolved at call time."""


def _rf_baseline(harness, path):
    """Return set of normalized errors that existed BEFORE the change (from undo journal)."""
    h = harness
    _EDIT_JOURNAL = h._EDIT_JOURNAL
    _rf_check_text = h._rf_check_text
    _rf_norm_err = h._rf_norm_err
    os = h.os
    try:
        _rp = os.path.realpath(str(path or ""))
        _before = None
        with _EDIT_JOURNAL.lock:
            for _it in reversed(list(_EDIT_JOURNAL.items or [])):
                try:
                    if os.path.realpath(str(_it.get("path") or "")) == _rp:
                        _before = str(_it.get("before") or "")
                        break
                except Exception:
                    continue
        if _before is None:
            return set()
        _errs = _rf_check_text(_before, path)
        return {_rf_norm_err(x) for x in _errs}
    except Exception:
        return set()

