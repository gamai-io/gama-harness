"""Extracted from gama_harness (_push_notify_sync) into gama_core.integrations.push_notify_sync; live harness context resolved at call time."""


def _push_notify_sync(harness, title, body="", tag="gamacode", url="/ui"):
    h = harness
    _push_send_one = h._push_send_one
    _push_subs_get = h._push_subs_get
    _push_subs_update = h._push_subs_update
    _push_vapid_keys = h._push_vapid_keys
    json = h.json
    subs = _push_subs_get()
    if not subs:
        return []
    vapid = _push_vapid_keys()
    if not vapid:
        return [{"ok": False, "err": "vapid unavailable"}]
    out, dead = [], []
    for sub in subs:
        try:
            _pl = {"title": str(title or "GAMACODE")[:120], "body": str(body or "")[:300],
                   "tag": str(tag or "gamacode")[:40], "url": str(url or "/ui")[:300]}
            if len(json.dumps(_pl, ensure_ascii=False).encode("utf-8")) > 3000:
                _pl["body"] = _pl["body"][:120]
            ok, code, err = _push_send_one(sub, _pl, vapid)
            out.append({"endpoint": str((sub or {}).get("endpoint") or "")[:80], "ok": ok, "code": code, "err": err})
            if code in (404, 410):
                dead.append(str((sub or {}).get("endpoint") or ""))
        except Exception as e:
            out.append({"endpoint": str((sub or {}).get("endpoint") or "")[:80], "ok": False, "err": str(e)[:140]})
    if dead:
        _push_subs_update(lambda cur: [x for x in cur if str((x or {}).get("endpoint") or "") not in dead])
    return out

