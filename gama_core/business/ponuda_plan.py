"""Extracted from gama_harness (_ponuda_plan) into gama_core.business.ponuda_plan; live harness context resolved at call time."""


def _ponuda_plan(harness, kupac_raw, stavke_raw, text=""):
    """PONUDA_PLAN_V1: customer + all items; if anything is unresolved -> ok:false (nothing is created)."""
    h = harness
    _ponuda_find_customer = h._ponuda_find_customer
    _ponuda_item_by_name = h._ponuda_item_by_name
    _ponuda_parse_items = h._ponuda_parse_items
    _ponuda_sql = h._ponuda_sql
    c = _ponuda_find_customer(kupac_raw or text)
    if not c.get("ok"):
        return c
    items = _ponuda_parse_items(stavke_raw or text)
    if not items and text and text != (stavke_raw or ""):
        items = _ponuda_parse_items(text)
    if not items:
        return {"ok": False, "err": "no items (provide code and quantity)"}
    resolved = []
    unknown = []
    for it in items:
        row = None
        code = it.get("code") or ""
        if code:
            esc = code.replace("'", "''")
            rows = _ponuda_sql("SELECT TOP 1 LTRIM(RTRIM(sifmat)), LTRIM(RTRIM(nazivmat)), LTRIM(RTRIM(jm)), vpc, mpc "
                               "FROM mat WHERE UPPER(LTRIM(RTRIM(sifmat))) COLLATE Latin1_General_CI_AI = '" + esc + "'")
            if rows:
                row = rows[0]
        if row is None and it.get("hint"):
            row = _ponuda_item_by_name(it["hint"])
        if row is None:
            unknown.append(code or it.get("hint") or "?")
            continue
        resolved.append({"code": row[0], "naziv": row[1], "jm": row[2], "vpc": row[3], "mpc": row[4],
                         "qty": it.get("qty") or 1, "rabat": it.get("rabat") or 0.0})
    if unknown:
        return {"ok": False, "err": "nepoznate šifre/artikli: " + ", ".join(unknown)}
    merged = {}
    for x in resolved:
        if x["code"] in merged:
            merged[x["code"]]["qty"] += x["qty"]
        else:
            merged[x["code"]] = dict(x)
    return {"ok": True, "kupac": c, "items": list(merged.values())}

