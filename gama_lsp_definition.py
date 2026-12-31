"""Extracted from gama_harness (gama_lsp_definition); live harness context resolved at call time."""


def lsp_definition(harness, args):
    """LSP_TOOLS_V1: find_symbol -> fallback find_declaration (regex with 1 group)."""
    h = harness
    _lsp_ast_rows = h._lsp_ast_rows
    _lsp_clean = h._lsp_clean
    _lsp_grep_rows = h._lsp_grep_rows
    _lsp_guard = h._lsp_guard
    _lsp_outside = h._lsp_outside
    _lsp_rel = h._lsp_rel
    _lsp_req = h._lsp_req
    _lsp_should_fallback = h._lsp_should_fallback
    _lsp_sym_rows = h._lsp_sym_rows
    _re = h._re
    _a = args if isinstance(args, dict) else {}
    _s = str(_a.get("symbol") or "").strip()
    if not _s:
        return {"ok": False, "err": "symbol je obavezan"}
    _body = bool(_a.get("body"))
    _file = str(_a.get("file") or "").strip()
    _ms = 0
    _abs = ""
    if _file:
        _abs, _err = _lsp_guard(_file)
        if _err:
            return {"ok": False, "err": _err}
        _file = _lsp_rel(_abs)
    _req = {"name_path_pattern": _s, "include_body": _body}
    if _file:
        _req["relative_path"] = _file
    else:
        _req["substring_matching"] = True
    if _abs and _lsp_outside(_abs):
        ok, data, ms, err = False, None, 0, "outside project (fast fallback)"
    else:
        ok, data, ms, err = _lsp_req("find_symbol", _req)
    _ms += ms
    rows = _lsp_sym_rows(data, 20) if ok else []
    if rows:
        r = dict(rows[0])
        r.update({"ok": True, "ms": _ms, "via": "serena/find_symbol"})
        return r
    if _abs and (_lsp_outside(_abs) or _lsp_should_fallback(err) or not ok):
        _fb = _lsp_ast_rows(_abs, _s, _body) if _abs.endswith(".py") else []
        _kind = "ast"
        if not _fb:
            _fb = _lsp_grep_rows(_s, _abs, _body, 10)
            _kind = "grep"
        if _fb:
            r = dict(_fb[0])
            r.update({"ok": True, "ms": _ms, "via": "fallback", "fallback": _kind})
            return r
    if not _file:
        return {"ok": False, "err": "no definition for '%s' (send file for find_declaration fallback)" % _s,
                "ms": _ms}
    if not ok:
        return {"ok": False, "err": err or ("nema definicije za '%s'" % _s), "ms": _ms}
    _rx = "(%s)\\b" % _re.escape(_s)
    ok2, data2, ms2, err2 = _lsp_req("find_declaration",
                                     {"relative_path": _file, "regex": _rx, "include_body": _body})
    _ms += ms2
    if ok2 and isinstance(data2, dict):
        _f = _lsp_clean(data2.get("relative_path") or _file)
        bl = data2.get("body_location") or {}
        try:
            st = int(bl.get("start_line", -1))
            en = int(bl.get("end_line", st))
        except Exception:
            st = -1
            en = -1
        if _f:
            out = {"ok": True, "name_path": data2.get("name_path") or _s, "kind": data2.get("kind"),
                   "file": _f, "line": (st + 1) if st >= 0 else None, "end_line": (en + 1) if en >= 0 else None,
                   "ms": _ms, "via": "serena/find_declaration"}
            if _body and isinstance(data2.get("content"), str):
                out["body"] = data2["content"][:4000]
            return out
    if _abs and (_lsp_should_fallback(err2) or _lsp_outside(_abs)):
        _fb = _lsp_ast_rows(_abs, _s, _body) if _abs.endswith(".py") else []
        _kind = "ast"
        if not _fb:
            _fb = _lsp_grep_rows(_s, _abs, _body, 10)
            _kind = "grep"
        if _fb:
            r = dict(_fb[0])
            r.update({"ok": True, "ms": _ms, "via": "fallback", "fallback": _kind})
            return r
    return {"ok": False, "err": err2 or err or ("nema definicije za '%s'" % _s), "ms": _ms}


