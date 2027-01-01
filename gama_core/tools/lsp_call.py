"""Extracted from gama_harness (_lsp_call) into gama_core.tools.lsp_call; live harness context resolved at call time."""


def _lsp_call(harness, fn, timeout, *a, **kw):
    """CORE_C_V1: call manager function in thread with hard timeout."""
    h = harness
    import concurrent.futures as _cfx
    _ex = _cfx.ThreadPoolExecutor(max_workers=1)
    try:
        _fut = _ex.submit(fn, *a, **kw)
        try:
            return (_fut.result(timeout=timeout), None)
        except _cfx.TimeoutError:
            _fut.cancel()
            return (None, 'timeout %ss' % int(timeout))
        except Exception as _e:
            return (None, '%s: %s' % (type(_e).__name__, str(_e)[:400]))
    finally:
        try:
            _ex.shutdown(wait=False)
        except Exception:
            pass
