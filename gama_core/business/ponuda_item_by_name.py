"""Extracted from gama_harness (_ponuda_item_by_name) into gama_core.business.ponuda_item_by_name; live harness context resolved at call time."""


def _ponuda_item_by_name(harness, hint):
    """PONUDA_ITEM_NAME_V1: nadji GLAVNI proizvod po nazivu, ne dijelove (cilindar/set/filter...)."""
    h = harness
    _PONUDA_PART = h._PONUDA_PART
    _ponuda_norm = h._ponuda_norm
    _ponuda_sql = h._ponuda_sql
    _re = h._re
    toks = [t for t in _re.findall(r"[A-Za-z0-9]+", _ponuda_norm(hint).upper()) if len(t) >= 2]
    if not toks:
        return None
    conds = []
    for t in toks[:4]:
        esc = t.replace("'", "''")
        conds.append("(LTRIM(RTRIM(nazivmat)) COLLATE Latin1_General_CI_AI LIKE '%" + esc + "%' "
                     "OR LTRIM(RTRIM(sifmat)) COLLATE Latin1_General_CI_AI LIKE '%" + esc + "%')")
    q = ("SELECT TOP 100 LTRIM(RTRIM(sifmat)), LTRIM(RTRIM(nazivmat)), LTRIM(RTRIM(jm)), vpc, mpc "
         "FROM mat WHERE " + " AND ".join(conds))
    rows = _ponuda_sql(q)
    best = None
    bestsc = -999.0
    for row in rows:
        name = row[1].upper()
        sc = float(sum(2 for t in toks if t in name))
        if any(p in name for p in _PONUDA_PART):
            sc -= 8.0
        try:
            sc += min(float(str(row[3]).replace(",", ".")) / 10000.0, 2.0)
        except Exception:
            pass
        if sc > bestsc:
            bestsc = sc
            best = row
    return best if bestsc >= 2 else None

