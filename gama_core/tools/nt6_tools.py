"""Extracted from gama_harness (gama_nt6_tools); live harness context resolved at call time."""


def nt6_calendar(harness, args):
    """NATIVE_TOOLS_6_V1: local ICS calendar (add/list/remove), without external services."""
    h = harness
    _nt6_dt = h._nt6_dt
    _nt6_dt_parse_ics = h._nt6_dt_parse_ics
    _nt6_ev_view = h._nt6_ev_view
    _nt6_ics_esc = h._nt6_ics_esc
    _nt6_ics_events = h._nt6_ics_events
    _nt6_ics_save = h._nt6_ics_save
    _nt6_uuid = h._nt6_uuid
    from datetime import datetime, timedelta, timezone
    _act = str(args.get("action") or "list").strip().lower()
    _evs = _nt6_ics_events()
    if _act == "add":
        _title = str(args.get("title") or "").strip()
        if not _title:
            return {"ok": False, "err": "title je obavezan"}
        _st, _sti = _nt6_dt(args.get("start"))
        if _st is None:
            return {"ok": False, "err": "start must be ISO (e.g. 2026-10-22T12:00)"}
        _en, _eni = _nt6_dt(args.get("end"))
        if _en is None:
            _en = _st + timedelta(hours=1)
            _eni = _en.strftime("%Y%m%dT%H%M%SZ")
        if _en <= _st:
            return {"ok": False, "err": "end must be after start"}
        _uid = str(args.get("id") or args.get("uid") or "").strip() or ("gama-%s@harness" % _nt6_uuid.uuid4().hex[:12])
        if any(str(_e.get("UID") or "").lower() == _uid.lower() for _e in _evs):
            return {"ok": False, "err": "uid already exists: %s" % _uid}
        _e = {"UID": _uid, "DTSTAMP": datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y%m%dT%H%M%SZ"),
              "DTSTART": _sti, "DTEND": _eni, "SUMMARY": _nt6_ics_esc(_title)}
        _note = str(args.get("note") or "").strip()
        if _note:
            _e["DESCRIPTION"] = _nt6_ics_esc(_note)
        _evs.append(_e)
        try:
            _nt6_ics_save(_evs)
        except Exception as _x:
            return {"ok": False, "err": "calendar write: %s" % str(_x)[:160]}
        return {"ok": True, "id": _uid, "event": _nt6_ev_view(_e), "count": len(_evs)}
    if _act == "list":
        try:
            _days = max(1, min(365, int(args.get("days") or 30)))
        except Exception:
            _days = 30
        _now = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
        _lim = _now + timedelta(days=_days)
        _out = []
        for _e in _evs:
            _st = _nt6_dt_parse_ics(_e.get("DTSTART"))
            if _st is None or _st < _now or _st > _lim:
                continue
            _out.append(_nt6_ev_view(_e))
        _out.sort(key=lambda x: str(x.get("start") or ""))
        return {"ok": True, "count": len(_out), "days": _days, "events": _out[:100]}
    if _act == "remove":
        _id = str(args.get("id") or args.get("uid") or "").strip().lower()
        if not _id:
            return {"ok": False, "err": "id je obavezan za remove"}
        _keep = [e for e in _evs if not (str(e.get("UID") or "").lower() == _id
                                         or str(e.get("UID") or "").lower().startswith(_id))]
        _rem = len(_evs) - len(_keep)
        if not _rem:
            return {"ok": False, "err": "no event with id: %s" % _id, "count": len(_evs)}
        try:
            _nt6_ics_save(_keep)
        except Exception as _x:
            return {"ok": False, "err": "calendar write: %s" % str(_x)[:160]}
        return {"ok": True, "removed": _rem, "count": len(_keep)}
    return {"ok": False, "err": "action must be add|list|remove"}


