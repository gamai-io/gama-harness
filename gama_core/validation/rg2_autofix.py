"""Extracted from gama_harness (_rg2_autofix) into gama_core.validation.rg2_autofix; live harness context resolved at call time."""


def _rg2_autofix(harness, findings, file_map):
    """GAMA_AUTOFIX_AFTER_REVIEW=1: tacno 1 poziv autofix-a na prvom P1 fajlu (max 1 iteracija)."""
    h = harness
    _nt_autofix = h._nt_autofix
    _sha256_file = h._sha256_file
    log = h.log
    os = h.os
    if str(os.environ.get("GAMA_AUTOFIX_AFTER_REVIEW", "0")).lower() not in ("1", "true", "on", "yes"):
        return None
    _p1 = next((_f for _f in findings if _f.get("severity") == "P1"), None)
    if not _p1:
        return None
    _pth = _p1.get("path") or ""
    if not _pth or not os.path.isfile(_pth):
        return None
    try:
        _sha0 = _sha256_file(_pth)
        _af = _nt_autofix({"path": _pth, "max_iters": 1, "timeout": 60})
        _sha1 = _sha256_file(_pth)
        _chg = bool(_sha0 and _sha1 and _sha0 != _sha1)
        log("AUTOFIX_AFTER_REVIEW %s ok=%s fixed=%s changed=%s iters=%s" % (
            os.path.basename(_pth), _af.get("ok"), _af.get("fixed"), _chg, _af.get("iters")))
        return {"file": _pth, "ok": bool(_af.get("ok")), "fixed": bool(_af.get("fixed")),
                "changed": _chg, "iters": _af.get("iters"), "final_rc": _af.get("final_rc"),
                "lint_rc": _af.get("lint_rc")}
    except Exception as _ae:
        log("AUTOFIX_AFTER_REVIEW err: %s" % str(_ae)[:160], "warn")
        return {"file": _pth, "ok": False, "err": str(_ae)[:160]}

