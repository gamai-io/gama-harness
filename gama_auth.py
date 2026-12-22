#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_auth — nezavisan auth sloj za GAMA harness.

Tokeni se cuvaju ISKLJUCIVO kao sha256 hash u JSON fajlu
(default /opt/gama-harness/tokens.json, chmod 600). Plaintext token se
vraca samo jednom, iz add_token(); nikad se ne upisuje na disk.

Funkcije:
  hash_token(t)                 -> sha256 hex
  add_token(name, scopes, ...)  -> {ok, token, id, expires_at}
  revoke(name)                  -> {ok, id}
  list_tokens()                 -> [{id, scopes, rpm, daily, disabled, created, expires_at, expired}]
  check(token, scope=None)      -> {ok, id, scopes, err?}
  allow(token_id, cost=1)       -> {ok, remaining_rpm, remaining_daily, retry_after?}
  snapshot()                    -> {tokens: [{... calls, denied, remaining_*}], count}

RBAC (roles na tokenu, opciono; stari tokeni bez role ostaju isti):
  normalize_role(role)          -> kanonska rola ili None (owner alias -> admin)
  role_scopes(role)             -> lista scope-ova za rolu (kopija)
  token_role(token)             -> rola tokena ili None
  require_role(token, role)     -> bool (validan token + svi scope-ovi role; admin pokriva sve)

Role: viewer (read,chat), developer (read,chat,write),
approver (read,chat,approvals), admin (read,chat,write,admin,approvals).

Stanje potrosnje (rpm = klizni prozor 60 s, dnevni brojac po datumu) je u
memoriji procesa; tokeni i prava su na disku. Thread-safe (RLock),
stdlib only, bez mreze. Upis je atomski: tmp + os.replace, chmod 600.
Korumpiran JSON -> prazna lista bez crasha; add_token ga zamijeni validnim.
NE dira gama_harness.py.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import hmac
import json
import os
import secrets
import sys
import tempfile
import threading
import time

DEFAULT_TOKENS_PATH = "/opt/gama-harness/tokens.json"
ENV_TOKENS_PATH = "GAMA_AUTH_TOKENS"
# RBAC_V1: "approvals" je novi, opcioni scope; postojeci scope-ovi ostaju isti.
KNOWN_SCOPES = ("read", "chat", "write", "admin", "approvals")
# RBAC_V1: role -> tacni scope-ovi (effective scopes zamjenjuju scope-ove kad role postoji).
ROLE_SCOPES = {
    "viewer": ("read", "chat"),
    "developer": ("read", "chat", "write"),
    "approver": ("read", "chat", "approvals"),
    "admin": ("read", "chat", "write", "admin", "approvals"),
}
# "owner" je alias za "admin" (kompatibilnost sa postojecim nazivom).
ROLE_ALIASES = {"owner": "admin", "superadmin": "admin"}
ROLE_ORDER = ("viewer", "developer", "approver", "admin")
WINDOW = 60.0

_LOCK = threading.RLock()
_STATE = {}


def _path(path=None):
    # GAMA_AUTH_TOKENS se koristi i kao ON/OFF flag harnessa (1/true/on/yes),
    # pa se takve vrijednosti NE tretiraju kao putanja.
    if path:
        return path
    _v = os.environ.get(ENV_TOKENS_PATH)
    if _v and str(_v).strip().lower() not in ("1", "true", "on", "yes"):
        return _v
    _explicit = os.environ.get("GAMA_AUTH_TOKENS_PATH") or os.environ.get("GAMA_AUTH_TOKENS_FILE")
    if _explicit:
        return _explicit
    return DEFAULT_TOKENS_PATH


