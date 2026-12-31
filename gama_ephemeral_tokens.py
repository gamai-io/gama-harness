"""Extracted from gama_harness (gama_ephemeral_tokens); live harness context resolved at call time."""


def eph_store_path(harness, ):
    h = harness
    os = h.os
    try:
        return str(os.environ.get("GAMA_EPH_TOKENS_FILE") or
                   os.path.join(os.path.dirname(os.path.abspath(__file__)), "_eph_tokens.json"))
    except Exception:
        return ""


def eph_load_locked(harness, ):
    h = harness
    _EPH_LOADED = h._EPH_LOADED
    _EPH_TOKENS = h._EPH_TOKENS
    _eph_store_path = h._eph_store_path
    json = h.json
    os = h.os
    time = h.time
    if _EPH_LOADED[0]:
        return
    _EPH_LOADED[0] = True
    try:
        _p = _eph_store_path()
        if _p and os.path.isfile(_p):
            _d = json.load(open(_p, encoding="utf-8"))
            if isinstance(_d, dict):
                _now = time.time()
                for _k, _v in _d.items():
                    if isinstance(_v, dict) and float(_v.get("exp") or 0) > _now:
                        _EPH_TOKENS[str(_k)] = _v
    except Exception:
        pass


def eph_save_locked(harness, ):
    h = harness
    _EPH_TOKENS = h._EPH_TOKENS
    _eph_store_path = h._eph_store_path
    json = h.json
    os = h.os
    try:
        _p = _eph_store_path()
        if not _p:
            return
        _tmp = _p + ".tmp"
        with open(_tmp, "w", encoding="utf-8") as _f:
            json.dump(_EPH_TOKENS, _f, ensure_ascii=False)
        try:
            os.chmod(_tmp, 0o600)
        except Exception:
            pass
        os.replace(_tmp, _p)
    except Exception:
        pass


def eph_token(harness, tok):
    h = harness
    _EPH_LOCK = h._EPH_LOCK
    _EPH_TOKENS = h._EPH_TOKENS
    _eph_load_locked = h._eph_load_locked
    _eph_save_locked = h._eph_save_locked
    time = h.time
    try:
        _t = str(tok or "").strip()
        if not _t:
            return None
        with _EPH_LOCK:
            _eph_load_locked()
            _r = _EPH_TOKENS.get(_t)
            if not _r:
                return None
            if float(_r.get("exp") or 0) <= time.time():
                _EPH_TOKENS.pop(_t, None)
                _eph_save_locked()
                return None
            return dict(_r)
    except Exception:
        return None


def eph_issue(harness, sid="", scopes=None, ttl=43200.0):
    h = harness
    _EPH_LOCK = h._EPH_LOCK
    _EPH_TOKENS = h._EPH_TOKENS
    _eph_load_locked = h._eph_load_locked
    _eph_save_locked = h._eph_save_locked
    time = h.time
    try:
        import secrets as _sec
        _t = _sec.token_urlsafe(24)
        _sc = list(scopes or ["read", "chat", "write"])
        with _EPH_LOCK:
            _eph_load_locked()
            _now = time.time()
            for _k in [k for k, v in _EPH_TOKENS.items() if float((v or {}).get("exp") or 0) <= _now]:
                _EPH_TOKENS.pop(_k, None)
            if len(_EPH_TOKENS) > 200:
                _old = sorted(_EPH_TOKENS.items(), key=lambda kv: float(kv[1].get("exp") or 0))[:50]
                for _k, _ in _old:
                    _EPH_TOKENS.pop(_k, None)
            _EPH_TOKENS[_t] = {"sid": str(sid or ""), "scopes": _sc, "exp": _now + max(60.0, float(ttl or 43200.0))}
            _eph_save_locked()
        return _t
    except Exception:
        return ""


def master_token(harness, ):
    h = harness
    CONFIG = h.CONFIG
    os = h.os
    try:
        return str(CONFIG.get("token") or os.environ.get("GAMA_HARNESS_TOKEN") or "")
    except Exception:
        try:
            return str(os.environ.get("GAMA_HARNESS_TOKEN") or "")
        except Exception:
            return ""


