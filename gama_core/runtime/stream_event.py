"""Extracted from gama_harness (_stream_event) into gama_core.runtime.stream_event; live harness context resolved at call time."""


def _stream_event(harness, d, sid=None):
    """Return event that may be sent to client, or None (STR01). sid=None -> unscoped."""
    h = harness
    _OC_SESS = h._OC_SESS
    _STREAM_BAD_TYPES = h._STREAM_BAD_TYPES
    _STREAM_OK_UNSCOPED = h._STREAM_OK_UNSCOPED
    _STREAM_UI_TYPES = h._STREAM_UI_TYPES
    _stream_oc_sid = h._stream_oc_sid
    _stream_strip = h._stream_strip
    time = h.time
    if not isinstance(d, dict):
        return None
    _t = str(d.get("type") or "").lower()
    if _t in _STREAM_BAD_TYPES:
        return None
    if _t in _STREAM_UI_TYPES:  # UI_EVENTS_V1: strukturirani live dogadjaji (scoped; args/cmd ostaju za UI)
        if not sid or str(d.get("sid") or "") != str(sid):
            return None
        _uev = _stream_strip(d)
        for _k in ("args", "cmd", "command"):
            if _k in d:
                _uev[_k] = d.get(_k)
        return _uev
    if "oc" in d:
        oc = d.get("oc")
        if not isinstance(oc, dict) or not sid:
            return None
        if str(oc.get("type") or "").lower() in _STREAM_BAD_TYPES:
            return None
        _osid = _stream_oc_sid(oc)
        _mine = ""
        try:
            _mine = str(_OC_SESS.get(str(sid)) or "")
        except Exception:
            _mine = ""
        if not _mine and str(sid).startswith("oc:"):
            _mine = str(sid)[3:]
        if not _mine or not _osid or _osid != _mine:
            return None
        return _stream_strip(oc)
    if not sid:
        if _t in _STREAM_OK_UNSCOPED:
            return {"type": d.get("type") or "status", "text": str(d.get("text") or "")[:300],
                    "ts": d.get("ts") or int(time.time())}
        return None
    if str(d.get("sid") or "") != str(sid):
        return None
    return _stream_strip(d)

