"""Extracted from gama_harness (_ev_worker) into gama_core.runtime.ev_worker; live harness context resolved at call time."""


def _ev_worker(harness):
    h = harness
    _EVQ = h._EVQ
    requests = h.requests
    import queue as _q
    while True:
        it = _EVQ.get()
        try:
            if requests: requests.post("http://127.0.0.1:7123/event", json=it, timeout=2)
        except Exception:
            pass

