"""Extracted from gama_harness (gama_try_fast_ponuda_compare); live harness context resolved at call time."""


def try_fast_ponuda_compare(harness, text):
    h = harness
    _business_signal = h._business_signal
    _f2 = h._f2
    _folda = h._folda
    _ponuda_compare_req = h._ponuda_compare_req
    _ponuda_hist_find_token = h._ponuda_hist_find_token
    _ponuda_hist_key = h._ponuda_hist_key
    _ponuda_hist_recent = h._ponuda_hist_recent
    _re = h._re
    log = h.log
    if not _business_signal(text):  # BIZ_GATE_V1
        return None
    try:
        if not _ponuda_compare_req(text):
            return None
        t = _folda(str(text or "").lower())
        found = []
        for _tk in _re.findall(r"\d{3,6}(?:\s*/\s*\d{4})?", t):
            _r = _ponuda_hist_find_token(_tk)
            if _r and _ponuda_hist_key(_r) not in [_ponuda_hist_key(x) for x in found]:
                found.append(_r)
        a = b = None
        if len(found) >= 2:
            a, b = found[0], found[1]
        elif len(found) == 1:
            _rest = [x for x in _ponuda_hist_recent(10) if _ponuda_hist_key(x) != _ponuda_hist_key(found[0])]
            if _rest:
                a, b = found[0], _rest[-1]
        if a is None or b is None:
            _last2 = _ponuda_hist_recent(2)
            if len(_last2) >= 2:
                a, b = _last2[0], _last2[1]
        if a is None or b is None:
            return {"ok": True, "steps": 0, "fastpath": "ponuda_compare", "read_only": True,
                    "say": "I don't have two saved quotes to compare (history is being populated from now on; older quotes are not in it). Nothing was changed.",
                    "trajectory": []}

        def _ima(rec):
            _m = {}
            for x in (rec.get("items") or []):
                _c = str(x.get("code") or "").upper()
                if not _c:
                    continue
                try:
                    _q = int(x.get("qty") or 0)
                except Exception:
                    _q = 0
                try:
                    _v = float(x.get("vpc") or 0)
                except Exception:
                    _v = 0.0
                _m[_c] = {"qty": _q, "vpc": _v, "naziv": x.get("naziv") or ""}
            return _m

        da, db = _ima(a), _ima(b)
        na = str(a.get("num") or a.get("pdf") or "-")
        nb = str(b.get("num") or b.get("pdf") or "-")
        ca, cb = (a.get("kupac") or {}), (b.get("kupac") or {})
        lines = ["**Poredjenje ponuda: %s vs %s**" % (na, nb)]
        if (ca.get("naziv") or "") != (cb.get("naziv") or ""):
            lines.append("- Kupac: %s (konto %s) vs %s (konto %s)" % (
                ca.get("naziv") or "-", ca.get("konto") or "-", cb.get("naziv") or "-", cb.get("konto") or "-"))
        else:
            lines.append("- Kupac: isti - %s (konto %s)" % (ca.get("naziv") or "-", ca.get("konto") or "-"))
        _only_a = sorted(set(da) - set(db))
        _only_b = sorted(set(db) - set(da))
        _both = sorted(set(da) & set(db))
        if _only_a:
            lines.append("- Samo u %s: %s" % (na, ", ".join("%s (%s x%s)" % (c, da[c]["naziv"], da[c]["qty"]) for c in _only_a)))
        if _only_b:
            lines.append("- Samo u %s: %s" % (nb, ", ".join("%s (%s x%s)" % (c, db[c]["naziv"], db[c]["qty"]) for c in _only_b)))
        _diffs = 0
        for c in _both:
            if da[c]["qty"] != db[c]["qty"]:
                lines.append("- %s kolicina: %s -> %s" % (c, da[c]["qty"], db[c]["qty"]))
                _diffs += 1
            if abs(da[c]["vpc"] - db[c]["vpc"]) > 0.004:
                lines.append("- %s cijena: %s -> %s" % (c, _f2(da[c]["vpc"]), _f2(db[c]["vpc"])))
                _diffs += 1
        if not (_only_a or _only_b or _diffs):
            lines.append("- Stavke i kolicine: bez razlike")
        for _lab, _k in (("bez PDV", "net"), ("PDV", "pdv"), ("sa PDV", "gross")):
            try:
                _va = float(a.get(_k) if a.get(_k) is not None else 0)
                _vb = float(b.get(_k) if b.get(_k) is not None else 0)
                _d = _vb - _va
                lines.append("- Ukupno %s: %s vs %s (razlika %s%s)" % (
                    _lab, _f2(_va), _f2(_vb), "-" if _d < 0 else "", _f2(abs(_d))))
            except Exception:
                pass
        return {"ok": True, "say": "\n".join(lines), "steps": 1, "fastpath": "ponuda_compare", "read_only": True,
                "ponude": [na, nb],
                "trajectory": [{"tool": "ponuda_compare", "args": {"a": na, "b": nb}, "ok": True}]}
    except Exception as _e:
        log("PONUDA_COMPARE_V1 greska: %s" % str(_e)[:140], "warn")
        return None


