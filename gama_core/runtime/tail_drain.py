"""Extracted from gama_harness (_tail_drain) into gama_core.runtime.tail_drain; live harness context resolved at call time."""


def _tail_drain(harness, timeout=None):
    h = harness
    _TAIL_Q = h._TAIL_Q
    time = h.time
    try:
        _t0 = time.time()
        while _TAIL_Q.unfinished_tasks:
            if timeout is not None and (time.time() - _t0) >= timeout:
                return False
            time.sleep(0.02)
        return True
    except Exception:
        return False