def _int(value, default):
    try:
        if isinstance(value, bool):
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def hash_token(token):
    """sha256 hex; prima str ili bytes."""
    data = token if isinstance(token, bytes) else str(token).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _expiry(value):
    """expires_at -> epoch sekundi ili None (bez polja = nikad ne istice)."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def is_expired(rec, now=None):
    """True ako zapis ima expires_at u proslosti."""
    exp = _expiry(rec.get("expires_at"))
    if exp is None:
        return False
    wall = time.time() if now is None else now
    return exp < wall


_LOAD_CACHE = {"sig": None, "data": None, "ts": 0.0}


def _load(path=None):
    """Vrati listu tokena; korumpiran/nepostojeci fajl -> [].
    AUTH_LOAD_CACHE_V1 (2026-11-30): kes po (mtime,size) — prije je svaki zahtjev citao fajl
    pod _LOCK (44 threada cekalo pod 87 paralelnih zahtjeva)."""
    try:
        _fp = _path(path)
        _st = os.stat(_fp)
        _sig = (_fp, int(_st.st_mtime), int(_st.st_size))
    except Exception:
        return []
    try:
        if _LOAD_CACHE["sig"] == _sig and (time.time() - float(_LOAD_CACHE["ts"] or 0)) < 5.0:
            return list(_LOAD_CACHE["data"] or [])
    except Exception:
        pass
    try:
        with open(_path(path), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    if isinstance(data, dict):
        data = data.get("tokens")
    if not isinstance(data, list):
        return []
    out = []
    for rec in data:
        if not isinstance(rec, dict):
            continue
        tid = rec.get("id")
        thash = rec.get("hash")
        if not isinstance(tid, str) or not tid:
            continue
        if not isinstance(thash, str) or not thash:
            continue
        scopes = rec.get("scopes")
        if not isinstance(scopes, list):
            scopes = []
        # RBAC_V1: ako zapis ima role, efektivni scope-ovi su TACNO scope-ovi role
        # (ne union sa starim scopes poljem). Nepoznata rola -> fail-closed (bez scope-ova).
        role_raw = rec.get("role")
        role = None
        if role_raw is not None and not isinstance(role_raw, bool) and str(role_raw).strip() != "":
            role = normalize_role(role_raw)
            scopes = list(ROLE_SCOPES[role]) if role is not None else []
        out.append({
            "id": tid,
            "hash": thash.lower(),
            "scopes": [str(s) for s in scopes],
            "role": role,
            "rpm": max(1, _int(rec.get("rpm"), 60)),
            "daily": max(1, _int(rec.get("daily"), 1000)),
            "created": _int(rec.get("created"), 0),
            "disabled": bool(rec.get("disabled", False)),
            "expires_at": _expiry(rec.get("expires_at")),
        })
    try:
        _LOAD_CACHE.update({"sig": _sig, "data": list(out), "ts": time.time()})
    except Exception:
        import contextlib as _cl
        with _cl.suppress(Exception):
            pass
    return out


def _save(tokens, path=None):
    """Atomski upis (tmp + os.replace), chmod 600."""
    target = _path(path)
    parent = os.path.dirname(target) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tokens.", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"tokens": tokens}, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
        with contextlib.suppress(OSError):
            os.chmod(target, 0o600)
        with contextlib.suppress(Exception):
            _LOAD_CACHE.update({"sig": None, "data": None, "ts": 0.0})
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _normalize_scopes(scopes):
    if isinstance(scopes, str):
        scopes = scopes.split(",")
    if not isinstance(scopes, (list, tuple)):
        return None, "bad scopes"
    out = []
    for s in scopes:
        s = str(s).strip()
        if not s:
            continue
        if s not in KNOWN_SCOPES:
            return None, "bad scope: %s" % s
        if s not in out:
            out.append(s)
    if not out:
        return None, "no scopes"
    return out, None


def normalize_role(role):
    """Vrati kanonsku rolu ('viewer','developer','approver','admin') ili None.

    Case-insensitive; 'owner'/'superadmin' -> 'admin'. Prazno/nepoznato -> None.
    """
    if role is None or isinstance(role, bool):
        return None
    r = str(role).strip().lower()
    if not r:
        return None
    r = ROLE_ALIASES.get(r, r)
    return r if r in ROLE_SCOPES else None


def role_scopes(role):
    """Vrati kopiju liste scope-ova za rolu. Nepoznata rola -> ValueError."""
    r = normalize_role(role)
    if r is None:
        raise ValueError("unknown role: %r" % (role,))
    return list(ROLE_SCOPES[r])


def _role_scopes_from_input(scopes):
    """Normalizuj scope-ove koji su zadati uz rolu (smiju biti samo podskup role)."""
    if scopes is None:
        return [], None
    if isinstance(scopes, str):
        parts = [x.strip() for x in scopes.split(",") if x.strip()]
    elif isinstance(scopes, (list, tuple)):
        parts = [str(x).strip() for x in scopes if str(x).strip()]
    else:
        return None, "bad scopes"
    return parts, None


def _env_default_ttl_days():
    """GAMA_TOKEN_DEFAULT_TTL_DAYS -> pozitivan int ili None (nevalidan se ignorise)."""
    raw = os.environ.get("GAMA_TOKEN_DEFAULT_TTL_DAYS")
    if raw is None or not str(raw).strip():
        return None
    try:
        days = int(str(raw).strip())
    except (TypeError, ValueError):
        return None
    return days if days > 0 else None


def add_token(name, scopes=None, rpm=60, daily=1000, ttl_days=None, path=None, role=None):
    """Novi token. Plaintext se vraca JEDNOM i nigdje ne cuva.

    ttl_days: ako je zadat, expires_at = now + ttl_days*86400; inace None
    (token nikad ne istice). Ako ttl_days nije zadat a scope sadrzi "admin"
    i env GAMA_TOKEN_DEFAULT_TTL_DAYS je pozitivan int, koristi se taj TTL.
    Bez env varijable ponasanje je nepromijenjeno (nikad ne istice).

    RBAC_V1: opciono `role` (viewer|developer|approver|admin, owner alias).
    Ako je rola zadata, efektivni scope-ovi su TACNO role_scopes(role), a
    zapis dobija i "role" polje. Ako su uz rolu zadati i scopes, smiju biti
    samo podskup role (bez eskalacije); prazno -> rola odredjuje scope-ove.
    Stari pozivi bez role rade identicno kao prije.
    """
    if not isinstance(name, str) or not name.strip():
        return {"ok": False, "err": "bad name"}
    name = name.strip()
    canon_role = None
    if role is not None and not isinstance(role, bool) and str(role).strip() != "":
        canon_role = normalize_role(role)
        if canon_role is None:
            return {"ok": False, "err": "bad role: %s" % str(role)[:40]}
    if canon_role is not None:
        eff = list(ROLE_SCOPES[canon_role])
        given, gerr = _role_scopes_from_input(scopes)
        if gerr:
            return {"ok": False, "err": gerr}
        bad = [s for s in given if s not in eff]
        if bad:
            return {"ok": False, "err": "scope not in role: %s" % ",".join(bad)}
        norm = eff
    else:
        norm, err = _normalize_scopes(scopes)
        if err:
            return {"ok": False, "err": err}
    now = int(time.time())
    expires_at = None
    if ttl_days is not None:
        ttl = _int(ttl_days, 0)
        if ttl <= 0:
            return {"ok": False, "err": "bad ttl_days"}
        expires_at = now + ttl * 86400
    elif "admin" in norm:
        env_ttl = _env_default_ttl_days()
        if env_ttl is not None:
            expires_at = now + env_ttl * 86400
    token = secrets.token_urlsafe(32)
    rec = {
        "id": name,
        "hash": hash_token(token),
        "scopes": norm,
        "rpm": max(1, _int(rpm, 60)),
        "daily": max(1, _int(daily, 1000)),
        "created": now,
        "disabled": False,
        "expires_at": expires_at,
    }
    if canon_role is not None:
        rec["role"] = canon_role
    with _LOCK:
        tokens = _load(path)
        if any(t["id"] == name for t in tokens):
            return {"ok": False, "err": "exists", "id": name}
        tokens.append(rec)
        _save(tokens, path)
    out = {"ok": True, "token": token, "id": name, "expires_at": expires_at}
    if canon_role is not None:
        out["role"] = canon_role
    return out


def revoke(name, path=None):
    if not isinstance(name, str) or not name:
        return {"ok": False, "err": "bad name"}
    with _LOCK:
        tokens = _load(path)
        kept = [t for t in tokens if t["id"] != name]
        if len(kept) == len(tokens):
            return {"ok": False, "err": "not found", "id": name}
        _save(kept, path)
        _STATE.pop(name, None)
    return {"ok": True, "id": name}


def list_tokens(path=None):
    """Javni prikaz — bez hash-eva i bez tokena."""
    with _LOCK:
        tokens = _load(path)
    now = time.time()
    return [
        {
            "id": t["id"],
            "scopes": list(t["scopes"]),
            "role": t.get("role") or None,
            "rpm": t["rpm"],
            "daily": t["daily"],
            "disabled": t["disabled"],
            "created": t["created"],
            "expires_at": t["expires_at"],
            "expired": is_expired(t, now),
        }
        for t in sorted(tokens, key=lambda x: x["id"])
    ]


def _read_raw(path=None):
    """Vrati (records, err) iz tokens fajla bez normalizacije.

    Nedostajuci fajl -> ([], None). Korumpiran/nepravilan JSON -> (None, 'corrupt').
    """
    fp = _path(path)
    if not os.path.exists(fp):
        return [], None
    try:
        with open(fp, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, UnicodeError):
        return None, "corrupt"
    if isinstance(data, dict):
        data = data.get("tokens")
    if not isinstance(data, list):
        return None, "corrupt"
    return data, None


_STATES = ("active", "expired", "disabled", "no-expiry")


def _record_state(rec, now=None):
    """Jedno od: active, expired, disabled, no-expiry."""
    if not isinstance(rec, dict):
        return "no-expiry"
    if rec.get("disabled"):
        return "disabled"
    if is_expired(rec, now):
        return "expired"
    if _expiry(rec.get("expires_at")) is None:
        return "no-expiry"
    return "active"


def _state_counts():
    d = {s: 0 for s in _STATES}
    d["no_expiry"] = 0
    return d


def prune_tokens(path=None, dry_run=True, keep_active=True):
    """Ukloni disabled i expired zapise iz tokens fajla.

    dry_run=True (default): samo izvijesti, ne pise nista.
    dry_run=False: atomski upis (tmp + os.replace, chmod 600).
    Aktivni tokeni se NIKAD ne brisu (keep_active=True default; bez obzira na
    vrijednost parametra aktivni ostaju). Korumpiran fajl -> {ok: False,
    err: 'corrupt tokens file'}, fajl se NE dira.
    """
    del keep_active  # aktivni se nikad ne brisu
    with _LOCK:
        raw, err = _read_raw(path)
        if err:
            out = {
                "ok": False,
                "err": "corrupt tokens file",
                "dry_run": bool(dry_run),
                "written": False,
                "total": 0,
                "kept": 0,
                "removed": 0,
                "removed_ids": [],
                "removed_disabled": 0,
                "removed_expired": 0,
                "would_remove": 0,
            }
            return out
        now = time.time()
        kept = []
        removed_ids = []
        removed_disabled = 0
        removed_expired = 0
        for rec in raw:
            state = _record_state(rec, now)
            if state == "disabled":
                removed_disabled += 1
                removed_ids.append(rec.get("id") if isinstance(rec, dict) else None)
            elif state == "expired":
                removed_expired += 1
                removed_ids.append(rec.get("id") if isinstance(rec, dict) else None)
            else:
                kept.append(rec)
        total = len(raw)
        removed = total - len(kept)
        summary = {
            "ok": True,
            "dry_run": bool(dry_run),
            "written": False,
            "total": total,
            "kept": len(kept),
            "removed": removed,
            "removed_ids": removed_ids,
            "removed_disabled": removed_disabled,
            "removed_expired": removed_expired,
            "would_remove": removed if dry_run else 0,
        }
        if not dry_run and removed:
            _save(kept, path)
            summary["written"] = True
        return summary


def token_report(path=None):
    """Brojevi tokena po scopeu i stanju (active/expired/disabled/no-expiry).

    Ne vraca hash-eve, plaintext tokene ni listu id-eva. Korumpiran fajl ->
    {ok: False, err: 'corrupt tokens file', ...} bez crasha.
    """
    with _LOCK:
        raw, err = _read_raw(path)
    if err:
        return {
            "ok": False,
            "err": "corrupt tokens file",
            "total": 0,
            "count": 0,
            "states": _state_counts(),
            "by_scope": {},
            "by_role": {},
        }
    now = time.time()
    states = _state_counts()
    by_scope = {}
    by_role = {}
    for rec in raw:
        state = _record_state(rec, now)
        states[state] += 1
        if state == "no-expiry":
            states["no_expiry"] += 1
        # RBAC_V1: broj tokena po roli (bez izlistavanja id-eva/hash-eva).
        _rr = None
        if isinstance(rec, dict) and rec.get("role") not in (None, ""):
            _rr = normalize_role(rec.get("role")) or "invalid"
        _rk = _rr or "none"
        by_role[_rk] = by_role.get(_rk, 0) + 1
        scopes = rec.get("scopes") if isinstance(rec, dict) else None
        if not isinstance(scopes, list):
            scopes = []
        for scope in sorted({str(s) for s in scopes}):
            row = by_scope.get(scope)
            if row is None:
                row = _state_counts()
                row["total"] = 0
                by_scope[scope] = row
            row[state] += 1
            if state == "no-expiry":
                row["no_expiry"] += 1
            row["total"] += 1
    total = len(raw)
    return {
        "ok": True,
        "total": total,
        "count": total,
        "states": states,
        "by_scope": by_scope,
        "by_role": by_role,
    }


def check(token, scope=None, path=None):
    """Timing-safe provjera tokena i (opciono) scopa.

    Ako zapis ima expires_at u proslosti -> {ok: False, err: "token istekao",
    expired: True}. Tokeni bez expires_at nikad ne isticu.
    """
    if not isinstance(token, str) or not token:
        return {"ok": False, "err": "missing token"}
    digest = hash_token(token)
    tokens = _load(path)   # AUTH_NO_LOCK_IO_V1: kes u _load; bez drzanja locka preko I/O
    match = None
    disabled = None
    expired = None
    wall = time.time()
    # Namjerno prolazimo kroz SVE zapise (bez ranog izlaza) radi timing-safe.
    for rec in tokens:
        if hmac.compare_digest(rec["hash"], digest):
            if rec["disabled"]:
                disabled = rec
            elif is_expired(rec, wall):
                expired = rec
            else:
                match = rec
    if match is None:
        if disabled is not None:
            return {"ok": False, "id": disabled["id"],
                    "scopes": list(disabled["scopes"]), "err": "disabled"}
        if expired is not None:
            return {"ok": False, "id": expired["id"],
                    "scopes": list(expired["scopes"]),
                    "err": "token istekao", "expired": True}
        return {"ok": False, "err": "invalid token"}
    if scope:
        need = [scope] if isinstance(scope, str) else [str(s) for s in scope]
        missing = [s for s in need if not _scope_allowed(match["scopes"], s, match.get("role"))]
        if missing:
            return {"ok": False, "id": match["id"],
                    "scopes": list(match["scopes"]),
                    "role": match.get("role") or None,
                    "err": "scope: " + ",".join(missing)}
    return {"ok": True, "id": match["id"], "scopes": list(match["scopes"]),
            "role": match.get("role") or None}


def _scope_allowed(scopes, need, role=None):
    """Da li lista scope-ova zadovoljava trazeni scope.

    - "admin" pokriva sve (kompatibilnost sa starim admin tokenima).
    - Legacy token BEZ role sa "write" i dalje smije "approvals" (stari write je
      pokrivao /approve); role token mora imati eksplicitan "approvals" scope.
    """
    sc = {str(s).strip().lower() for s in (scopes or [])}
    nd = str(need or "").strip().lower()
    if not nd:
        return True
    if "admin" in sc:
        return True
    if nd in sc:
        return True
    return bool(nd == "approvals" and "write" in sc and not role)


def token_role(token, path=None):
    """Vrati kanonsku rolu validnog tokena ili None (nevalidan/bez role)."""
    r = check(token, path=path)
    if not isinstance(r, dict) or not r.get("ok"):
        return None
    return r.get("role") or None


def require_role(token, role, path=None):
    """True ako je token validan i zadovoljava trazenu rolu.

    Rola je zadovoljena ako token ima sve scope-ove te role (admin scope
    pokriva sve). Nepoznata rola -> False (fail-closed).
    """
    want = normalize_role(role)
    if want is None:
        return False
    r = check(token, path=path)
    if not isinstance(r, dict) or not r.get("ok"):
        return False
    sc = {str(s).strip().lower() for s in (r.get("scopes") or [])}
    if "admin" in sc:
        return True
    return set(ROLE_SCOPES[want]).issubset(sc)


def _today(wall=None):
    return time.strftime("%Y-%m-%d", time.localtime(wall if wall is not None else time.time()))


def _state_for(tid, wall=None):
    day = _today(wall)
    st = _STATE.get(tid)
    if st is None:
        st = {"hits": [], "day": day, "daily": 0, "calls": 0, "denied": 0}
        _STATE[tid] = st
    elif st["day"] != day:
        st["day"] = day
        st["daily"] = 0
    return st


def _live_hits(st, now):
    return [(ts, c) for (ts, c) in st["hits"] if now - ts < WINDOW]


def _seconds_to_midnight(wall):
    lt = time.localtime(wall)
    nxt = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + 1, 0, 0, 0, 0, 0, -1))
    return max(1, round(nxt - wall))


def allow(token_id, cost=1, path=None):
    """Rate limit + dnevna kvota za token_id (klizni prozor 60 s).

    NE provjerava expires_at — istek se provjerava samo u check().
    """
    try:
        cost = int(cost)
    except (TypeError, ValueError):
        return {"ok": False, "err": "bad cost"}
    if cost < 1:
        cost = 1
    now = time.monotonic()
    wall = time.time()
    # AUTH_ALLOW_NO_LOCK_IO_V1: _load (stat/read/json) VAN _LOCK; lock samo za _STATE.
    _tokens = _load(path)
    with _LOCK:
        rec = next((t for t in _tokens if t["id"] == token_id), None)
        if rec is None:
            return {"ok": False, "err": "unknown token", "id": token_id,
                    "remaining_rpm": 0, "remaining_daily": 0}
        st = _state_for(token_id, wall)
        if rec["disabled"]:
            st["denied"] += 1
            return {"ok": False, "err": "disabled", "id": token_id,
                    "remaining_rpm": rec["rpm"],
                    "remaining_daily": max(0, rec["daily"] - st["daily"])}
        st["hits"] = _live_hits(st, now)
        used = sum(c for _, c in st["hits"])
        if used + cost > rec["rpm"]:
            st["denied"] += 1
            retry = WINDOW - (now - st["hits"][0][0]) if st["hits"] else WINDOW
            return {"ok": False, "err": "rpm", "id": token_id,
                    "remaining_rpm": max(0, rec["rpm"] - used),
                    "remaining_daily": max(0, rec["daily"] - st["daily"]),
                    "retry_after": round(max(0.0, retry), 3)}
        if st["daily"] + cost > rec["daily"]:
            st["denied"] += 1
            return {"ok": False, "err": "daily", "id": token_id,
                    "remaining_rpm": max(0, rec["rpm"] - used),
                    "remaining_daily": max(0, rec["daily"] - st["daily"]),
                    "retry_after": _seconds_to_midnight(wall)}
        st["hits"].append((now, cost))
        st["daily"] += cost
        st["calls"] += 1
        used += cost
        return {"ok": True, "id": token_id,
                "remaining_rpm": max(0, rec["rpm"] - used),
                "remaining_daily": max(0, rec["daily"] - st["daily"])}


def snapshot(path=None):
    """Statistika po tokenu (calls, denied, remaining) — bez tajni."""
    now = time.monotonic()
    day = _today()
    out = []
    _tokens_snap = _load(path)
    with _LOCK:
        tokens = _tokens_snap
        for rec in tokens:
            st = _STATE.get(rec["id"])
            used = sum(c for _, c in _live_hits(st, now)) if st else 0
            daily_used = st["daily"] if st and st["day"] == day else 0
            out.append({
                "id": rec["id"],
                "scopes": list(rec["scopes"]),
                "role": rec.get("role") or None,
                "rpm": rec["rpm"],
                "daily": rec["daily"],
                "disabled": rec["disabled"],
                "created": rec["created"],
                "expires_at": rec["expires_at"],
                "expired": is_expired(rec),
                "calls": st["calls"] if st else 0,
                "denied": st["denied"] if st else 0,
                "remaining_rpm": max(0, rec["rpm"] - used),
                "remaining_daily": max(0, rec["daily"] - daily_used),
            })
    return {"tokens": out, "count": len(out)}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gama_auth.py", description="GAMA auth tokeni")
    ap.add_argument("--path", default=None,
                    help="tokens JSON (default: env %s ili %s)" % (ENV_TOKENS_PATH, DEFAULT_TOKENS_PATH))
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="dodaj token")
    p_add.add_argument("name")
    p_add.add_argument("--scopes", default=None,
                       help="scope-ovi (default: read; ako je --role zadan, rola odredjuje scope-ove)")
    p_add.add_argument("--role", default=None,
                       help="RBAC rola: viewer|developer|approver|admin (owner alias za admin)")
    p_add.add_argument("--rpm", type=int, default=60)
    p_add.add_argument("--daily", type=int, default=1000)
    p_add.add_argument("--ttl-days", type=int, default=None,
                       help="rok vazenja u danima (default: nikad ne istice)")
    p_add.add_argument("--json", action="store_true")

    p_list = sub.add_parser("list", help="prikazi tokene")
    p_list.add_argument("--json", action="store_true")

    p_rev = sub.add_parser("revoke", help="opozovi token")
    p_rev.add_argument("name")
    p_rev.add_argument("--json", action="store_true")

    p_chk = sub.add_parser("check", help="provjeri token")
    p_chk.add_argument("token")
    p_chk.add_argument("--scope", default=None)
    p_chk.add_argument("--role", default=None, help="trazi minimalnu rolu (npr. developer)")
    p_chk.add_argument("--json", action="store_true")

    p_roles = sub.add_parser("roles", help="prikazi role -> scope-ove")
    p_roles.add_argument("--json", action="store_true")

    p_prune = sub.add_parser("prune", help="ukloni disabled/expired tokene")
    p_prune.add_argument("--apply", action="store_true",
                         help="stvarno upisi (default: dry-run)")
    p_prune.add_argument("--json", action="store_true")

    p_rep = sub.add_parser("report", help="brojevi po scope/stanju (bez tajni)")
    p_rep.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    path = args.path

    if args.cmd == "add":
        # RBAC_V1: bez --role i bez --scopes default je "read" (staro ponasanje).
        _scopes = args.scopes
        if _scopes is None and not args.role:
            _scopes = "read"
        res = add_token(args.name, _scopes, rpm=args.rpm, daily=args.daily,
                        ttl_days=args.ttl_days, path=path, role=args.role)
    elif args.cmd == "list":
        res = {"ok": True, "tokens": list_tokens(path)}
    elif args.cmd == "revoke":
        res = revoke(args.name, path=path)
    elif args.cmd == "roles":
        res = {"ok": True,
               "roles": {r: list(ROLE_SCOPES[r]) for r in ROLE_ORDER},
               "aliases": dict(ROLE_ALIASES)}
    elif args.cmd == "prune":
        res = prune_tokens(path, dry_run=not args.apply)
    elif args.cmd == "report":
        res = token_report(path)
    else:
        res = check(args.token, scope=args.scope, path=path)
        if res.get("ok") and args.role and not require_role(args.token, args.role, path=path):
            res = {"ok": False, "id": res.get("id"), "scopes": res.get("scopes"),
                   "role": res.get("role"), "err": "role: " + str(args.role)}

    if args.json:
        print(json.dumps(res, ensure_ascii=False, sort_keys=True))
    elif args.cmd == "list":
        for t in res["tokens"]:
            print("%s\tscopes=%s\trole=%s\trpm=%s\tdaily=%s\tdisabled=%s\tcreated=%s\texpires_at=%s\texpired=%s" % (
                t["id"], ",".join(t["scopes"]), t.get("role") or "-", t["rpm"], t["daily"],
                t["disabled"], t["created"],
                t["expires_at"] if t["expires_at"] is not None else "never",
                t["expired"]))
    elif args.cmd == "add":
        print(res["token"] if res.get("ok") else "ERR: %s" % res.get("err"))
    elif args.cmd == "roles":
        for r, sc in res["roles"].items():
            print("%s\t%s" % (r, ",".join(sc)))
    elif args.cmd == "check":
        print("OK id=%s scopes=%s role=%s" % (res.get("id"), ",".join(res.get("scopes") or []),
                                              res.get("role") or "-")
              if res.get("ok") else "DENY: %s" % res.get("err"))
    elif args.cmd == "prune":
        if res.get("ok"):
            print("OK dry_run=%s total=%s kept=%s removed=%s written=%s" % (
                res["dry_run"], res["total"], res["kept"], res["removed"], res["written"]))
        else:
            print("ERR: %s" % res.get("err"))
    elif args.cmd == "report":
        print("OK total=%s states=%s" % (res.get("total"), res.get("states"))
              if res.get("ok") else "ERR: %s" % res.get("err"))
    else:
        print("OK %s" % res.get("id") if res.get("ok") else "ERR: %s" % res.get("err"))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
