"""Extracted from gama_harness (_p2_did_work) into gama_core.runtime.p2_did_work; live harness context resolved at call time."""


def _p2_did_work(harness, r2):
    """Whether P2 has already done the work (successful write/shell/test in the trajectory) — then NO
    fallback to monolith so changes are not applied twice."""
    h = harness
    _P2_WRITE_NAMES = h._P2_WRITE_NAMES
    try:
        _names = set(_P2_WRITE_NAMES) | {"shell", "run", "test_run"}
        for _x in ((r2 or {}).get("trajectory") or []):
            if not isinstance(_x, dict) or not _x.get("ok"):
                continue
            if str(_x.get("tool") or "") in _names:
                return True
    except Exception:
        pass
    return False

