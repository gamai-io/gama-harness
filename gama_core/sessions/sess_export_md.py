"""Extracted from gama_harness (_sess_export_md) into gama_core.sessions.sess_export_md; live harness context resolved at call time."""


def _sess_export_md(harness, sid):
    """SESSION_EXPORT_MD_V1: export transcript as portable Markdown (frontmatter + messages)."""
    h = harness
    _export_scrub_deep = h._export_scrub_deep
    _sess_export = h._sess_export
    json = h.json
    time = h.time
    _ex = _sess_export(sid)
    if not _ex.get("ok"):
        return _ex
    _meta = _ex.get("meta") or {}
    _title = str(_meta.get("title") or "Session").replace("\n", " ").strip() or "Session"
    _lines = ["# " + _title, "",
              "- **sid:** `%s`" % str(_ex.get("sid") or ""),
              "- **exported_at:** %s" % time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
              "- **messages:** %d" % int(_meta.get("n") or 0), "", "---", ""]
    for _m in _ex.get("session") or _ex.get("messages") or []:
        _role = str(_m.get("role") or "message")
        _who = {"user": "User", "assistant": "Assistant", "system": "System", "tool": "Tool"}.get(_role, _role.title())
        _content = _m.get("content")
        if not isinstance(_content, str):
            try:
                _content = json.dumps(_content, ensure_ascii=False, default=str)
            except Exception:
                _content = str(_content)
        _lines.append("## " + _who)
        _lines.append("")
        _lines.append(_export_scrub_deep(_content or ""))
        _lines.append("")
    _md = "\n".join(_lines).rstrip() + "\n"
    return {"ok": True, "sid": _ex.get("sid"), "format": "markdown",
            "markdown": _md, "meta": _meta}

