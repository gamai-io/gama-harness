"""Extracted from gama_harness (_no_progress_empty) into gama_core.validation.no_progress_empty; live harness context resolved at call time."""


def _no_progress_empty(harness, result):
    """Empty result = no new evidence (only ok/err/meta)."""
    h = harness
    _NO_PROGRESS_META_KEYS = h._NO_PROGRESS_META_KEYS
    try:
        if result is None:
            return True
        if isinstance(result, str):
            return not result.strip()
        if isinstance(result, (list, tuple)):
            return len(result) == 0
        if isinstance(result, dict):
            for k, v in result.items():
                if k in _NO_PROGRESS_META_KEYS:
                    continue
                if v not in (None, "", [], {}, 0, False):
                    return False
            return True
        return False
    except Exception:
        return False

