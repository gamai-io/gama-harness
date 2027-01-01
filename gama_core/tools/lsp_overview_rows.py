"""Extracted from gama_harness (_lsp_overview_rows) into gama_core.tools.lsp_overview_rows; live harness context resolved at call time."""


def _lsp_overview_rows(harness, path):
    """Fallback overview: count of def/class lines (+ names)."""
    h = harness
    _re = h._re
    import ast as _ast
    rows = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            src = f.read()
        tree = _ast.parse(src)
        for node in _ast.walk(tree):
            if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)):
                rows.append({"name": getattr(node, "name", "?"),
                             "kind": "Class" if isinstance(node, _ast.ClassDef) else "Function",
                             "line": int(getattr(node, "lineno", 0) or 0)})
    except Exception:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                for i, ln in enumerate(f, 1):
                    if _re.match(r"^\s*(?:async\s+def|def|class|func|function)\b", ln):
                        rows.append({"name": ln.strip()[:120], "kind": "Function", "line": i})
        except Exception:
            return []
    return rows

