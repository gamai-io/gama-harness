"""Extracted from gama_harness (_call_with_timeout) into gama_core.runtime.call_with_timeout; live harness context resolved at call time."""


def _call_with_timeout(harness, fn, seconds, default=None):
    """TIMEOUT_CALL_V1 (2026-11-29): call fn in a thread and NEVER wait longer than `seconds`.

    Why: /health with a valid token hung for 500+ s (MCP manager lock), so the UI showed
    'Server unavailable/offline' and every health check left a stuck thread.
    """
    h = harness
    threading = h.threading
    try:
        _box = {}

        def _w():
            try:
                _box["r"] = fn()
            except Exception as _e:
                _box["r"] = default
        _t = threading.Thread(target=_w, daemon=True)
        _t.start()
        _t.join(max(0.05, float(seconds)))
        return _box.get("r", default) if not _t.is_alive() else default
    except Exception:
        return default

