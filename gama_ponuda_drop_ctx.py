"""Extracted from gama_harness (gama_ponuda_drop_ctx); live harness context resolved at call time."""


def ponuda_drop_ctx(harness, text, sid=None):
    h = harness
    _cur_sid_now = h._cur_sid_now
    _folda = h._folda
    _ponuda_drop_req = h._ponuda_drop_req
    _ponuda_execute = h._ponuda_execute
    _ponuda_last_get = h._ponuda_last_get
    _re = h._re
    log = h.log
    try:
        if not _ponuda_drop_req(text):
            return None
        t = _folda(str(text or "").lower())
        if _re.search(r"\b(word|docx|excel|xlsx|dokument|email|mejl|mail|pdf)\b", t):
            return None
        _sid = sid or _cur_sid_now()
        rec = _ponuda_last_get(_sid)
        if not rec:
            if _re.search(r"\b(isto|istu|ista|istog|istom|iste|zadnj\w*|gornj\w*|prethodn\w*|t[au]|ovu)\b", t) and not _re.search(r"\b(napravi|napravite|kreiraj|novu|nova)\b", t):
                return {"ok": True, "steps": 0, "fastpath": "ponuda_drop", "read_only": True,
                        "say": "There is no last quote from which to remove an item. Nothing was changed — tell me the customer and items and I'll create it.",
                        "trajectory": []}
            return None
        items = [dict(x) for x in (rec.get("items") or []) if x.get("code")]
        _codes = {str(x.get("code") or "").lower() for x in items}
        drops = []
        for _m in _re.finditer(r"\b(?:bez|ukloni(?:te)?|izbaci(?:te)?|izostavi(?:te)?|skini|makni)\b\s+(.+)", t):
            _seg = _re.split(r"\b(?:za|iz|u|na|sa|od|ponud\w*|predracun\w*)\b", _m.group(1))[0]
            for _part in _re.split(r",|\bi\b", _seg):
                if "%" in _part:
                    continue
                for _tok in _re.findall(r"[0-9a-z][0-9a-z\-\./]{2,}", _part):
                    _tok = _tok.strip("./-")
                    if not _tok or not _re.search(r"\d", _tok):
                        continue
                    if not _re.search(r"[a-z]", _tok) and len(_tok) < 4 and _tok not in _codes:
                        continue
                    drops.append(_tok)
        drops = list(dict.fromkeys(drops))
        if not drops:
            return None
        matched, kept = [], []
        for x in items:
            _c = str(x.get("code") or "").lower()
            _n = _folda(str(x.get("naziv") or "").lower())
            if any(_d == _c or _d in _c or _d in _n for _d in drops):
                matched.append(x)
            else:
                kept.append(x)
        if not matched:
            if not _re.search(r"\b(ponud\w*|predracun\w*|isto|istu|ista|istog|istom|iste|zadnj\w*|gornj\w*|prethodn\w*)\b", t):
                return None
            return {"ok": True, "steps": 0, "fastpath": "ponuda_drop", "read_only": True,
                    "say": "The last quote has no item %s. Nothing was changed." % ", ".join(drops),
                    "trajectory": []}
        if not kept:
            return {"ok": True, "steps": 0, "fastpath": "ponuda_drop", "read_only": True,
                    "say": "Ako izbacim %s, ponuda ostaje bez stavki - ne pravim praznu ponudu. Reci koju stavku da zadrzim ili dodam." % ", ".join(sorted({str(x.get("code")) for x in matched})),
                    "trajectory": []}
        _cust = (rec.get("kupac") or {}).get("naziv") or ""
        _stav = "|".join("%s:%s" % (x.get("code"), x.get("qty") or 1) for x in kept)
        log("PONUDA_DROP_CTX_V1: sid=%s izbaceno=%s ostalo=%s" % (_sid, [x.get("code") for x in matched], _stav))
        _r = _ponuda_execute(_cust, _stav, text)
        if isinstance(_r, dict):
            _r["dropped"] = [str(x.get("code")) for x in matched]
            _r["fastpath"] = "ponuda_drop"
            if _r.get("ok"):
                _r["say"] = str(_r.get("say") or "") + "\n(Iz prethodne ponude izbaceno: %s.)" % ", ".join(_r["dropped"])
        return _r
    except Exception as _e:
        log("PONUDA_DROP_CTX_V1 greska: %s" % str(_e)[:140], "warn")
        return None


