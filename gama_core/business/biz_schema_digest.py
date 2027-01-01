"""Extracted from gama_harness (gama_biz_schema_digest); live harness context resolved at call time."""


def biz_schema_digest(harness):
    """DATA_SCHEMA_HINT_V1: compact schema of business tables (cache 600 s) — so the agent doesn't spend
    steps on INFORMATION_SCHEMA. Not a shortcut, just context."""
    h = harness
    _BIZ_SCHEMA_CACHE = h._BIZ_SCHEMA_CACHE
    _local_sql = h._local_sql
    time = h.time
    try:
        if time.time() - float(_BIZ_SCHEMA_CACHE.get("t") or 0) < 600 and _BIZ_SCHEMA_CACHE.get("txt"):
            return _BIZ_SCHEMA_CACHE["txt"]
        _q = ("SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
              "WHERE TABLE_NAME IN ('customers','kalk','stavke','mat','total','bilstan','fakzaplac') "
              "ORDER BY TABLE_NAME, ORDINAL_POSITION")
        _r = _local_sql(_q, "appdb")
        if not (isinstance(_r, dict) and _r.get("ok") and _r.get("rows")):
            return ""
        _tab = {}
        for _row in _r["rows"]:
            _tab.setdefault(str(_row[0]), []).append(str(_row[1]))
        _meaning = {
            "customers": "kupci (konto, naziv); 1 red = 1 kupac",
            "kalk": "FAKTURE (header): brkalk=broj fakture, konto, datfakt; COUNT(DISTINCT brkalk) = broj faktura",
            "stavke": "STAVKE/ZADUZENJA: brdok=broj dokumenta, konto, dug, potr, datum; "
                      "dugovanje = SUM(dug)-SUM(potr). Ovdje je stvarni dug po kupcu",
            "total": "PRAZNA (0 redova) — ne koristi za dug",
            "fakzaplac": "PRAZNA (0 redova) — ne koristi za uplate",
            "mat": "artikli (sifmat, nazivmat)",
            "bilstan": "pomocna tabela stanja (koristi samo ako je puna)",
        }
        _parts = []
        _cnt = {}
        try:
            _cr = _local_sql("SELECT 'kalk' t, COUNT(*) n FROM kalk UNION ALL SELECT 'stavke', COUNT(*) FROM stavke "
                             "UNION ALL SELECT 'total', COUNT(*) FROM total UNION ALL SELECT 'fakzaplac', COUNT(*) FROM fakzaplac "
                             "UNION ALL SELECT 'customers', COUNT(*) FROM customers UNION ALL SELECT 'mat', COUNT(*) FROM mat", "appdb")
            if isinstance(_cr, dict) and _cr.get("ok"):
                _cnt = {str(r[0]): r[1] for r in (_cr.get("rows") or [])}
        except Exception:
            _cnt = {}
        for _tname in ("customers", "kalk", "stavke", "total", "fakzaplac", "mat", "bilstan"):
            if _tname in _tab:
                _cols = _tab[_tname]
                _parts.append("- `%s` [%s redova] %s | kol: %s" % (
                    _tname, _cnt.get(_tname, "?"), _meaning.get(_tname, ""),
                    ", ".join(_cols[:18]) + ("…" if len(_cols) > 18 else "")))
        _txt = ("SEMA BAZE appdb (provjereno upitom, zivi podaci):\n" + "\n".join(_parts) +
                "\nPravilo: broj faktura = COUNT(DISTINCT brkalk) iz `kalk`; dug po kupcu = "
                "SUM(dug)-SUM(potr) iz `stavke` po konto. KUPAC je konto koji pocinje sa 2 "
                "(customers: 1085 konta '2*'), dobavljac '4*' (47), konta '5*' su troskovi — NISU kupci. "
                "Ne koristi `total`/`fakzaplac` (prazne).")
        _txt = _txt[:2200]
        _BIZ_SCHEMA_CACHE.update({"t": time.time(), "txt": _txt})
        return _txt
    except Exception:
        return ""


