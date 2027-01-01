"""Extracted from gama_harness (_sess_export_html) into gama_core.sessions.sess_export_html; live harness context resolved at call time."""


def _sess_export_html(harness, sid, title=None):
    """SESSION_EXPORT_HTML_V1: standalone safe HTML export (escaped, CSP, no scripts, deep-scrubbed)."""
    h = harness
    _export_scrub_deep = h._export_scrub_deep
    _sess_export = h._sess_export
    _ex = _sess_export(sid)
    if not _ex.get("ok"):
        return _ex
    try:
        import gama_export_html as _EH
        _msgs = _export_scrub_deep(_ex.get("session") or _ex.get("messages") or [])
        _ex2 = dict(_ex)
        _ex2["messages"] = _msgs
        return _EH.export_html(_ex2, title=title)
    except Exception as _ehe:
        return {"ok": False, "err": "html export: %s" % str(_ehe)[:160]}

