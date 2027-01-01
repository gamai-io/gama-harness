"""Extracted from gama_harness (_chat_hist_save) into gama_core.sessions.chat_hist_save; live harness context resolved at call time."""


def _chat_hist_save(harness, sid, text, say):
    """CHAT_HIST_EARLY_V1: even early fastpath/recall answers must enter session history.
    Before, recall_none / explain / model-info routes returned _http_json before HIST_CENTRAL_V1
    so the next 'go'/'continue' saw hist=0 (context was lost from the start)."""
    h = harness
    _hist_record = h._hist_record
    _hist_user_text = h._hist_user_text
    _sess_persist = h._sess_persist
    try:
        if not str(sid or "").strip():
            return
        _utext = _hist_user_text(text)
        if not str(_utext or "").strip():
            return
        if str(_utext).strip().lower().startswith("/clear"):
            return
        _sayv = str(say or "").strip()
        if not _sayv:
            return
        _hist_record(sid, _utext, _sayv)  # HIST_UPSERT_V2: no duplicate pairs
        try:
            _sess_persist()
        except Exception:
            pass
    except Exception:
        pass

