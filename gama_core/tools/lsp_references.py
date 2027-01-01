"""Extracted from gama_harness (gama_lsp_references); live harness context resolved at call time."""


def lsp_references(harness, args):
    """LSP_TOOLS_V1: find_referencing_symbols (file = DEFINITION file)."""
    h = harness
    _lsp_ast_rows = h._lsp_ast_rows
    _lsp_clean = h._lsp_clean
    _lsp_grep_refs = h._lsp_grep_refs
    _lsp_guard = h._lsp_guard
    _lsp_outside = h._lsp_outside
    _lsp_rel = h._lsp_rel
    _lsp_req = h._lsp_req
    _lsp_ret_path = h._lsp_ret_path
    _lsp_should_fallback = h._lsp_should_fallback
    _lsp_sym_rows = h._lsp_sym_rows
    _re = h._re
    _a = args if isinstance(args, dict) else {}
    _s = str(_a.get("symbol") or "").strip()
    if not _s:
        return {"ok": False, "err": "symbol je obavezan"}
    try:
        _mc = max(1000, min(200000, int(_a.get("max_chars") or 20000)))
    except Exception:
        _mc = 20000
    _file = str(_a.get("file") or "").strip()
    _ms = 0
    _name = _s
    _abs = ""
    if _file:
        _abs, _err = _lsp_guard(_file)
        if _err:
            return {"ok": False, "err": _err}
        _file = _lsp_rel(_abs)
    else:
        ok0, d0, ms0, _e0 = _lsp_req("find_symbol",
                                     {"name_path_pattern": _s, "substring_matching": True, "max_matches": 5})
        _ms += ms0
        rows = _lsp_sym_rows(d0, 5) if ok0 else []
        if not rows:
            return {"ok": False, "err": "no definition for '%s' (send file)" % _s, "ms": _ms}
        _file = rows[0]["file"]
        _name = rows[0].get("name_path") or _s
    if _abs and _lsp_outside(_abs):
        _dl = None
        if _abs.endswith(".py"):
            _dr = _lsp_ast_rows(_abs, _s)
            _dl = _dr[0]["line"] if _dr else None
        _refs = _lsp_grep_refs(_s, _abs, _dl, def_file=_abs)
        return {"ok": True, "count": len(_refs), "refs": _refs, "symbol": _s, "file": _lsp_ret_path(_abs),
                "ms": _ms, "via": "fallback", "fallback": "grep"}
    ok, data, ms, err = _lsp_req("find_referencing_symbols",
                                 {"name_path": _name, "relative_path": _file, "max_answer_chars": _mc})
    _ms += ms
    if _abs and (not ok or _lsp_should_fallback(err) or _lsp_outside(_abs)):
        _dl = None
        if _abs.endswith(".py"):
            _dr = _lsp_ast_rows(_abs, _s)
            _dl = _dr[0]["line"] if _dr else None
        _refs = _lsp_grep_refs(_s, _abs, _dl, def_file=_abs)
        return {"ok": True, "count": len(_refs), "refs": _refs, "symbol": _s, "file": _lsp_ret_path(_abs),
                "ms": _ms, "via": "fallback", "fallback": "grep"}
    if not ok:
        return {"ok": False, "err": err or "reference nisu uspjele", "ms": _ms}
    refs = []
    if isinstance(data, dict):
        for _f, _kinds in data.items():
            _cf = _lsp_clean(_f)
            if not _cf or not isinstance(_kinds, dict):
                continue
            for _kind, _items in _kinds.items():
                for _it in (_items or []):
                    if not isinstance(_it, dict):
                        continue
                    bl = _it.get("body_location") or {}
                    _snip = str(_it.get("content_around_reference") or "")
                    # REF_LINE_V1: serena snippet broji linije 0-based (" >1346: ...") -> tacna linija = N+1
                    _mr = _re.search(r">\s*(\d+):", _snip)
                    if _mr:
                        _l = int(_mr.group(1)) + 1
                    else:
                        try:
                            _l = int(bl.get("start_line", -1)) + 1
                        except Exception:
                            _l = None
                    refs.append({"file": _cf, "kind": _kind, "name_path": _it.get("name_path"),
                                 "line": _l, "snippet": _snip[-300:] if _snip else ""})
                    if len(refs) >= 300:
                        break
    out = {"ok": True, "count": len(refs), "refs": refs, "symbol": _name, "file": _file,
           "ms": _ms, "via": "serena/find_referencing_symbols"}
    if not refs and isinstance(data, dict) and data.get("text"):
        out["note"] = str(data.get("text"))[:300]
    return out


