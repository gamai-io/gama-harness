"""Extracted from gama_harness (_lsp_sym_rows) into gama_core.tools.lsp_sym_rows; live harness context resolved at call time."""


def _lsp_sym_rows(harness, data, maxn=200):
    """Normalizuj find_symbol pogotke -> [{name_path,kind,file,line,end_line}] (1-based linije)."""
    h = harness
    _lsp_clean = h._lsp_clean
    out = []
    if isinstance(data, dict):
        data = data.get("symbols") or data.get("results") or ([data] if data.get("name_path") else [])
    if not isinstance(data, list):
        return out
    for it in data:
        if not isinstance(it, dict):
            continue
        f = _lsp_clean(it.get("relative_path") or it.get("file") or "")
        if not f:
            continue
        bl = it.get("body_location") or {}
        try:
            st = int(bl.get("start_line", -1))
            en = int(bl.get("end_line", st))
        except Exception:
            st = -1
            en = -1
        row = {"name_path": it.get("name_path"), "kind": it.get("kind"), "file": f,
               "line": (st + 1) if st >= 0 else None, "end_line": (en + 1) if en >= 0 else None}
        if it.get("info"):
            row["info"] = str(it.get("info"))[:400]
        if isinstance(it.get("content"), str):
            row["body"] = it["content"][:4000]
        out.append(row)
        if len(out) >= maxn:
            break
    return out

