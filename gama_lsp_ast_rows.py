"""Extracted from gama_harness (gama_lsp_ast_rows); live harness context resolved at call time."""


def lsp_ast_rows(harness, path, symbol, body=False):
    """Fallback for .py: ast finds def/class with name (or last part of name_path)."""
    h = harness
    _lsp_ret_path = h._lsp_ret_path
    import ast as _ast
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as _f:
            src = _f.read()
        tree = _ast.parse(src)
    except Exception:
        return []
    _sym = str(symbol or "")
    _leaf = _sym.split("/")[-1]
    rows = []
    _parents = {}

    def _walk(node, prefix):
        for ch in _ast.iter_child_nodes(node):
            nm = getattr(ch, "name", None)
            if isinstance(ch, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)) and nm:
                q = (prefix + "/" + nm) if prefix else nm
                _parents[id(ch)] = q
                if nm == _leaf or q == _sym or q.endswith("/" + _sym):
                    kk = "Class" if isinstance(ch, _ast.ClassDef) else ("Method" if isinstance(node, _ast.ClassDef) else "Function")
                    row = {"name_path": q, "kind": kk, "file": _lsp_ret_path(path),
                           "line": int(getattr(ch, "lineno", 0) or 0),
                           "end_line": int(getattr(ch, "end_lineno", 0) or 0) or None}
                    if body:
                        row["body"] = _ast.get_source_segment(src, ch) or ""
                    rows.append(row)
                _walk(ch, q)
            else:
                _walk(ch, prefix)

    _walk(tree, "")
    return rows


