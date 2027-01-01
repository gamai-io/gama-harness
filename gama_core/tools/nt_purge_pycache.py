"""Extracted from gama_harness (_nt_purge_pycache) into gama_core.tools.nt_purge_pycache; live harness context resolved at call time."""


def _nt_purge_pycache(harness, root, maxn=200, budget_s=0.4, max_dirs=3000):
    """STALE_PYC_FIX_V1: delete __pycache__ under cwd before test (old .pyc can have the same
    size+mtime second as new source so Python sees the old version). Returns number deleted.
    PURGE_BUDGET_V1: time/per-dir limited so large /tmp doesn't block stream (was 8s)."""
    h = harness
    os = h.os
    time = h.time
    _n = 0
    _t0 = time.time()
    _seen = 0
    try:
        for _dp, _dn, _fn in os.walk(root):
            _seen += 1
            if _seen > max_dirs or (time.time() - _t0) > budget_s:
                break
            _dn[:] = [d for d in _dn if d not in (".git", "node_modules", ".venv", "venv", "dist", "build")]
            if os.path.basename(_dp) == "__pycache__":
                continue
            if "__pycache__" in _dn:
                _p = os.path.join(_dp, "__pycache__")
                try:
                    import shutil as _shp
                    _shp.rmtree(_p, ignore_errors=True)
                    _n += 1
                except Exception:
                    pass
                _dn.remove("__pycache__")
            if _n >= maxn:
                break
    except Exception:
        pass
    return _n

