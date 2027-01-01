"""Extracted from gama_harness (gama_nt4_vault); live harness context resolved at call time."""


def nt4_vault(harness, args):
    """NATIVE_TOOLS_4_V1: add|list|use|remove; plaintext lozinka NIKAD u odgovoru."""
    h = harness
    _NT4_LCK = h._NT4_LCK
    _NT4_VAULT = h._NT4_VAULT
    _clear_gw_cache = h._clear_gw_cache
    _nt4_cdp = h._nt4_cdp
    _nt4_json_save = h._nt4_json_save
    _nt4_vault_f = h._nt4_vault_f
    _nt4_vault_load = h._nt4_vault_load
    _re = h._re
    re = h.re
    time = h.time
    _act = str(args.get("action") or "").strip().lower()
    _site = str(args.get("site") or "").strip()[:300]
    _user = str(args.get("user") or "").strip()[:200]
    _pwd = str(args.get("password") or "")
    if _act not in ("add", "list", "use", "remove"):
        return {"ok": False, "err": "action must be add|list|use|remove"}
    _fer = _nt4_vault_f()
    if _fer is None:
        return {"ok": False, "err": "vault is not available (cryptography/GAMA_VAULT_KEY)"}
    if _act in ("add", "remove", "use") and not _site:
        return {"ok": False, "err": "site je obavezan"}
    if _act in ("add", "remove", "use") and not _user:
        return {"ok": False, "err": "user je obavezan"}
    if _act == "list":
        _d = _nt4_vault_load()
        _items = []
        for _s, _us in _d.items():
            if _site and _s != _site:
                continue
            if not isinstance(_us, dict):
                continue
            for _u, _rec in _us.items():
                if not isinstance(_rec, dict):
                    continue
                _items.append({"site": _s, "user": _u, "mask": "****",
                               "fields": list((_rec.get("fields") or {}).keys()),
                               "ts": _rec.get("ts")})
        return {"ok": True, "items": _items, "count": len(_items)}
    if _act == "add":
        if not _pwd:
            return {"ok": False, "err": "password je obavezan"}
        with _NT4_LCK["vault"]:
            _d = _nt4_vault_load()
            _s = _d.get(_site) if isinstance(_d.get(_site), dict) else {}
            _fields = args.get("fields") if isinstance(args.get("fields"), dict) else {}
            _s[_user] = {"password": _fer.encrypt(_pwd.encode("utf-8")).decode("ascii"),
                         "fields": {str(k)[:100]: str(v)[:500] for k, v in _fields.items()},
                         "ts": int(time.time())}
            _d[_site] = _s
            if not _nt4_json_save(_NT4_VAULT, _d, 0o600):
                return {"ok": False, "err": "cannot write _vault.json"}
        _clear_gw_cache()
        return {"ok": True, "site": _site, "user": _user, "saved": True, "mask": "****"}
    if _act == "remove":
        with _NT4_LCK["vault"]:
            _d = _nt4_vault_load()
            _s = _d.get(_site) if isinstance(_d.get(_site), dict) else {}
            if _user not in _s:
                return {"ok": False, "err": "record does not exist"}
            _s.pop(_user, None)
            if _s:
                _d[_site] = _s
            else:
                _d.pop(_site, None)
            if not _nt4_json_save(_NT4_VAULT, _d, 0o600):
                return {"ok": False, "err": "cannot write _vault.json"}
        _clear_gw_cache()
        return {"ok": True, "site": _site, "user": _user, "removed": True}
    # use
    _d = _nt4_vault_load()
    _rec = (_d.get(_site) or {}).get(_user) if isinstance(_d.get(_site), dict) else None
    if not isinstance(_rec, dict):
        return {"ok": False, "err": "record does not exist"}
    try:
        _pwd = _fer.decrypt(str(_rec.get("password") or "").encode("ascii")).decode("utf-8")
    except Exception:
        return {"ok": False, "err": "cannot decrypt record"}
    _fields = args.get("fields") if isinstance(args.get("fields"), dict) else {}
    _labels = {}
    for _k, _v in _fields.items():
        _labels[str(_k)] = str(_v)
    _user_keys = ("user", "username", "email", "korisnik", "korisnicko", "korisnicko ime", "login")
    _pwd_keys = ("password", "pass", "lozinka", "sifra", "pwd")
    for _k in list(_labels.keys()):
        _lk = _k.lower().strip()
        if _lk in _user_keys:
            _labels[_k] = _user
        elif _lk in _pwd_keys:
            _labels[_k] = _pwd
    if not _labels:
        _labels = {"Username": _user, "Password": _pwd}
    elif not any(str(k).lower().strip() in _pwd_keys for k in _labels):
        _labels["Password"] = _pwd
    _plan = [{"label": _k, "value": ("******" if _v == _pwd else _v)} for _k, _v in _labels.items()]
    if bool(args.get("dry_run")):
        return {"ok": True, "dry_run": True, "site": _site, "user": _user,
                "plan": _plan, "filled": 0, "total": len(_plan)}
    _opened = False
    if re.match(r"^https?://", _site, _re.I):
        _o = _nt4_cdp({"action": "open", "url": _site}, 30)
        _opened = bool(_o.get("ok", True)) and not _o.get("err")
    _filled = 0
    _errs = []
    _deadline = time.time() + 50.0
    for _k, _v in _labels.items():
        if time.time() > _deadline:
            _errs.append("timeout")
            break
        _r = _nt4_cdp({"action": "fill_label", "label": _k, "value": _v}, 20)
        if _r.get("ok"):
            _filled += 1
        else:
            _errs.append("%s: %s" % (_k, str(_r.get("err") or _r.get("out") or "")[:120]))
    return {"ok": _filled > 0, "site": _site, "user": _user, "opened": _opened,
            "filled": _filled, "total": len(_labels), "labels": list(_labels.keys()),
            "errs": _errs[:10]}


