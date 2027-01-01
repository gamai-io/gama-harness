"""Extracted from gama_harness (list_tools) into gama_core.tools.list_tools; live harness context resolved at call time."""


def list_tools(harness, cat=None):
    h = harness
    CATEGORIES = h.CATEGORIES
    _tool_index = h._tool_index
    idx = _tool_index()
    if cat and str(cat) in CATEGORIES:
        cats = {str(cat): CATEGORIES.get(str(cat), [])}
    elif cat:
        cats = {str(cat): [n for n in idx if str(cat).lower() in n.lower()]}
    else:
        cats = {}
        _used = set()
        for c, names in CATEGORIES.items():
            _ns = [n for n in names if n in idx]
            if _ns:
                cats[c] = _ns; _used.update(_ns)
        _rest = [n for n in idx if n not in _used]
        if _rest:
            cats["other"] = sorted(_rest)
    out = {}
    for c, names in cats.items():
        out[c] = [{"name": n, "desc": (idx.get(n, {}).get("description") or "")[:110]}
                  for n in names if n in idx]
    return {"ok": True, "categories": out, "total": len(idx)}

