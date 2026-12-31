"""Extracted from gama_harness (gama_lsp_overview); live harness context resolved at call time."""


def lsp_overview(harness, args):
    """LSP_TOOLS_V1: get_symbols_overview; if serena truncates -> truncated + counts."""
    h = harness
    _lsp_clean = h._lsp_clean
    _lsp_guard = h._lsp_guard
    _lsp_outside = h._lsp_outside
    _lsp_overview_rows = h._lsp_overview_rows
    _lsp_rel = h._lsp_rel
    _lsp_req = h._lsp_req
    _lsp_ret_path = h._lsp_ret_path
    _re = h._re
    json = h.json
    _a = args if isinstance(args, dict) else {}
    _file = str(_a.get("file") or "").strip()
    if not _file:
        return {"ok": False, "err": "file je obavezan"}
    _abs, _err = _lsp_guard(_file)
    if _err:
        return {"ok": False, "err": _err}
    _rel = _lsp_rel(_abs)
    if not _lsp_clean(_rel):
        return {"ok": False, "err": "dist/ ogledalo je filtrirano"}
    try:
        _mc = max(2000, min(400000, int(_a.get("max_chars") or 30000)))
    except Exception:
        _mc = 30000
    try:
        _depth = max(0, min(5, int(_a.get("depth") if _a.get("depth") is not None else 1)))
    except Exception:
        _depth = 1
    if _lsp_outside(_abs):
        ok, data, ms, err = False, None, 0, "outside project (fast fallback)"
    else:
        ok, data, ms, err = _lsp_req("get_symbols_overview",
                                     {"relative_path": _rel, "depth": _depth, "max_answer_chars": _mc})
    if _lsp_outside(_abs) or not ok:
        _rows = _lsp_overview_rows(_abs)
        _names = {}
        for _r in _rows:
            _names.setdefault(str(_r.get("kind") or "Other"), []).append(_r.get("name"))
        return {"ok": True, "file": _lsp_ret_path(_abs), "truncated": False,
                "counts": {k: len(v) for k, v in _names.items()},
                "names": {k: v[:2000] for k, v in _names.items()},
                "count": len(_rows), "ms": ms, "via": "fallback", "fallback": "ast" if _abs.endswith(".py") else "grep",
                "def_class_lines": len(_rows)}
    if not ok:
        return {"ok": False, "err": err or "overview nije uspio", "file": _rel, "ms": ms}
    counts = {}
    names = {}
    truncated = False
    if isinstance(data, dict) and isinstance(data.get("text"), str) and not any(isinstance(v, list) for v in data.values()):
        _txt = data["text"]
        truncated = "too long" in _txt.lower()
        _m = _re.search(r"Symbol counts by kind:\s*(\{.*\})", _txt, _re.S)
        if _m:
            try:
                counts = json.loads(_m.group(1))
            except Exception:
                counts = {}
        return {"ok": True, "file": _rel, "truncated": truncated, "counts": counts, "names": {},
                "count": sum(int(v or 0) for v in counts.values()) if counts else 0,
                "note": "response truncated (max_answer_chars); increase max_chars for names", "ms": ms}
    if isinstance(data, dict):
        for _k, _v in data.items():
            if _k == "ok":
                continue
            if isinstance(_v, list):
                names[str(_k)] = _v[:2000]
                counts[str(_k)] = len(_v)
    return {"ok": True, "file": _rel, "truncated": truncated, "counts": counts, "names": names,
            "count": sum(counts.values()), "ms": ms, "via": "serena/get_symbols_overview"}


