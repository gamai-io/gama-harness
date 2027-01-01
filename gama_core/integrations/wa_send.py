"""Extracted from gama_harness (wa_send) into gama_core.integrations.wa_send; live harness context resolved at call time."""


def wa_send(harness, number, text, sender=None):
    h = harness
    _wa_base = h._wa_base
    _wa_chatid = h._wa_chatid
    _wa_guard = h._wa_guard
    _wa_headers = h._wa_headers
    _wa_session = h._wa_session
    requests = h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    text = str(text or "").strip()
    if not text:
        return {"ok": False, "err": "empty text"}
    ok, g = _wa_guard(number, sender)
    if not ok:
        return {"ok": False, "err": g}
    try:
        r = requests.post(_wa_base() + "/api/sendText", headers=_wa_headers(),
                          json={"session": _wa_session(), "chatId": _wa_chatid(number), "text": text}, timeout=30)
        if not r.ok:
            return {"ok": False, "err": "http %s %s" % (r.status_code, r.text[:150])}
        return {"ok": True, "to": _wa_chatid(number)}
    except Exception as e:
        return {"ok": False, "err": "wa_send: %s" % e}

