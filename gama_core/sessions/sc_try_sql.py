"""Extracted from gama_harness (_sc_try_sql) into gama_core.sessions.sc_try_sql; live harness context resolved at call time."""


def _sc_try_sql(harness, text):
    h = harness
    _re = h._re
    _sc_call = h._sc_call
    _sc_hit = h._sc_hit
    _sc_rows = h._sc_rows
    _sc_rows_say = h._sc_rows_say
    _t = str(text or "").strip()
    _m = _re.search(r"\b(?:sifra|šifra|sifru|šifru|sifrom|šifrom)\s*[:#]?\s*(\d{1,15})\b", _t, _re.I)
    if _m:
        _key = _m.group(1)
        if not _re.search(r"\b(?:cijena|cijenu|cjena|cjenu|zaliha|zalihe|zalihu|stanje|lager|mpc|vpc|koliko)\b",
                          _t, _re.I):
            return None
        _q = ("SELECT TOP 5 sifmat, nazivmat, vpc, mpc, jm, zaliha "
              "FROM mat WHERE sifmat = %s" % _key)
        _r = _sc_call("sql", {"query": _q, "db": "appdb"})
        _rows = _sc_rows(_r)
        if _rows is None:
            return None
        return _sc_hit("sql_artikal", {"say": _sc_rows_say(_rows, "Šifra %s" % _key),
                                       "query": _q, "rows": _rows[:5], "db": "appdb"})
    if _re.search(r"\b(?:koliko|broj|count)\b.*\b(?:kupaca|kupci|kupce|korisnika|korisnici|korisnike|artikala|artikli|artikle)\b", _t, _re.I):
        _ent = "customers" if _re.search(r"\b(kup|korisnik)", _t, _re.I) else "mat"
        _q = "SELECT COUNT(*) AS n FROM %s" % _ent
        _r = _sc_call("sql", {"query": _q, "db": "appdb"})
        _rows = _sc_rows(_r)
        if not _rows:
            return None
        try:
            _n = list(_rows[0].values())[0]
        except Exception:
            return None
        return _sc_hit("sql_count", {"say": "U bazi appdb ima %s zapisa u %s." % (_n, _ent),
                                     "query": _q, "rows": _rows[:5], "db": "appdb"})
    return None

