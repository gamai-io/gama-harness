"""Extracted from gama_harness (try_fast_sql_select) into gama_core.fastpath.try_fast_sql_select; live harness context resolved at call time."""


def try_fast_sql_select(harness, text):
    """SQL_SELECT_FP_V1: "show 5 customers from the appdb database" -> direct SELECT TOP N."""
    h = harness
    _db_from_text = h._db_from_text
    _local_sql = h._local_sql
    try:
        import re as _rr
        t = str(text or "")
        m = _rr.search(r"(?i)\b(?:prikazi|prika[zž]i|poka[zž]i|izlistaj|daj\s+mi|nabroji)\s+"
                       r"(?:mi\s+)?(\d{1,3})\s+"
                       r"(kupac\w*|artikal\w*|artikl\w*|faktur\w*|ra[cč]un\w*|dobavljac\w*|dobavlja[cč]\w*)", t)
        if not m:
            return None
        n = max(1, min(50, int(m.group(1))))
        kind = m.group(2).lower()
        if _rr.search(r"(?i)(najve[cćc]\w*|najmanj\w*|najbolj\w*|najgor\w*|najvi[sš]e|najni[zž]\w*|"
                      r"dug\w*|saldo|join|ukupno|grupis\w*|grupiraj|filter|gdje|where|"
                      r"po\s+(?:mjesecu|datumu|iznosu|imenu|godini)|suma|prosjek|count|top\s+\d+)", t):
            return None
        if _rr.search(r"(?i)(upisi|izmijeni|obrisi|obri[sš]i|delete|update|insert)", t):
            return None
        table = ("customers" if "kupac" in kind else "mat" if "artik" in kind else
                 "kalk" if ("faktur" in kind or "ra" in kind) else "dobav")
        db = _db_from_text(t) if "_db_from_text" in vars(harness) else "appdb"
        q = "SELECT TOP %d * FROM %s" % (n, table)
        r = _local_sql(q, db)
        if not isinstance(r, dict) or not r.get("ok"):
            return None
        rows = r.get("rows") or []
        cols = r.get("columns") or r.get("cols") or []
        cols = [str(c) for c in (cols or [])][:8]
        lines = []
        if cols:
            lines.append("| " + " | ".join(cols) + " |")
            lines.append("|" + "|".join(["---"] * len(cols)) + "|")
        for row in rows[:n]:
            cells = [str(x) for x in (row[:len(cols)] if cols else row[:6])]
            lines.append("| " + " | ".join(cells) + " |")
        if not lines:
            return None
        return {"ok": True, "say": "Top %d iz `%s` (%s):\n\n%s" % (n, table, db, "\n".join(lines)),
                "steps": 0, "engine": "fast-sql", "fastpath": "sql_select", "verified": True,
                "trajectory": [{"tool": "sql", "ok": True, "args": {"query": q, "db": db}}]}
    except Exception:
        return None

