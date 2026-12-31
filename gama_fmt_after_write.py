"""Extracted from gama_harness (gama_fmt_after_write); live harness context resolved at call time."""


def fmt_after_write(harness, path):
    """{formatter, changed, ms, ok} or None; never throws, timeout 10s."""
    h = harness
    WORKDIR = h.WORKDIR
    _fmt_should_skip = h._fmt_should_skip
    _gama_fmt = h._gama_fmt
    os = h.os
    threading = h.threading
    try:
        if str(os.environ.get("GAMA_FORMAT_EXT", "0")).strip().lower() not in ("1", "true", "on", "yes"):
            if not os.path.abspath(str(path)).startswith(os.path.abspath(WORKDIR) + os.sep):
                return {"formatter": "skipped", "changed": False, "ms": 0, "ok": True,
                        "reason": "FORMAT_SCOPE_V2 (vanjski repo)"}
    except Exception:
        pass
    if _fmt_should_skip(path):
        return {"formatter": "skipped", "changed": False, "ms": 0, "ok": True,
                "reason": "FMT_SKIP_BIG_REPO_V1"}
    _m = _gama_fmt()
    if not _m:
        return None
    _box = {}

    def _work():
        try:
            _box["r"] = _m.format_file(str(path))
        except Exception as _e:
            _box["r"] = {"ok": False, "formatter": "none", "changed": False, "ms": 0,
                         "error": "%s: %s" % (type(_e).__name__, str(_e)[:120])}

    try:
        _t = threading.Thread(target=_work, daemon=True)
        _t.start()
        _t.join(10)
    except Exception:
        pass
    _r = _box.get("r")
    if not isinstance(_r, dict):
        return {"formatter": "none", "changed": False, "ms": 10000, "ok": False, "error": "timeout"}
    _o = {"formatter": _r.get("formatter") or "none",
          "changed": bool(_r.get("changed")),
          "ms": int(_r.get("ms") or 0),
          "ok": bool(_r.get("ok"))}
    if not _o["ok"]:
        _o["error"] = str(_r.get("error") or _r.get("reason") or "")[:200]
    if str(os.environ.get("GAMA_FMT_LINT", "0")).lower() in ("1", "true", "on", "yes"):
        try:
            _b2 = {}

            def _lint():
                _b2["iss"] = _m.lint_file(str(path))

            _t2 = threading.Thread(target=_lint, daemon=True)
            _t2.start()
            _t2.join(10)
            _iss = _b2.get("iss") or []
            _o["lint"] = {"count": len(_iss), "issues": _iss[:10]}
        except Exception:
            pass
    return _o


