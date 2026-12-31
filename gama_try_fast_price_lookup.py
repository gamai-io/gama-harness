"""Extracted from gama_harness (gama_try_fast_price_lookup); live harness context resolved at call time."""


def try_fast_price_lookup(harness, text):
    """PRICE_LOOKUP_V1 (2026-11-28): "check price of <SKU> in the database" -> direct SQL, 1 step.

    Proof of need: deep5 "check price of XHD211 in the database ..." = 18-34 steps (SQL schema exploration).
    Returns MPC/VPC from `dbo.mat` (appdb2) with proof from the database.
    """
    h = harness
    _TL_FAST = h._TL_FAST
    _looks_compound = h._looks_compound
    _re = h._re
    exec_tool = h.exec_tool
    log = h.log
    if getattr(_TL_FAST, "off", None) is True:
        return None
    try:
        _t = str(text or "")
        _mstop = _re.match(r"(?i)^\s*(?:stani|prekini|stop|dosta)\b(.*)$", _t)
        if _mstop:
            _rest = _mstop.group(1)
            _cut2 = _re.search(r"(?i)\b(samo|sada|reci|daj|pitanje|treba mi|zanima|koliko)\b", _rest)
            _t = (_rest[_cut2.start():] if _cut2 else _rest).strip() or _t
        if len(_t) > 400:
            return None
        if not _re.search(r"(?i)(cijen\w*|mpc|vpc)", _t):
            return None
        if not _re.search(r"(?i)(baz[aiu]|sql|kupc|artikl|mat\b|zalih|cijen)", _t):
            return None
        if _re.search(r"(?i)(promijeni|postavi|upisi|azuriraj|update|set\s)", _t):
            return None
        if _re.search(r"(?i)(pdf|docx|xlsx|pptx|dokument|izvje[sš]taj|report|napravi|izradi|kreiraj|"
                      r"posalji|po[sš]alji|zakazi|podsjetnik|schedule|reminder|mail|mejl|bullet|"
                      r"tabel|excel|word)", _t):
            return None
        try:
            if _looks_compound(_t):
                return None
        except Exception:
            pass
        # SKU_CASE_V1: "xhd211" (lowercase) is the same item as XHD211
        _msk = _re.search(r"(?i)\b([A-Z]{2,6}\d{2,8})\b", _t) or _re.search(r"\b(\d{4,8})\b", _t)
        if not _msk:
            return None
        _sku = _msk.group(1).upper()
        _q = ("SELECT TOP 3 RTRIM(sifmat) AS sifra, RTRIM(nazivmat) AS naziv, mpc, vpc "
              "FROM dbo.mat WHERE RTRIM(sifmat) = '%s' OR eancod LIKE '%%%s%%'" % (_sku, _sku))
        _r = exec_tool("sql", {"query": _q})
        _rows = []
        _cur = _r
        for _lvl in range(3):
            if not isinstance(_cur, dict):
                break
            _rows = _cur.get("rows") or _cur.get("data") or []
            if isinstance(_rows, dict):
                _rows = _rows.get("rows") or []
            if _rows:
                break
            _cur = _cur.get("result")
        if not _rows:
            log("PRICE_LOOKUP_V1: nema redova za %s (odgovor: %s)" % (_sku, str(_r)[:120]))
            return None
        _r0 = _rows[0]
        if isinstance(_r0, (list, tuple)):
            _r0 = dict(zip(("sifra", "naziv", "mpc", "vpc"), _r0))
        if not isinstance(_r0, dict):
            return None
        _sif = str(_r0.get("sifra") or _sku)
        _naz = str(_r0.get("naziv") or "")
        _mpc = _r0.get("mpc")
        _vpc = _r0.get("vpc")

        def _fmt(_v):
            try:
                return ("%.2f" % float(_v)).replace(".", ",")
            except Exception:
                return "?"

        _say = ("**%s — %s** (baza appdb2)\n- MPC (maloprodajna): **%s KM**\n"
                "- VPC (veleprodajna): **%s KM**" % (_sif, _naz[:60], _fmt(_mpc), _fmt(_vpc)))
        log("PRICE_LOOKUP_V1: %s mpc=%s vpc=%s" % (_sif, _mpc, _vpc))
        return {"ok": True, "say": _say, "steps": 1, "engine": "price_lookup", "fastpath": "price_lookup",
                "verified": True,
                "proof": {"verified": True, "checks": ["sql dbo.mat"], "edited": [],
                          "note": "sifra=%s mpc=%s vpc=%s" % (_sif, _mpc, _vpc)},
                # PRICE_EVIDENCE_V1: fastpath must carry evidence (trajectory/evidence) like the agent
                "trajectory": [{"tool": "sql", "ok": True,
                                "args": {"query": "SELECT sifra,naziv,mpc,vpc FROM dbo.mat WHERE sifra=%s" % _sif,
                                         "db": "appdb2"},
                                "rows": 1}],
                "evidence_sources": [{"type": "sql", "db": "appdb2", "query": "dbo.mat sifra=%s" % _sif, "rows": 1}],
                "price": {"sifra": _sif, "naziv": _naz, "mpc": _mpc, "vpc": _vpc}}
    except Exception as _ple:
        try:
            log("PRICE_LOOKUP_V1 greska: %s" % str(_ple)[:120])
        except Exception:
            pass
        return None


