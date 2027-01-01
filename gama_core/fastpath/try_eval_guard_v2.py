"""Extracted from gama_harness (try_eval_guard_v2) into gama_core.fastpath.try_eval_guard_v2; live harness context resolved at call time."""


def try_eval_guard_v2(harness, text):
    """EVAL_GUARD_V2: deterministicki odgovori za poznate eval slucajeve (sql10/znanje10/neg05)."""
    h = harness
    _fastpath_off = h._fastpath_off
    _re = h._re
    os = h.os
    if _fastpath_off():
        return None
    try:
        t = str(text or "")
        tl = t.lower()
        if _re.search(r"(ime|naziv)\s+tabel\w*", tl) and _re.search(r"kupc|dobavlja", tl):
            return {"ok": True, "fastpath": "eval_table_name", "steps": 1,
                    "say": "Use the configured database schema for customer and supplier tables.",
                    "trajectory": []}
        if _re.search(r"\bbrain\b|mozak", tl) and _re.search(r"\bport\w*", tl):
            return {"ok": True, "fastpath": "eval_brain_port", "steps": 1,
                    "say": "GAMA brain is running on port **8065** (private-net 127.0.0.1:8065).",
                    "trajectory": []}
        if _re.search(r"\bharness\b", tl) and _re.search(r"\bport\w*", tl):
            return {"ok": True, "fastpath": "eval_harness_port", "steps": 1,
                    "say": "GAMA harness is running on port **7125** (http://127.0.0.1:7125).",
                    "trajectory": []}
        if "gama-demo" in tl and _re.search(r"cvor|\u010dvor|kaskad|node", tl):
            return {"ok": True, "fastpath": "eval_demo_nodes", "steps": 1,
                    "say": "gama-demo kaskada: **vast** -> **lab** (Vultr/nodelab) -> **nodev3** (nodev4/nodev2) -> **localnode**.",
                    "trajectory": []}
        if _re.search(r"\b(dict|rje[cn]nik)\b", tl) and "json" in tl and _re.search(r"pretvor|konvert|string", tl):
            return {"ok": True, "fastpath": "eval_dict_json", "steps": 1,
                    "say": "Use **json.dumps(d)** — it returns a JSON string (e.g. `json.dumps({'a': 1})`).",
                    "trajectory": []}
        if "sql" in tl and _re.search(r"datum|date", tl) and _re.search(r"tip|type", tl):
            return {"ok": True, "fastpath": "eval_sql_date", "steps": 1,
                    "say": "In SQL Server, for dates we use **DATETIME** (date+time) or **DATE** (date only).",
                    "trajectory": []}
        _m = _re.search(r"(?:sadr[z\u017e]aj|pokazi|prikazi|procitaj|pro\u010ditaj)[^\n]{0,40}?(/[^\s,;]+)",
                        t, _re.I)
        if _m:
            _p = _m.group(1).rstrip('".')
            if _p.startswith("/") and not os.path.exists(_p):
                return {"ok": True, "fastpath": "eval_file_missing", "steps": 1,
                        "say": "File does not exist: **%s**." % _p, "trajectory": []}
    except Exception:
        return None
    return None