def nt6_contacts(harness, args):
    """NATIVE_TOOLS_6_V1: lokalni imenik; dedup po emailu/telefonu."""
    h = harness
    _NT6_CONTACTS = h._NT6_CONTACTS
    _nt6_phone_digits = h._nt6_phone_digits
    _nt6_read_json = h._nt6_read_json
    _nt6_uuid = h._nt6_uuid
    _nt6_write_json = h._nt6_write_json
    time = h.time
    _act = str(args.get("action") or "list").strip().lower()
    _db = _nt6_read_json(_NT6_CONTACTS, {})
    _items = list(_db.values()) if isinstance(_db, dict) else []
    if _act == "add":
        _name = str(args.get("name") or "").strip()
        _email = str(args.get("email") or "").strip()
        _phone = str(args.get("phone") or "").strip()
        if not (_name or _email or _phone):
            return {"ok": False, "err": "name, email ili phone je obavezan"}
        _el = _email.lower()
        _pd = _nt6_phone_digits(_phone)
        for _c in _items:
            if _el and str(_c.get("email") or "").strip().lower() == _el:
                return {"ok": True, "duplicate": True, "contact": _c, "count": len(_items)}
            if _pd and _nt6_phone_digits(_c.get("phone")) == _pd:
                return {"ok": True, "duplicate": True, "contact": _c, "count": len(_items)}
        _cid = str(args.get("id") or "").strip() or _nt6_uuid.uuid4().hex[:12]
        _c = {"id": _cid, "name": _name, "email": _email, "phone": _phone,
              "note": str(args.get("note") or "").strip(), "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
        _db[_cid] = _c
        try:
            _nt6_write_json(_NT6_CONTACTS, _db)
        except Exception as _x:
            return {"ok": False, "err": "directory write: %s" % str(_x)[:160]}
        return {"ok": True, "duplicate": False, "contact": _c, "count": len(_db)}
    if _act == "search":
        _q = str(args.get("query") or "").strip().lower()
        if not _q:
            return {"ok": False, "err": "query je obavezan za search"}
        _qd = _nt6_phone_digits(_q)
        _hits = []
        for _c in _items:
            _hay = " ".join([str(_c.get("name") or ""), str(_c.get("email") or ""),
                             str(_c.get("phone") or ""), str(_c.get("note") or "")]).lower()
            if _q in _hay or (_qd and _qd in _nt6_phone_digits(_c.get("phone"))):
                _hits.append(_c)
        _hits.sort(key=lambda x: str(x.get("name") or "").lower())
        return {"ok": True, "count": len(_hits), "contacts": _hits[:100], "query": _q}
    if _act == "list":
        _items.sort(key=lambda x: str(x.get("name") or "").lower())
        return {"ok": True, "count": len(_items), "contacts": _items[:100]}
    if _act == "remove":
        _id = str(args.get("id") or "").strip()
        if not _id:
            return {"ok": False, "err": "id je obavezan za remove"}
        _gone = _db.pop(_id, None)
        if _gone is None:
            for _k, _c in list(_db.items()):
                if str(_c.get("email") or "").strip().lower() == _id.lower():
                    _gone = _db.pop(_k, None)
                    break
        if _gone is None:
            return {"ok": False, "err": "no contact with id: %s" % _id, "count": len(_db)}
        try:
            _nt6_write_json(_NT6_CONTACTS, _db)
        except Exception as _x:
            return {"ok": False, "err": "directory write: %s" % str(_x)[:160]}
        return {"ok": True, "removed": _gone.get("id"), "count": len(_db)}
    return {"ok": False, "err": "action must be add|search|list|remove"}


def nt6_fetch(harness, u, timeout=10):
    """NT6_FETCH_PINNED_V1: SSRF-pinned fetch with per-hop redirect validation."""
    h = harness
    _NT6_UA = h._NT6_UA
    _ssrf_check = h._ssrf_check
    _ssrf_pinned_get = h._ssrf_pinned_get
    requests = h.requests
    if requests is None:
        raise ValueError("requests nije instaliran")
    from urllib.parse import urljoin
    cur = str(u or "").strip()
    _hdr = {"User-Agent": _NT6_UA,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"}
    for _hop in range(6):
        _ok, _why, _ips = _ssrf_check(cur)
        if not _ok:
            raise ValueError("URL odbijen: %s" % _why)
        try:
            r = _ssrf_pinned_get(cur, _ips, headers=_hdr, stream=True,
                                 timeout=float(timeout), allow_redirects=False)
        except Exception as _e:
            raise ValueError("fetch failed: %s" % str(_e)[:160])
        try:
            if r.status_code in (301, 302, 303, 307, 308):
                _loc = r.headers.get("Location") or r.headers.get("location") or ""
                if not _loc:
                    raise ValueError("HTTP %s without Location" % r.status_code)
                cur = urljoin(cur, _loc)
                continue
            if r.status_code >= 400:
                raise ValueError("HTTP %s" % r.status_code)
            _chunks, _total = [], 0
            for _ch in r.iter_content(65536):
                if not _ch:
                    continue
                _chunks.append(_ch)
                _total += len(_ch)
                if _total >= 3 * 1024 * 1024:
                    break
            return cur, b"".join(_chunks)[:3 * 1024 * 1024]
        finally:
            try: r.close()
            except Exception: pass
    raise ValueError("too many redirects")


