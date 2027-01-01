"""Extracted from gama_harness (gama_lsp_grep_rows); live harness context resolved at call time."""


def lsp_grep_rows(harness, symbol, path=None, body=False, maxn=30):
    """Fallback za ostale jezike: fs-grep po def|func|class|function <ime>."""
    h = harness
    _LSP_FB_MAXFILES = h._LSP_FB_MAXFILES
    _LSP_FB_SKIP = h._LSP_FB_SKIP
    _LSP_PROJ = h._LSP_PROJ
    _lsp_ret_path = h._lsp_ret_path
    _re = h._re
    os = h.os
    _sym = str(symbol or "").split("/")[-1]
    if not _sym:
        return []
    try:
        rx = _re.compile(r"^\s*(?:async\s+def|def|class|func|function|const|let|var|public|private|protected|static|export)\s+[^\n]*?\b%s\b" % _re.escape(_sym))
    except Exception:
        return []
    files = []
    if path and os.path.isfile(path):
        files = [path]
    else:
        roots = [path] if path and os.path.isdir(path) else [_LSP_PROJ, "/tmp", "/tmp/repotest"]
        seen = set()
        for _r in roots:
            if not _r or not os.path.isdir(_r):
                continue
            try:
                for dp, dn, fn in os.walk(_r):
                    dn[:] = [d for d in dn if d not in _LSP_FB_SKIP]
                    for f in fn:
                        if f.endswith((".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".c", ".cpp", ".h", ".php", ".rb", ".sh")):
                            fp = os.path.join(dp, f)
                            if fp not in seen:
                                seen.add(fp)
                                files.append(fp)
                    if len(files) >= _LSP_FB_MAXFILES:
                        break
            except Exception:
                continue
            if len(files) >= _LSP_FB_MAXFILES:
                break
    rows = []
    for fp in files[:_LSP_FB_MAXFILES]:
        try:
            with open(fp, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except Exception:
            continue
        for i, ln in enumerate(lines, 1):
            if not rx.search(ln):
                continue
            kind = "Class" if _re.match(r"^\s*(?:export\s+)?class\b", ln) else "Function"
            row = {"name_path": _sym, "kind": kind, "file": _lsp_ret_path(fp), "line": i, "end_line": None}
            if body:
                row["body"] = "".join(lines[i - 1: i + 40])
            rows.append(row)
            if len(rows) >= maxn:
                return rows
    return rows


