"""Extracted from gama_harness (_ponuda_ctx_items) into gama_core.business.ponuda_ctx_items; live harness context resolved at call time."""


def _ponuda_ctx_items(harness, sid, qty_override=None):
    """PONUDA_CTX_ITEMS_V1: customer+items from _ponuda_last (survives restart); optional quantity change."""
    h = harness
    _ponuda_last_get = h._ponuda_last_get
    try:
        rec = _ponuda_last_get(sid)
        if not rec:
            return None
        cust = ((rec.get("kupac") or {}).get("naziv") or "").strip()
        items = [dict(x) for x in (rec.get("items") or []) if x.get("code")]
        if not cust or not items:
            return None
        if qty_override and len(items) == 1:
            items[0]["qty"] = max(1, int(qty_override))
        stav = "|".join("%s:%s" % (x.get("code"), x.get("qty") or 1) for x in items)
        return (cust, stav, rec)
    except Exception:
        return None

