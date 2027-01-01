"""Extracted from gama_harness (gama_try_fast_cijena); live harness context resolved at call time."""


def try_fast_cijena(harness, text):
    h = harness
    _GENERIC_B2B_RE = h._GENERIC_B2B_RE
    _INT_DB_SIGNAL_RE = h._INT_DB_SIGNAL_RE
    _artikal_full = h._artikal_full
    _artikal_say = h._artikal_say
    _biz_fp_allowed = h._biz_fp_allowed
    _business_signal = h._business_signal
    _fastcheck = h._fastcheck
    _fastpath_off = h._fastpath_off
    _re = h._re
    _strip_json_req = h._strip_json_req
    _typo_fix = h._typo_fix
    _wants_json = h._wants_json
    json = h.json
    log = h.log
    mcp_call = h.mcp_call
    if not _business_signal(text):  # BIZ_GATE_V1
        return None
    if _fastpath_off():
        return None
    if not _biz_fp_allowed():  # GAMA_PROFILE_V1
        return None
    try:
        t = _fastcheck(_typo_fix(text) or "").lower()
        if _GENERIC_B2B_RE.search(t) and _re.search(r"dobavlj|kupc", t) and not _INT_DB_SIGNAL_RE.search(t):
            return None
        if any(k in t for k in ("ponud", "predrac", "predra", "faktur", "dostav", "otpremn", "kalkulac")):
            return None
        if any(k in t for k in ("napravi", "napravi", "word", "excel", "pdf", "dokument", "tabel", "izvjest",
                                "izvješt", "nacrtaj", "generisi", "generiši", "fajl", "file", "xlsx", "docx", "csv")):
            return None
        # CIJENA_MATH_GUARD_V1 (V15): rabat/popust/marza + procenat = matematika, ne sifarnik.
        if _re.search(r"rabat\w*|popust\w*|discount|skonto|marz|mar\u017e", t) and _re.search(r"\d[\d\.,]*\s*%", t):
            return None
        m = _re.search(r"(?:cijena|cijenu|koliko\s+kosta|kosta|ko\u0161ta|mpc|vpc)\b\s*(?:artikla?|za|od)?\s*(.+)", t)
        if not m:
            _cm = _re.search(r"\b([A-Za-z]{2,12}\s?\d{1,6})\b", str(text or ""))
            if _cm and _re.search(r"(?i)\b(vpc|mpc|cijen)", t):
                m = _cm
        if not m:
            return None
        _wj = _wants_json(text)
        _raw = _strip_json_req(m.group(1)).strip().strip("?:. ").strip()  # JSON_STRIP_V1: "as JSON" does not enter the term
        _raw = _re.sub(r"^(?:sifr[aeu]|sifru|sifra|sifre|kod)\s+", "", _raw, flags=_re.I).strip()
        # CIJENA_MULTI_V1 (S12): razdvoji na vise termina ("XHD211 i XHD113", "A, B", "A+B", "A/B")
        _parts = [p.strip() for p in _re.split(r"\s*(?:,|/|&|\+|\bi\b|\bte\b|\band\b)\s*", _raw) if p.strip()]
        terms = []
        for p in _parts:
            p = _re.sub(r"^(artikla?|za|od)\s+", "", p).strip().strip("?:. ").strip()
            if _re.fullmatch(r"[A-Za-z]{2,12}\s+\d{1,6}", p):
                p = p.replace(" ", "")
            if len(p) >= 2:
                terms.append(p)
        # CIJENA_MULTI_SPACE_V1 (S12): split also a series of bare codes without conjunctions ("XHD211 XHD113")
        _exp = []
        for _tm in terms:
            _toks = _tm.split()
            if len(_toks) >= 2 and all(_re.fullmatch(r"[a-z0-9\-]{2,14}", w) and _re.search(r"\d", w) for w in _toks):
                _exp += _toks
            else:
                _exp.append(_tm)
        terms = _exp[:8]
        _cstop = {"vpc", "mpc", "jm", "pdv", "cijena", "cijenu", "kosta", "ko\u0161ta", "koliko", "artikal", "artikla", "artikala", "za", "od",
                  "sifra", "sifru", "sifre", "sifrom", "kod", "\u0161ifra", "\u0161ifru", "\u0161ifre", "\u0161ifrom"}
        _cterms = []
        for _tm in terms:
            _tk = [w for w in _tm.split() if w.lower() not in _cstop]
            _cterms.append(" ".join(_tk).strip() if _tk else _tm)
        terms = [x for x in _cterms if x]
        if not terms:
            return None
        rows = []
        for term in terms:
            if _re.search(r"\d", term) and _re.fullmatch(r"[a-z0-9\-]{2,14}", term):
                _fr = _artikal_full(term)  # ARTIKAL_FULL_V1: vpc + mpc (PDV) + stanje
                if _fr:
                    rows += _fr
                    continue
                q = "SELECT TOP 3 sifmat,nazivmat,vpc,mpc,jm FROM mat WHERE UPPER(LTRIM(RTRIM(sifmat)))='%s'" % term.upper().replace("'","")
            else:
                _tw = [w for w in _re.findall(r"[A-Za-z0-9]{2,}", term) if w.lower() not in ("cijena","cijenu","kosta","artikla","artikal","za","od","koliko")]
                if not _tw:
                    continue
                _cond = " AND ".join("nazivmat LIKE '%%%s%%'" % w.replace("'","") for w in _tw[:5])
                q = "SELECT TOP 3 sifmat,nazivmat,vpc,mpc,jm FROM mat WHERE " + _cond
            r = mcp_call("sql", {"query": q, "db": "appdb"})
            for _rw in (((r.get("result") or {}) if isinstance(r.get("result"), dict) else {}).get("rows") or r.get("rows") or []):
                _vpc = float(_rw[2] or 0)
                _mpc0 = float(_rw[3]) if _rw[3] not in (None, "") else 0; _mpc = _mpc0 if (_vpc > 0 and 1.10 <= (_mpc0 / _vpc) <= 1.25) else round(_vpc * 1.17, 2)
                rows.append((str(_rw[0]).strip(), str(_rw[1]).strip(), round(_vpc, 2), round(_mpc, 2), str(_rw[4] or "").strip(), "-"))
        if not rows:
            return None
        _seen = set()
        _uniq = []
        for row in rows:
            _key = tuple(str(x).strip() for x in row[:6])
            if _key in _seen:
                continue
            _seen.add(_key)
            _uniq.append(_key)
        log("FASTPATH cijena terms=%s" % ",".join(terms)[:60])
        if _wj:  # CIJENA_JSON_V1 (S3)
            return {"ok": True, "fastpath": "cijena", "engine": "db",
                    "say": json.dumps([{"sifmat": k[0], "nazivmat": k[1], "vpc": k[2], "mpc": k[3], "jm": k[4],
                                        "zaliha": k[5]} for k in _uniq], ensure_ascii=False, indent=2), "steps": 1}
        return {"ok": True, "say": _artikal_say(_uniq, terms), "steps": 1, "fastpath": "cijena", "engine": "db"}
    except Exception as e:
        log("try_fast_cijena greska: %s" % str(e)[:120]); return None


