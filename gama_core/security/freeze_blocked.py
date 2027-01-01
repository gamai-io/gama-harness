"""Extracted from gama_harness (_freeze_blocked) into gama_core.security.freeze_blocked; live harness context resolved at call time."""


def _freeze_blocked(harness, sid, path, args):
    """Return a dict block if the file is verified and there is no explicit reason for a change."""
    h = harness
    _FROZEN = h._FROZEN
    _FROZEN_LOCK = h._FROZEN_LOCK
    _fh = h._fh
    os = h.os
    try:
        if str(os.environ.get("GAMA_FREEZE", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if isinstance(args, dict) and (args.get("force") is True or args.get("reason")):
            return None
        _p = os.path.abspath(str(path or ""))
        _fz_sid2 = str(sid or "")
        if not _fz_sid2:
            return None
        with _FROZEN_LOCK:
            _d = _FROZEN.get(_fz_sid2) or {}
            _h = _d.get(_p)
        if not _h:
            return None
        if _fh(_p) != _h:
            return None
        return {"ok": False, "err": ("FREEZE: `%s` je verifikovan (testovi prolaze) i ne mijenja se bez razloga. "
                                     "Ako izmjena treba, dodaj args.reason (kratko zasto) ili force=true."
                                     % os.path.basename(_p)),
                "gate": "freeze", "path": _p}
    except Exception:
        return None

