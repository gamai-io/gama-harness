"""Extracted from gama_harness (gama_trace_html); live harness context resolved at call time."""


def trace_html(harness, sid):
    """TRACE_PAGE_V1: HTML view of the flow for a given sid (from log + session messages)."""
    h = harness
    LOG_PATH = h.LOG_PATH
    _re = h._re
    _sess_deque = h._sess_deque
    import html as _h
    _sid = str(sid or "")
    rows = []
    try:
        with open(LOG_PATH, encoding="utf-8", errors="replace") as _f:
            for _ln in _f:
                if _sid and _sid in _ln:
                    _m = _re.match(r"\d{4}-\d\d-\d\d (\d\d:\d\d:\d\d,\d+) (\w+)\s+(.*)", _ln)
                    if not _m:
                        continue
                    _t, _lvl, _msg = _m.groups()
                    _k = "info"
                    if "STEP" in _msg or "TOOL_EXEC" in _msg:
                        _k = "tool"
                    elif "LLM_CALL" in _msg:
                        _k = "llm"
                    elif "FASTPATH" in _msg or "GATE" in _msg or "COST" in _msg:
                        _k = "fast"
                    elif _lvl == "ERROR":
                        _k = "err"
                    rows.append((_t.split(" ")[0], _k, _msg[:260]))
    except Exception:
        pass
    msgs = []
    try:
        msgs = [(_m0.get("role"), str(_m0.get("content") or "")[:1500]) for _m0 in list(_sess_deque(_sid))[-8:]]
    except Exception:
        pass
    _css = ("body{font:15px/1.55 -apple-system,Segoe UI,Roboto,sans-serif;max-width:1000px;margin:24px auto;padding:0 16px;"
            "color:#17202a;background:#fbfcfd}h1{font-size:22px;margin:0 0 10px}.card{background:#fff;border:1px solid #e3e8ee;"
            "border-radius:10px;padding:12px 14px;margin:10px 0}table{width:100%;border-collapse:collapse;font-size:13.5px}"
            "th,td{text-align:left;padding:6px 8px;border-bottom:1px solid #eef2f6;vertical-align:top}"
            ".k{display:inline-block;padding:1px 7px;border-radius:999px;font-size:12px;font-weight:600}"
            ".k.tool{background:#e8f0fe;color:#1a56db}.k.llm{background:#f3e8ff;color:#7c3aed}"
            ".k.fast{background:#fff4e5;color:#b45309}.k.err{background:#fee2e2;color:#b91c1c}.k.info{background:#eef2f6;color:#475569}"
            ".ans{white-space:pre-wrap;background:#f8fafc;border-left:3px solid #94a3b8;padding:8px 10px;border-radius:6px}")
    _r = "".join("<tr><td><code>%s</code></td><td><span class='k %s'>%s</span></td><td>%s</td></tr>" % (
        _h.escape(a), b, b, _h.escape(c)) for a, b, c in rows)
    _msgs = "".join("<div style='margin:6px 0'><b>%s</b><div class='ans'>%s</div></div>" % (
        "Korisnik" if _r0 == "user" else "Harness", _h.escape(_c)) for _r0, _c in msgs)
    return ("<!doctype html><html lang=bs><meta charset=utf-8><title>Trace %s</title><style>%s</style>"
            "<h1>Tok zahtjeva</h1><div style='color:#5b6b7b;font-size:13px'>sid <code>%s</code></div>"
            "<div class=card><b>Razgovor</b>%s</div>"
            "<div class=card><b>Timeline (%d)</b><table><tr><th>Vrijeme</th><th>Tip</th><th>Događaj</th></tr>%s</table></div>"
            "</html>") % (_h.escape(_sid), _css, _h.escape(_sid), _msgs or "(nema poruka)", len(rows),
                          _r or "<tr><td colspan=3>(nema zapisa)</td></tr>")


