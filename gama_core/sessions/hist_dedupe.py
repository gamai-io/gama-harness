"""Extracted from gama_harness (_hist_dedupe) into gama_core.sessions.hist_dedupe; live harness context resolved at call time."""


def _hist_dedupe(harness, msgs):
    """HIST_READ_DEDUPE_V1: remove consecutive duplicate PAIR (user+assistant) before sending to the model.

    Evidence (2026-11-30): the stop path and the handler could write the same turn twice; the model
    then saw two identical requests. This is a safety net on READ.
    """
    h = harness
    _hist_sig = h._hist_sig
    _m0 = [x for x in (msgs or []) if isinstance(x, dict)]
    _out, _i = [], 0
    while _i < len(_m0):
        _m = _m0[_i]
        if (str(_m.get("role") or "") == "user" and (_i + 3) < len(_m0)
                and str(_m0[_i + 1].get("role") or "") == "assistant"
                and str(_m0[_i + 2].get("role") or "") == "user"
                and str(_m0[_i + 3].get("role") or "") == "assistant"
                and _hist_sig(_m.get("content")) == _hist_sig(_m0[_i + 2].get("content"))
                and _hist_sig(_m0[_i + 1].get("content")) == _hist_sig(_m0[_i + 3].get("content"))):
            _out.append(_m)
            _out.append(_m0[_i + 1])
            _i += 4                      # preskoci dupli par (user+assistant)
            continue
        _out.append(_m)
        _i += 1
    return _out

