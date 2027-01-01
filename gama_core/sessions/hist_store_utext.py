"""Extracted from gama_harness (_hist_store_utext) into gama_core.sessions.hist_store_utext; live harness context resolved at call time."""


def _hist_store_utext(harness, sid, text):
    """ATTACH_HISTORY_V1: when /chat enriched the prompt with attachment notes, store the
    user's actual message in session history (not the injected PRILOZI/[Slika] blocks)."""
    h = harness
    _CHAT_HIST_CTX = h._CHAT_HIST_CTX
    try:
        _hc = _CHAT_HIST_CTX.get()
        if _hc and str(_hc[0]) == str(sid) and str(_hc[1] or "").strip():
            return str(_hc[1])
    except Exception:
        pass
    return str(text or "")

