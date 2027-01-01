"""Extracted from gama_harness (_freeze_set) into gama_core.security.freeze_set; live harness context resolved at call time."""


def _freeze_set(harness, sid, paths):
    """Mark files as verified (tests passed) -> do not overwrite without reason."""
    h = harness
    _FROZEN = h._FROZEN
    _FROZEN_LOCK = h._FROZEN_LOCK
    _fh = h._fh
    os = h.os
    try:
        _fz_sid = str(sid or "")
        if not _fz_sid:
            # FREEZE_NO_DEFAULT_BUCKET_V1: without a sid, the global bucket must not be shared
            return
        with _FROZEN_LOCK:
            _d = _FROZEN.setdefault(_fz_sid, {})
            for p in (paths or []):
                if isinstance(p, str) and os.path.isfile(p):
                    _d[os.path.abspath(p)] = _fh(p)
            if len(_FROZEN) > 300:
                _FROZEN.pop(next(iter(_FROZEN)), None)
    except Exception:
        pass

