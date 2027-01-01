"""Extracted from gama_harness (_last_test_set) into gama_core.sessions.last_test_set; live harness context resolved at call time."""


def _last_test_set(harness, sid, cmd, ok, rc=None):
    h = harness
    _LAST_TEST = h._LAST_TEST
    _LAST_TEST_LOCK = h._LAST_TEST_LOCK
    time = h.time
    try:
        with _LAST_TEST_LOCK:
            _LAST_TEST[str(sid or "")] = {"cmd": str(cmd or "")[:200], "ok": bool(ok), "rc": rc, "ts": time.time()}
    except Exception:
        pass

