"""Share-link store helpers extracted from gama_harness; live harness context resolved at call time."""


def shares_load(harness):
    h = harness
    _SHARES = h._SHARES
    _SHARES_FILE = h._SHARES_FILE
    _SHARES_LOCK = h._SHARES_LOCK
    json = h.json
    os = h.os
    try:
        if os.path.exists(_SHARES_FILE):
            with open(_SHARES_FILE, encoding="utf-8") as _f:
                d = json.load(_f) or {}
            if isinstance(d, dict):
                with _SHARES_LOCK:
                    _SHARES.update({str(k): v for k, v in d.items() if isinstance(v, dict)})
    except Exception:
        pass


def shares_save(harness):
    h = harness
    _SHARES = h._SHARES
    _SHARES_FILE = h._SHARES_FILE
    _SHARES_LOCK = h._SHARES_LOCK
    _SHARES_SAVE_LOCK = h._SHARES_SAVE_LOCK
    json = h.json
    os = h.os
    threading = h.threading
    try:
        with _SHARES_SAVE_LOCK:
            with _SHARES_LOCK:
                d = dict(_SHARES)
            _tmp = "%s.tmp.%d.%d" % (_SHARES_FILE, os.getpid(), threading.get_ident())
            # SHARES_PERM_V1: share tokens are bearer credentials; create temp 0600 + chmod final.
            _fd = os.open(_tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                with os.fdopen(_fd, "w", encoding="utf-8") as _f:
                    json.dump(d, _f, ensure_ascii=False)
                    try:
                        _f.flush()
                        os.fsync(_f.fileno())
                    except Exception:
                        pass
            except Exception:
                try:
                    os.close(_fd)
                except Exception:
                    pass
                raise
            os.replace(_tmp, _SHARES_FILE)
            try:
                os.chmod(_SHARES_FILE, 0o600)
            except Exception:
                pass
    except Exception:
        pass


def share_create(harness, sid, token, ttl_s=86400):
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    _SHARES = h._SHARES
    _SHARES_LOCK = h._SHARES_LOCK
    _sess_owner_any_cfg = h._sess_owner_any_cfg
    _sess_owner_ok = h._sess_owner_ok
    _shares_save = h._shares_save
    _sid_owner_hash = h._sid_owner_hash
    _token_admin_ok = h._token_admin_ok
    time = h.time
    try:
        _own = _sess_owner_ok(sid, token)
        _adm = bool(_token_admin_ok(token) or _sess_owner_any_cfg(sid, token))
        if _own is not True and not _adm:
            return {"ok": False, "err": "sid pripada drugom vlasniku", "sid": sid}
        with SESSIONS_LOCK:
            if not SESSIONS.get(sid):
                return {"ok": False, "err": "session does not exist", "sid": sid}
        import secrets as _sec
        t = _sec.token_urlsafe(18)
        try:
            _ttl_in = int(ttl_s or 86400)
        except Exception:
            _ttl_in = 86400
        ttl = max(60, min(_ttl_in, 7 * 86400))
        now = time.time()
        _owh = _sid_owner_hash(token, sid)
        with _SHARES_LOCK:
            for _ek in [k for k, v in list(_SHARES.items()) if float((v or {}).get("exp") or 0) <= now]:
                _SHARES.pop(_ek, None)
            _mine_n = sum(1 for v in _SHARES.values() if (v or {}).get("owner") == _owh)
            if _mine_n >= 20:  # SHARE_CAP_V1
                return {"ok": False, "err": "too many active share links (max 20) — wait for expiry or revoke"}
            _SHARES[t] = {"sid": sid, "ts": now, "exp": now + ttl, "owner": _owh}
        _shares_save()
        return {"ok": True, "token": t, "url": "/share/" + t + "/view", "json": "/share/" + t,
                "sid": sid, "expires": int(now + ttl), "ttl_s": ttl}
    except Exception as e:
        return {"ok": False, "err": "share: %s" % str(e)[:160]}


def share_list(harness, sid, token):
    """SHARE_LIST_V1: list active share links for a session (owner-scoped)."""
    h = harness
    _SHARES = h._SHARES
    _SHARES_LOCK = h._SHARES_LOCK
    _sess_owner_any_cfg = h._sess_owner_any_cfg
    _sess_owner_ok = h._sess_owner_ok
    _shares_save = h._shares_save
    _sid_owner_hash = h._sid_owner_hash
    _token_admin_ok = h._token_admin_ok
    time = h.time
    try:
        sid = str(sid or "")
        if not sid:
            return {"ok": False, "err": "sid is required"}
        _own = _sess_owner_ok(sid, token)
        _adm = bool(_token_admin_ok(token) or _sess_owner_any_cfg(sid, token))
        if _own is not True and not _adm:
            return {"ok": False, "err": "sid pripada drugom vlasniku", "sid": sid}
        try:
            _owh = _sid_owner_hash(token, sid)
        except Exception:
            _owh = ""
        _now = time.time()
        _dead = []
        with _SHARES_LOCK:
            for _ek, _ev in list(_SHARES.items()):
                if float((_ev or {}).get("exp") or 0) <= _now:
                    _SHARES.pop(_ek, None)
                    _dead.append(_ek)
            items = []
            for _tk, _rec in list(_SHARES.items()):
                if not isinstance(_rec, dict) or str(_rec.get("sid") or "") != sid:
                    continue
                if not _adm and _own is not True and str(_rec.get("owner") or "") != _owh:
                    continue
                _exp = int(float(_rec.get("exp") or 0))
                _ts = int(float(_rec.get("ts") or 0))
                items.append({"token": str(_tk), "url": "/share/" + str(_tk) + "/view",
                              "created": _ts, "expires": _exp, "ttl_s": max(0, _exp - _ts),
                              "active": True})
        if _dead:
            _shares_save()
        items.sort(key=lambda x: x.get("expires") or 0)
        items = items[:50]
        return {"ok": True, "sid": sid, "shares": items, "count": len(items)}
    except Exception as _sle:
        return {"ok": False, "err": "shares: %s" % str(_sle)[:160]}


def share_revoke(harness, sid, share_token, token):
    """SHARE_REVOKE_V1: revoke one share link of a session (owner-scoped)."""
    h = harness
    _SHARES = h._SHARES
    _SHARES_LOCK = h._SHARES_LOCK
    _sess_owner_any_cfg = h._sess_owner_any_cfg
    _sess_owner_ok = h._sess_owner_ok
    _shares_save = h._shares_save
    _sid_owner_hash = h._sid_owner_hash
    _token_admin_ok = h._token_admin_ok
    try:
        sid = str(sid or "")
        share_token = str(share_token or "")
        if not sid or not share_token:
            return {"ok": False, "err": "sid and token are required"}
        _own = _sess_owner_ok(sid, token)
        _adm = bool(_token_admin_ok(token) or _sess_owner_any_cfg(sid, token))
        if _own is not True and not _adm:
            return {"ok": False, "err": "sid pripada drugom vlasniku", "sid": sid}
        try:
            _owh = _sid_owner_hash(token, sid)
        except Exception:
            _owh = ""
        with _SHARES_LOCK:
            _rec = _SHARES.get(share_token)
            if not isinstance(_rec, dict) or str(_rec.get("sid") or "") != sid:
                return {"ok": False, "err": "share link not found", "sid": sid}
            if not _adm and _own is not True and str(_rec.get("owner") or "") != _owh:
                return {"ok": False, "err": "sid pripada drugom vlasniku", "sid": sid}
            del _SHARES[share_token]
        _shares_save()
        return {"ok": True, "sid": sid, "token": share_token, "revoked": 1}
    except Exception as _sre:
        return {"ok": False, "err": "share revoke: %s" % str(_sre)[:160]}


def share_lookup(harness, tok, since=None):
    """SHARE_LOOKUP_V2 (2026-12-02): `since` cursor for LIVE share (viewer gets only new).

    Also returns `total` (index of next view) and `messages` (new part when since is set).
    """
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    _SHARES = h._SHARES
    _SHARES_LOCK = h._SHARES_LOCK
    _secret_scrub = h._secret_scrub
    _shares_save = h._shares_save
    _strip_meta = h._strip_meta
    time = h.time
    try:
        _tk0 = str(tok)
        with _SHARES_LOCK:
            rec = _SHARES.get(_tk0)
        if not rec:
            return None
        if float(rec.get("exp") or 0) < time.time():
            with _SHARES_LOCK:
                _SHARES.pop(_tk0, None)
            _shares_save()
            return None
        with SESSIONS_LOCK:
            _all = list(SESSIONS.get(rec.get("sid")) or [])
        _start = 0
        if since is not None:
            try:
                _sv = int(since)
                _start = max(0, min(_sv, len(_all)))
            except Exception:
                _start = 0
            msgs = _all[_start:]
        else:
            _start = max(0, len(_all) - 60)
            msgs = _all[_start:]
        out = []
        for m in msgs:
            if not isinstance(m, dict):
                continue
            c = str(m.get("content") or "")
            try:
                c = _strip_meta(c)
            except Exception:
                pass
            try:
                c = _secret_scrub(c)
            except Exception:
                pass
            out.append({"role": m.get("role"), "content": c[:4000],
                        "ts": int(float(m.get("ts") or 0) or 0)})
        return {"ok": True, "sid": rec.get("sid"), "created": rec.get("ts"),
                "expires": rec.get("exp"), "messages": out,
                "total": len(_all), "since": _start, "live": True}
    except Exception:
        return None


