"""Extracted from gama_harness (gama_rf_check); live harness context resolved at call time."""


def rf_check(harness, path):
    """RF_DIAG_V1: deterministic diagnostics after .py change (syntax + ruff E9,F).

    Without LSP server: cold pyright on a small file can wait 20 s and return "clean" even when it isn't
    (measured). ruff + compile are <1 s and catch syntax, undefined names (F821), duplicate
    imports (F811) — exactly the errors made during refactoring.
    Returns list of strings ("file:line: message") or None (not applicable).
    """
    h = harness
    _RF_CACHE = h._RF_CACHE
    _RF_CACHE_LOCK = h._RF_CACHE_LOCK
    _review_under_root = h._review_under_root
    os = h.os
    subprocess = h.subprocess
    try:
        _p = os.path.abspath(str(path or ""))
        if not _p.lower().endswith(".py"):
            return None
        if not os.path.isfile(_p):
            return None
        if not _review_under_root(_p):
            return None
        _st = os.stat(_p)
        if _st.st_size > 400 * 1024:   # RF_SKIP_BIG_V1: monolith is not checked
            return None
        _key = (_p, int(_st.st_mtime_ns), int(_st.st_size))
        with _RF_CACHE_LOCK:
            if _key in _RF_CACHE:
                return _RF_CACHE[_key]
        _errs = []
        try:
            _src = open(_p, "r", encoding="utf-8", errors="replace").read()
            if ("{{" not in _src) and ("{%" not in _src):
                compile(_src, _p, "exec")
        except SyntaxError as _se:
            _errs.append("%s:%s: SyntaxError: %s" % (os.path.basename(_p), getattr(_se, "lineno", "?"),
                                                     str(getattr(_se, "msg", _se))[:120]))
        except Exception:
            pass
        if not _errs:
            try:
                import shutil as _sh2
                _ruff = _sh2.which("ruff") or ("/usr/local/bin/ruff" if os.path.exists("/usr/local/bin/ruff") else "")
                if _ruff:
                    _pr = subprocess.run([_ruff, "check", "--select", "E9,F", "--output-format", "concise",
                                          "--no-cache", "--quiet", _p],
                                         capture_output=True, text=True, timeout=10)
                    for _ln in (_pr.stdout or "").splitlines():
                        _ln = _ln.strip()
                        if not _ln or _ln.lower().startswith("found "):
                            continue
                        _errs.append(_ln[:180])
                        if len(_errs) >= 6:
                            break
            except Exception:
                pass
        with _RF_CACHE_LOCK:
            _RF_CACHE[_key] = _errs[:6]
            if len(_RF_CACHE) > 400:
                for _k in list(_RF_CACHE)[:200]:
                    _RF_CACHE.pop(_k, None)
        return _RF_CACHE[_key]
    except Exception:
        return None


