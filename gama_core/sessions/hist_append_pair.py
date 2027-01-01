"""Extracted from gama_harness (_hist_append_pair) into gama_core.sessions.hist_append_pair; live harness context resolved at call time."""


def _hist_append_pair(harness, sid, hist, utext, say, steps=None):
    """ATTACH_HISTORY_V1: append user+assistant to session history without duplicating the
    user prompt already stored by _hist_user_begin, using the original user text."""
    h = harness
    _hist_sig = h._hist_sig
    _hist_store_utext = h._hist_store_utext
    try:
        _u = _hist_store_utext(sid, utext)
        if not (hist and str(hist[-1].get("role") or "") == "user"
                and _hist_sig(hist[-1].get("content")) == _hist_sig(_u)):
            hist.append({"role": "user", "content": _u})
        _a = {"role": "assistant", "content": str(say or "")}
        if steps is not None:
            _a["steps"] = steps
        hist.append(_a)
    except Exception:
        pass

