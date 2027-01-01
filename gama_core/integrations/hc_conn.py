"""Extracted from gama_harness (_hc_conn) into gama_core.integrations.hc_conn; live harness context resolved at call time."""


def _hc_conn(harness, host, port, timeout):
    h = harness
    _HC_POOL = h._HC_POOL
    socket = h.socket
    key = (host, port)
    s = _HC_POOL.get(key)
    if s is None:
        s = socket.create_connection((host, port), timeout=min(6, int(timeout)))
        try:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        _HC_POOL[key] = s
    return s

