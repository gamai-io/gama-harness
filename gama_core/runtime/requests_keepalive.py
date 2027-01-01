"""requests import and optional thread-local keep-alive patching extracted from gama_harness.py (2027-01-01)."""
import os


def init_requests_keepalive(harness):
    h = harness
    try:
        import requests
    except Exception:
        requests = None
    h.requests = requests
    if requests is not None and str(os.environ.get("GAMA_KEEPALIVE", "1")).lower() not in ("0", "false", "off", "no"):
        try:
            import threading as _th_ka
            _KA = _th_ka.local()
            def _ka_sess():
                _s = getattr(_KA, "s", None)
                if _s is None:
                    _s = requests.Session()
                    _ad = requests.adapters.HTTPAdapter(pool_connections=16, pool_maxsize=32, max_retries=0)
                    _s.mount("http://", _ad); _s.mount("https://", _ad)
                    _KA.s = _s
                return _s
            requests.post = lambda *a, **k: _ka_sess().post(*a, **k)
            requests.get = lambda *a, **k: _ka_sess().get(*a, **k)
        except Exception:
            pass
    h._th_ka = locals().get("_th_ka")
    h._KA = locals().get("_KA")
    h._ka_sess = locals().get("_ka_sess")
