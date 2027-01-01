"""Extracted from gama_harness (try_fast_kupac_fakture) into gama_core.fastpath.try_fast_kupac_fakture; live harness context resolved at call time."""


def try_fast_kupac_fakture(harness, text):
    h = harness
    _biz_fp_allowed = h._biz_fp_allowed
    _business_signal = h._business_signal
    _folda = h._folda
    _local_sql = h._local_sql
    _re = h._re
    log = h.log
    if not _business_signal(text):  # BIZ_GATE_V1
        return None
    """KUPAC_FAKTURE_FP_V1: 'koliko faktura ima kupac X' -> COUNT(DISTINCT brkalk) iz kalk.konto."""
    try:
        if not _biz_fp_allowed():
            return None
        raw = str(text or "")
        t = _folda(raw.lower())
        if not _re.search(r"\bkoliko\b.*\bfaktur\w*", t) and not _re.search(r"\bbroj\s+faktur\w*", t):
            return None
        m = _re.search(r"(?:kupac|kupca|komitent)\s*[:\-]?\s*([^\n,;]{3,40})", raw, _re.I)
        if not m:
            return None
        q = m.group(1).strip().strip('"?.')
        q = _re.sub(r"\b(ima|u|bazi|baza|ukupno|sve|je|li)\b", " ", q, flags=_re.I).strip()
        toks = [x for x in _re.split(r"\s+", q) if len(x) >= 3]
        if not toks:
            return None
        term = toks[0]
        r = _local_sql("SELECT TOP 1 RTRIM(konto) konto, RTRIM(naziv) naziv FROM customers "
                       "WHERE naziv LIKE '%" + term.replace("'", "''") + "%' COLLATE Latin1_General_CI_AI", "appdb")
        rows = ((r or {}).get("rows") or []) if isinstance(r, dict) else []
        if not rows:
            return None
        konto, naziv = rows[0][0], rows[0][1]
        c = _local_sql("SELECT COUNT(DISTINCT k.brkalk) c FROM kalk k "
                       "WHERE RTRIM(k.konto)='" + str(konto).replace("'", "''") + "' AND k.datfakt>='2026-01-01'", "appdb")
        crows = ((c or {}).get("rows") or []) if isinstance(c, dict) else []
        if not crows or crows[0][0] is None:
            return None
        n = crows[0][0]
        return {"ok": True, "fastpath": "kupac_fakture", "engine": "db", "steps": 1,
                "say": "**%s** (konto **%s**): **%s faktura** u 2026. godini (kalkulacije od 01.01.2026)." % (naziv, konto, n),
                "trajectory": [{"tool": "sql", "args": {"q": "count fakture po kupcu"}, "ok": True}]}
    except Exception as e:
        log("KUPAC_FAKTURE_FP_V1 greska: %s" % str(e)[:120], "warn")
        return None

