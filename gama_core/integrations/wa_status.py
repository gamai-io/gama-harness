"""Extracted from gama_harness (wa_status) into gama_core.integrations.wa_status; live harness context resolved at call time."""


def wa_status(harness):
    h = harness
    _wa_base = h._wa_base
    _wa_headers = h._wa_headers
    _wa_session = h._wa_session
    requests = h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    try:
        r = requests.get(_wa_base() + "/api/sessions", headers=_wa_headers(), timeout=10)
        r.raise_for_status()
        ss = r.json() or []
        s = next((x for x in ss if x.get("name") == _wa_session()), {})
        return {"ok": True, "session": s.get("name"), "status": s.get("status"),
                "me": (s.get("me") or {}).get("id")}
    except Exception as e:
        return {"ok": False, "err": "wa_status: %s" % e}

