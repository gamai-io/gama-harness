"""Extracted from gama_harness (wa_read) into gama_core.integrations.wa_read; live harness context resolved at call time."""


def wa_read(harness, number, limit=10):
    h = harness
    _wa_base = h._wa_base
    _wa_chatid = h._wa_chatid
    _wa_headers = h._wa_headers
    _wa_session = h._wa_session
    requests = h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    try:
        r = requests.get(_wa_base() + "/api/%s/chats/%s/messages" % (_wa_session(), _wa_chatid(number)),
                         headers=_wa_headers(), params={"limit": int(limit), "downloadMedia": "false"}, timeout=20)
        if not r.ok:
            return {"ok": False, "err": "http %s" % r.status_code}
        out = [{"ts": m.get("timestamp"), "fromMe": bool(m.get("fromMe")), "body": m.get("body")}
               for m in (r.json() or [])]
        return {"ok": True, "count": len(out), "messages": out}
    except Exception as e:
        return {"ok": False, "err": "wa_read: %s" % e}

