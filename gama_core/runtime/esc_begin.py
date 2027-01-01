"""Extracted from gama_harness (_esc_begin) into gama_core.runtime.esc_begin; live harness context resolved at call time."""


def _esc_begin(harness, out, text):
    """(allowed, reason). Biljezi pokusaj i razlog preskakanja (cap/already/local_tests_ok)."""
    h = harness
    _ESC_COUNT = h._ESC_COUNT
    _ESC_LOCK = h._ESC_LOCK
    _ESC_SKIPPED = h._ESC_SKIPPED
    _ESC_SPENT = h._ESC_SPENT
    _esc_est_usd = h._esc_est_usd
    _esc_limits = h._esc_limits
    _esc_req_id = h._esc_req_id
    _esc_used_usd = h._esc_used_usd
    _is_opencode_escalation = h._is_opencode_escalation
    _traj_test_ok = h._traj_test_ok
    _rid = _esc_req_id()
    _maxc, _maxu = _esc_limits()
    with _ESC_LOCK:
        _n = int(_ESC_COUNT.get(_rid) or 0)
    if _is_opencode_escalation(out):
        with _ESC_LOCK:
            _ESC_SKIPPED[_rid] = "already"
        return (False, "already")
    if _n >= _maxc:
        with _ESC_LOCK:
            _ESC_SKIPPED[_rid] = "cap"
        return (False, "cap")
    if _traj_test_ok(out):
        with _ESC_LOCK:
            _ESC_SKIPPED[_rid] = "local_tests_ok"
        return (False, "local_tests_ok")
    _spent = _esc_used_usd()
    if _maxu > 0 and (_spent + _esc_est_usd()) > _maxu:
        with _ESC_LOCK:
            _ESC_SKIPPED[_rid] = "cap"
        return (False, "cap")
    with _ESC_LOCK:
        _ESC_COUNT[_rid] = _n + 1
        _ESC_SPENT.setdefault(_rid, _spent)
    return (True, "")

