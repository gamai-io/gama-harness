"""Extracted from gama_harness (_ponuda_hist_recent) into gama_core.business.ponuda_hist_recent; live harness context resolved at call time."""


def _ponuda_hist_recent(harness, n=2):
    h = harness
    _PONUDA_HIST = h._PONUDA_HIST
    _PONUDA_HIST_LOCK = h._PONUDA_HIST_LOCK
    _ponuda_hist_key = h._ponuda_hist_key
    _ponuda_hist_load = h._ponuda_hist_load
    _ponuda_hist_load()
    with _PONUDA_HIST_LOCK:
        _rows = [dict(x) for x in _PONUDA_HIST]
    _seen, _out = set(), []
    for _r in reversed(_rows):
        _k = _ponuda_hist_key(_r)
        if _k in _seen:
            continue
        _seen.add(_k)
        _out.append(_r)
        if len(_out) >= n:
            break
    return list(reversed(_out))