def invite_mint(harness, ttl=900.0, superadmin=False, sid=""):
    h = harness
    _INVITES = h._INVITES
    _INV_LOCK = h._INV_LOCK
    _INV_MAX = h._INV_MAX
    _grant_set = h._grant_set
    log = h.log
    time = h.time
    try:
        import secrets as _sec
        _ttl = max(60.0, min(float(ttl or 900.0), 3600.0))
        _sid = str(sid or "") or ("ui-" + _sec.token_hex(6))
        _code = _sec.token_urlsafe(16)
        _now = time.time()
        with _INV_LOCK:
            for _k in [k for k, v in _INVITES.items() if float(v.get("exp") or 0.0) <= _now]:
                _INVITES.pop(_k, None)
            while len(_INVITES) >= _INV_MAX:
                _old = min(_INVITES.items(), key=lambda kv: float(kv[1].get("exp") or 0.0))[0]
                _INVITES.pop(_old, None)
            _INVITES[_code] = {"exp": _now + _ttl, "sid": _sid, "sa": bool(superadmin)}
        if superadmin:
            _grant_set(_sid, "superadmin", max(43200.0, _ttl * 4))
        log("INVITE_MINT_V1: sid=%s sa=%s ttl=%.0fs (kod NIJE ispisan)" % (_sid[:24], bool(superadmin), _ttl))
        return {"code": _code, "sid": _sid, "expires_in_s": int(_ttl), "superadmin": bool(superadmin)}
    except Exception:
        return None


def invite_take(harness, code):
    h = harness
    _INVITES = h._INVITES
    _INV_LOCK = h._INV_LOCK
    time = h.time
    try:
        with _INV_LOCK:
            _v = _INVITES.pop(str(code or ""), None)
        if not isinstance(_v, dict):
            return None
        if float(_v.get("exp") or 0.0) <= time.time():
            return None
        return _v
    except Exception:
        return None


def join_rate_ok(harness, ip):
    h = harness
    _JOIN_HITS = h._JOIN_HITS
    _JOIN_LOCK = h._JOIN_LOCK
    time = h.time
    try:
        _now = time.time()
        with _JOIN_LOCK:
            _l = [t for t in (_JOIN_HITS.get(str(ip)) or []) if _now - float(t) < 60.0]
            if len(_l) >= 8:
                _JOIN_HITS[str(ip)] = _l
                return False
            _l.append(_now)
            _JOIN_HITS[str(ip)] = _l
        return True
    except Exception:
        return True


def sa_bypass(harness, what, name="", reason=""):
    """SUPERADMIN_V1: return True if the gate was allowed to fail (with audit). False -> block remains."""
    h = harness
    _superadmin = h._superadmin
    log = h.log
    try:
        if not _superadmin():
            return False
        log("SUPERADMIN_AUDIT_V1: %s zaobiđen za %s (%s)" % (what, str(name)[:40], str(reason)[:140]), "warn")
        return True
    except Exception:
        return False


def superadmin(harness, sid=None):
    h = harness
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _external_profile = h._external_profile
    _grant_info = h._grant_info
    _is_owner_token = h._is_owner_token
    _owner_active = h._owner_active
    _owner_token_ok = h._owner_token_ok
    _token_admin_ok = h._token_admin_ok
    try:
        if _external_profile():
            return False
        # OWNER_IS_ADMIN_V1 (2026-11-22): owner token = superadmin without grant.
        if _owner_token_ok() or _owner_active():
            return True
        # SUPERADMIN_ADMIN_TOKEN_V1 (20.12.2026): superadmin invite/admin-scope token = superadmin
        try:
            if _token_admin_ok() or _is_owner_token(_CUR_TOKEN_V.get()):
                return True
        except Exception:
            pass
        _a, _l, _ = _grant_info(sid)
        return bool(_a) and _l == "superadmin"
    except Exception:
        return False


def no_limit(harness, ):
    h = harness
    _grant_active = h._grant_active
    _profile_full = h._profile_full
    try:
        return _profile_full() or _grant_active()
    except Exception:
        return False


