"""Extracted from gama_harness (_ct_restore) into gama_core.storage.ct_restore; live harness context resolved at call time."""


def _ct_restore(harness, items):
    """CHANGES_V1: restore files to 'before'. Conflict guard: current sha MUST == after_sha."""
    h = harness
    _ct_max_bytes = h._ct_max_bytes
    _ct_safe_path = h._ct_safe_path
    _ct_shutil = h._ct_shutil
    _sha256_file = h._sha256_file
    os = h.os
    _items = [f for f in (items or []) if isinstance(f, dict) and f.get("path")]
    _conf = []
    for _f in _items:
        _rp = _ct_safe_path(_f.get("path"))
        if not _rp:
            _conf.append({"path": _f.get("path"), "reason": "path not allowed"})
            continue
        _cur = _sha256_file(_rp) if os.path.isfile(_rp) else None
        if not _f.get("after_sha") and _f.get("too_big"):
            _conf.append({"path": _rp, "reason": "undo not saved (file >%d MB)"
                                                 % int(_ct_max_bytes() // (1024 * 1024))})
            continue
        if _cur != _f.get("after_sha"):
            _conf.append({"path": _rp, "reason": "file changed after the change",
                          "sha_now": _cur, "sha_expected": _f.get("after_sha")})
    if _conf:
        return {"ok": False, "conflict": True, "restored": [], "removed": [], "conflicts": _conf}
    _rest, _rem = [], []
    for _f in _items:
        _rp = _ct_safe_path(_f.get("path"))
        try:
            if _f.get("existed"):
                _bp = _f.get("before_path")
                if not _bp or not os.path.isfile(_bp):
                    _conf.append({"path": _rp, "reason": ("undo nije snimljen (prevelik ili preskocen)"
                                                          if _f.get("too_big") else "before backup nedostaje")})
                    continue
                _ct_shutil.copyfile(_bp, _rp)
                if _sha256_file(_rp) != _f.get("before_sha"):
                    _conf.append({"path": _rp, "reason": "sha after revert does not match"})
                else:
                    _rest.append(_rp)
            else:
                if os.path.isfile(_rp):
                    os.remove(_rp)
                    _rem.append(_rp)
        except Exception as _e:
            _conf.append({"path": _rp, "reason": str(_e)[:140]})
    return {"ok": not _conf, "conflict": bool(_conf), "restored": _rest, "removed": _rem, "conflicts": _conf}

