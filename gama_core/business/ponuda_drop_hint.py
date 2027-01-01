"""Extracted from gama_harness (_ponuda_drop_hint) into gama_core.business.ponuda_drop_hint; live harness context resolved at call time."""


def _ponuda_drop_hint(harness, text, sid=None):
    h = harness
    _cur_sid_now = h._cur_sid_now
    _folda = h._folda
    _ponuda_drop_req = h._ponuda_drop_req
    _ponuda_last_get = h._ponuda_last_get
    _re = h._re
    try:
        if not _ponuda_drop_req(text):
            return False
        t = _folda(str(text or "").lower())
        rec = _ponuda_last_get(sid or _cur_sid_now())
        if not rec:
            return False
        items = [x for x in (rec.get("items") or []) if x.get("code")]
        for _m in _re.finditer(r"\b(?:bez|ukloni(?:te)?|izbaci(?:te)?|izostavi(?:te)?|skini|makni)\b\s+(.+)", t):
            for _tok in _re.findall(r"[0-9a-z][0-9a-z\-\./]{2,}", _m.group(1)):
                _tok = _tok.strip("./-")
                if not _tok or not _re.search(r"\d", _tok):
                    continue
                for x in items:
                    _c = str(x.get("code") or "").lower()
                    _n = _folda(str(x.get("naziv") or "").lower())
                    if _tok == _c or _tok in _c or _tok in _n:
                        return True
        return False
    except Exception:
        return False

