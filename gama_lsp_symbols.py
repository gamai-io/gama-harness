"""Extracted from gama_harness (gama_lsp_symbols); live harness context resolved at call time."""


def lsp_symbols(harness, args):
    """LSP_TOOLS_V1: find_symbol (without /dist/), with fallback to candidates from max_matches error."""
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
    json = h.json
    _a = args if isinstance(args, dict) else {}
    _q = str(_a.get("query") or "").strip()
    if not _q:
        return {"ok": False, "err": "query je obavezan"}
    try:
        _max = max(1, min(200, int(_a.get("max") or 20)))
    except Exception:
        _max = 20
    _file = str(_a.get("file") or "").strip()
    _abs = ""
    if _file:
        _abs, _err = _lsp_guard(_file)
        if _err:
            return {"ok": False, "err": _err}
        _file = _lsp_rel(_abs)
    _req = {"name_path_pattern": _q, "include_body": bool(_a.get("body")),
            "substring_matching": bool(_a.get("substring")) or (not _file), "max_matches": _max}
    if _file:
        _req["relative_path"] = _file
    try:
        _depth = int(_a.get("depth") or 0)
        if _depth > 0:
            _req["depth"] = _depth
    except Exception:
        pass
    if _abs and _lsp_outside(_abs):
        ok, data, ms, err = False, None, 0, "outside project (fast fallback)"
    else:
        ok, data, ms, err = _lsp_req("find_symbol", _req)
    if ok:
        syms = _lsp_sym_rows(data, _max)
        if syms:
            return {"ok": True, "count": len(syms), "symbols": syms, "ms": ms, "via": "serena/find_symbol"}
    _m = _re.search(r"Matched\s+(\d+)\s*>\s*max_matches", err or "")
    if _m:
        _txt = (err or "").split("\n", 1)[1] if "\n" in (err or "") else ""
        _cand = {}
        if _txt.strip().startswith("{"):
            try:
                _cand = json.loads(_txt)
            except Exception:
                _cand = {}
        _rows = []
        for _f, _names in (_cand or {}).items():
            _cf = _lsp_clean(_f)
            if not _cf:
                continue
            for _n in (_names or []):
                _rows.append({"name_path": _n, "file": _cf, "kind": None})
                if len(_rows) >= _max:
                    break
            if len(_rows) >= _max:
                break
        if _rows:
            return {"ok": True, "count": len(_rows), "symbols": _rows, "candidates": True,
                    "matched": int(_m.group(1)), "ms": ms, "via": "serena/find_symbol(candidates)"}
    if _abs and (_lsp_outside(_abs) or _lsp_should_fallback(err) or not ok):
        _fb = _lsp_ast_rows(_abs, _q, bool(_a.get("body"))) if _abs.endswith(".py") else []
        _kind = "ast"
        if not _fb:
            _fb = _lsp_grep_rows(_q, _abs, bool(_a.get("body")), _max)
            _kind = "grep"
        if _fb:
            return {"ok": True, "count": len(_fb), "symbols": _fb[:_max], "ms": ms,
                    "via": "fallback", "fallback": _kind}
    if ok:
        return {"ok": False, "err": "no symbols for: %s" % _q, "ms": ms}
    return {"ok": False, "err": err or "find_symbol nije uspio", "ms": ms}


