"""Extracted from gama_harness (_semcache_bounded) into gama_core.llm.semcache_bounded; live harness context resolved at call time."""


def _semcache_bounded(harness, fn, *a, **kw):
    """SEMCACHE_BOUNDED_V1 (2026-10-22): semcache is a best-effort cache. Its embedding
    (gama_semcache._embed -> gama_embed_worker, 150s x 3 retry x 2 URL) can block
    /chat hot path BEFORE the agent and AFTER the response, so p95 jumps to 180s+rep.
    Hard wall-clock cap; on timeout return None (cache miss) and don't touch the response."""
    h = harness
    log = h.log
    os = h.os
    threading = h.threading
    try:
        _to = float(os.environ.get('GAMA_SEMCACHE_CALL_TIMEOUT', '0.4'))
    except Exception:
        _to = 5.0
    _bo = {}

    def _w():
        try:
            _bo['r'] = fn(*a, **kw)
        except Exception as _e:
            _bo['e'] = _e
    _t = threading.Thread(target=_w, daemon=True)
    _t.start()
    _t.join(_to)
    if _t.is_alive():
        try:
            log('SEMCACHE_BOUNDED_V1: preskocen (embed > %.1fs) fn=%s' % (_to, getattr(fn, '__name__', '?')))
        except Exception:
            pass
        return None
    if 'e' in _bo:
        try:
            log('SEMCACHE_BOUNDED_V1 greska: %s' % str(_bo['e'])[:140], 'warn')
        except Exception:
            pass
        return None
    return _bo.get('r')
