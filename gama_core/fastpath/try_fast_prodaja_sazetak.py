"""Extracted from gama_harness (gama_try_fast_prodaja_sazetak); live harness context resolved at call time."""


def try_fast_prodaja_sazetak(harness, text):
    h = harness
    _biz_fp_allowed = h._biz_fp_allowed
    _business_signal = h._business_signal
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    _re = h._re
    _sql_rows = h._sql_rows
    _wants_json = h._wants_json
    json = h.json
    log = h.log
    if not _business_signal(text):  # BIZ_GATE_V1
        return None
    """PRODAJA_SAZETAK_V1 (C9/C12): deterministički sažetak prodaje — kontrolni zbir kol*vpc (ne 'izruc').
    Recept: ukupan promet, broj faktura (DISTINCT), prosjek, najbolji mjesec, top 3 kupca."""
    if _fastpath_off():
        return None
    if not _biz_fp_allowed():  # GAMA_PROFILE_V1
        return None
    try:
        t = _folda(str(text or "").lower())
        if not _re.search(r'(analiz|trend|najbolji\s+mjesec|prosjec|prosjek|koliko\s+faktur|sazetak|rezime|pregled|ukratko|sazmi|sumir|izvjestaj)', t):
            return None
        if not _re.search(r'(prodaj|promet|poslov|faktur|kupc)', t):
            return None
        _rest = _re.sub(r"\b(koliko|faktur\w*|racun\w*|ima|u|bazi|baza|sve|ukupno|broj|kupac|kupca|kupcu|kupci|prodaj\w*|promet\w*|analiz\w*|sazetak|pregled|izvjestaj|prosjec\w*|prosjek|najbolji|mjesec|poslov\w*)\b", " ", t)
        if [w for w in _rest.split() if len(w) >= 4]:
            return None
        _per = "2026-01-01"
        rows = _sql_rows("SELECT CAST(SUM(s.kol*s.fakcij) AS numeric(18,2)) neto, COUNT(DISTINCT k.brkalk) fakture "
                         "FROM kalk k JOIN kustavke s ON s.brkalk=k.brkalk WHERE k.datfakt>='%s'" % _per)
        if not rows or not rows[0] or rows[0][0] is None:
            return None
        neto, fakt = rows[0][0], rows[0][1]
        try:
            prosj = "%.2f" % (float(neto) / max(1, int(fakt)))
        except Exception:
            prosj = "?"
        mm = _sql_rows("SELECT TOP 1 LEFT(CONVERT(varchar,k.datfakt,120),7) mjesec, CAST(SUM(s.kol*s.fakcij) AS numeric(18,2)) neto "
                       "FROM kalk k JOIN kustavke s ON s.brkalk=k.brkalk WHERE k.datfakt>='%s' "
                       "GROUP BY LEFT(CONVERT(varchar,k.datfakt,120),7) ORDER BY SUM(s.kol*s.fakcij) DESC" % _per)
        top = _sql_rows("SELECT TOP 3 RTRIM(k.konto) konto, RTRIM(kd.naziv) kupac, CAST(SUM(s.kol*s.fakcij) AS numeric(18,2)) neto "
                        "FROM kalk k JOIN kustavke s ON s.brkalk=k.brkalk LEFT JOIN customers kd ON RTRIM(kd.konto)=RTRIM(k.konto) "
                        "WHERE k.datfakt>='%s' GROUP BY k.konto,kd.naziv ORDER BY SUM(s.kol*s.fakcij) DESC" % _per)
        if _wants_json(text):
            return {"ok": True, "fastpath": "prodaja_sazetak", "engine": "db", "steps": 1,
                    "say": json.dumps({"ukupan_promet": neto, "fakture": fakt, "prosjecna_faktura": prosj,
                                       "najbolji_mjesec": (mm[0][0] if mm and mm[0] else None),
                                       "top_kupci": [{"konto": r[0], "kupac": r[1], "neto": r[2]} for r in (top or [])]},
                                      ensure_ascii=False, indent=2)}
        say = ("**Prodaja — sažetak (cijela 2026):**\n\n"
               "- Ukupan promet (neto): **%s KM**\n- Broj faktura: **%s**\n- Prosječna faktura: **%s KM**\n"
               % (neto, fakt, prosj))
        if mm and mm[0]:
            say += "- Najbolji mjesec: **%s** (%s KM)\n" % (mm[0][0], mm[0][1])
        if top:
            say += "\n**Top 3 kupca:**\n\n| # | konto | kupac | neto KM |\n|---|---|---|---|\n"
            for i, r in enumerate(top, 1):
                say += "| %d | %s | %s | %s |\n" % (i, r[0], r[1], r[2])
        return {"ok": True, "say": say, "steps": 1, "fastpath": "prodaja_sazetak", "engine": "db"}
    except Exception as e:
        log("try_fast_prodaja_sazetak greska: %s" % str(e)[:140])
        return None


