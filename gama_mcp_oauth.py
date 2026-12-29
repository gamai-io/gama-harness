#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_mcp_oauth.py - OAuth 2.1 Authorization Code + PKCE for GAMA MCP servers.

Standalone (stdlib only). Does not touch gama_harness.py, gama_mcp_native.py, or
gama_mcp_stdio.py. Reads the `oauth` block from the MCP registry (mcp_servers.json) and
keeps tokens in a separate store (mode 0600, atomic write, flock).

Registry (per server):
  "oauth": {
    "authorization_endpoint": "https://id.example.com/authorize",
    "token_endpoint": "https://id.example.com/token",
    "client_id": "gama-mcp",
    "scopes": ["openid", "mcp.read"],
    "redirect_uri": "http://127.0.0.1:8765/callback",
    "client_secret_ref": "env:MCP_OAUTH_SECRET",
    "token_auth_method": "client_secret_post"
  }

Native aliases accepted by gama_mcp_native also work:
authorize_url/auth_url, token_url, client_id_ref, secret_ref.

Flow: start() -> user opens URL -> complete(code, state) -> refresh().
The API never prints access/refresh tokens; the CLI prints only status.

Examples:
  python3 gama_mcp_oauth.py status --json
  python3 gama_mcp_oauth.py start --server notion --json
  python3 gama_mcp_oauth.py complete --server notion --code CODE --state STATE --json
  python3 gama_mcp_oauth.py refresh --server notion --json
  python3 gama_mcp_oauth.py selftest --json
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import fcntl
except Exception:
    fcntl = None

VERSION = "1.0"
WORKDIR = os.path.expanduser(os.environ.get("GAMA_HARNESS_WORKDIR") or "~/.gamacode")
_DATA_ROOT = os.path.abspath(os.path.expanduser(os.environ["GAMA_DATA_DIR"])) if os.environ.get("GAMA_DATA_DIR") else WORKDIR
SERVERS_PATH = os.path.expanduser(os.environ.get("GAMA_MCP_SERVERS_PATH") or os.path.join(_DATA_ROOT, "mcp_servers.json"))
STORE_PATH = os.path.expanduser(os.environ.get("GAMA_MCP_OAUTH_STORE") or os.path.join(_DATA_ROOT, "_mcp_oauth_tokens.json"))
TIMEOUT = float(os.environ.get("GAMA_OAUTH_TIMEOUT") or 20)
PENDING_TTL = int(os.environ.get("GAMA_OAUTH_PENDING_TTL") or 600)
REFRESH_SKEW = 30
MAX_BODY = 65536
CONTAINERS = ("servers", "mcpServers", "mcp")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
CFG_KEYS = {
    "provider", "notes", "enabled",
    "authorization_endpoint", "authorize_url", "auth_url",
    "token_endpoint", "token_url",
    "client_id", "client_id_ref",
    "client_secret_ref", "secret_ref",
    "scopes", "redirect_uri", "token_auth_method",
    "audience", "resource",
}
SECRET_KEYS = {
    "access_token", "refresh_token", "id_token", "token", "secret",
    "client_secret", "password", "api_key", "apikey", "key", "bearer",
}
AUTH_METHODS = {"client_secret_post", "client_secret_basic", "none"}


class OAuthError(RuntimeError):
    """OAuth greska; nosi RFC 6749 polja (error, error_description, error_uri), HTTP status i code."""

    def __init__(self, message="", error=None, error_description=None, status=None,
                 code=None, error_uri=None):
        super().__init__(message)
        self.error = error
        self.error_description = error_description
        self.error_uri = error_uri
        self.status = status
        self.code = code if code is not None else error


_REFRESH_LOCKS = {}
_REFRESH_LOCKS_GUARD = threading.Lock()


def _refresh_lock(store_path: str, server: str):
    key = (os.path.abspath(os.path.expanduser(store_path)), server)
    with _REFRESH_LOCKS_GUARD:
        lock = _REFRESH_LOCKS.get(key)
        if lock is None:
            lock = _REFRESH_LOCKS[key] = threading.RLock()
        return lock


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise OAuthError("token endpoint vratio redirect (%s) - odbijeno" % code)


_OPENER = urllib.request.build_opener(_NoRedirect)


def _now() -> float:
    return time.time()


def _iso(ts=None) -> str:
    ts = _now() if ts is None else float(ts)
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _pkce_pair() -> tuple:
    verifier = secrets.token_urlsafe(64)
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def _sanitize(text, limit=200) -> str:
    text = CTRL_RE.sub(" ", str(text or "")).strip()
    return text[:limit]


@contextlib.contextmanager
def _locked(path: str):
    lock_path = path + ".lock"
    folder = os.path.dirname(lock_path) or "."
    os.makedirs(folder, exist_ok=True)
    fh = open(lock_path, "a+", encoding="utf-8")
    try:
        try:
            os.chmod(lock_path, 0o600)
        except OSError:
            pass
        if fcntl is not None:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        if fcntl is not None:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        fh.close()


def _read_json(path: str):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError as exc:
        raise OAuthError("%s nije validan JSON: %s" % (os.path.basename(path), exc))
    except OSError as exc:
        raise OAuthError("ne mogu citati %s: %s" % (os.path.basename(path), exc))


def _write_json(path: str, doc: dict) -> None:
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    tmp = "%s.%d.%s.tmp" % (path, os.getpid(), os.urandom(4).hex())
    try:
        _fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(_fd, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2, ensure_ascii=False, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except OSError as exc:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise OAuthError("upis %s nije uspio: %s" % (os.path.basename(path), exc))
    with contextlib.suppress(OSError):
        os.chmod(path, 0o600)


def _empty_store() -> dict:
    return {"version": 1, "updated": None, "tokens": {}, "pending": {}}


def _load_store(path: str) -> dict:
    doc = _read_json(path)
    if doc is None:
        return _empty_store()
    if not isinstance(doc, dict):
        raise OAuthError("token store mora biti JSON objekat")
    if not isinstance(doc.get("tokens"), dict):
        doc["tokens"] = {}
    if not isinstance(doc.get("pending"), dict):
        doc["pending"] = {}
    doc.setdefault("version", 1)
    return doc


def _save_store(path: str, doc: dict) -> None:
    doc["updated"] = _iso()
    _write_json(path, doc)


def _check_name(server: str) -> str:
    name = str(server or "").strip()
    if not NAME_RE.match(name):
        raise OAuthError("neispravno ime servera (^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$)")
    return name


def _safe_url(value: str, what: str, allow_loopback=True) -> str:
    text = str(value or "").strip()
    if not text or len(text) > 2048 or CTRL_RE.search(text):
        raise OAuthError("%s nije ispravan URL" % what)
    parts = urllib.parse.urlsplit(text)
    if not parts.scheme or not parts.netloc or parts.username or parts.password:
        raise OAuthError("%s mora biti apsolutan URL bez userinfo" % what)
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    if scheme == "https":
        pass
    elif scheme == "http" and allow_loopback and host in {"127.0.0.1", "localhost", "::1"}:
        pass
    else:
        raise OAuthError("%s mora biti https (ili http localhost za test)" % what)
    if parts.fragment:
        raise OAuthError("%s ne smije imati fragment" % what)
    return text


def _resolve_ref(ref: str, what: str) -> str:
    text = str(ref or "").strip()
    if len(text) > 512 or CTRL_RE.search(text):
        raise OAuthError("%s ref je neispravan" % what)
    if text.startswith("env:"):
        var = text[4:]
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$", var):
            raise OAuthError("%s ref ima neispravno env ime" % what)
        _allow = set(x.strip() for x in str(os.environ.get("GAMA_MCP_ENV_ALLOW", "") or "").split(",") if x.strip())
        if var not in _allow and not var.startswith(("MCP_", "GAMA_")):
            raise OAuthError("%s env ref %s nije dozvoljen (MCP_*/GAMA_* ili GAMA_MCP_ENV_ALLOW)" % (what, var))
        val = os.environ.get(var, "")
        if not val:
            raise OAuthError("%s: env %s nije postavljen" % (what, var))
        return val.strip()
    if text.startswith("vault:"):
        rel = text[6:]
        if os.path.isabs(rel) or ".." in re.split(r"[\\/]+", rel):
            raise OAuthError("%s vault ref mora biti relativan unutar secrets dir" % what)
        base = os.path.realpath(os.path.expanduser(os.environ.get("GAMA_MCP_SECRETS_DIR") or os.path.join(_DATA_ROOT, "secrets")))
        path = os.path.realpath(os.path.join(base, rel))
        if not (path == base or path.startswith(base + os.sep)):
            raise OAuthError("%s vault ref izlazi iz secrets dir" % what)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                val = fh.read(8192).strip()
        except OSError as exc:
            raise OAuthError("%s: ne mogu citati vault fajl: %s" % (what, exc))
        if not val:
            raise OAuthError("%s: vault fajl je prazan" % what)
        return val
    raise OAuthError("%s ref mora biti env:VAR ili vault:<rel>" % what)


def _servers_doc(path: str):
    doc = _read_json(path)
    if not isinstance(doc, dict):
        raise OAuthError("MCP registar ne postoji ili nije objekat: %s" % path)
    for key in CONTAINERS:
        if isinstance(doc.get(key), dict):
            return doc, key
    raise OAuthError("nepoznat format registra (ocekujem servers/mcpServers/mcp)")


def _load_config(server: str, path=None):
    name = _check_name(server)
    doc, key = _servers_doc(path or SERVERS_PATH)
    entry = doc[key].get(name)
    if not isinstance(entry, dict):
        raise OAuthError("server %r nije u registru" % name)
    raw = entry.get("oauth")
    if not isinstance(raw, dict):
        raise OAuthError("server %r nema oauth konfiguraciju" % name)
    if raw.get("enabled") is False:
        raise OAuthError("oauth za %r je iskljucen" % name)
    for k in raw:
        lowered = str(k).lower()
        if lowered in SECRET_KEYS:
            raise OAuthError("oauth.%s nije dozvoljen; koristi *_ref (env:/vault:)" % k)
        if k not in CFG_KEYS:
            raise OAuthError("nepoznato oauth polje %r" % k)
    authorize = raw.get("authorization_endpoint") or raw.get("authorize_url") or raw.get("auth_url")
    token = raw.get("token_endpoint") or raw.get("token_url")
    if not authorize or not token:
        raise OAuthError("oauth trazi authorization_endpoint i token_endpoint")
    cfg = {
        "server": name,
        "authorize_url": _safe_url(authorize, "authorization_endpoint"),
        "token_url": _safe_url(token, "token_endpoint"),
        "redirect_uri": _safe_url(raw["redirect_uri"], "redirect_uri") if raw.get("redirect_uri") else None,
        "scope": "",
        "scopes": [],
        "client_id": "",
        "client_secret": None,
        "token_auth_method": "none",
        "audience": None,
        "resource": None,
        "provider": _sanitize(raw.get("provider"), 64) or None,
    }
    scopes = raw.get("scopes") or []
    if isinstance(scopes, str):
        scopes = scopes.split()
    if not isinstance(scopes, (list, tuple)) or len(scopes) > 32:
        raise OAuthError("oauth.scopes mora biti lista (max 32)")
    clean_scopes = []
    for item in scopes:
        text = str(item)
        if not text or len(text) > 128 or CTRL_RE.search(text) or " " in text:
            raise OAuthError("neispravan oauth scope")
        clean_scopes.append(text)
    cfg["scopes"] = clean_scopes
    cfg["scope"] = " ".join(clean_scopes)
    if raw.get("client_id") and raw.get("client_id_ref"):
        raise OAuthError("koristi ili client_id ili client_id_ref, ne oba")
    if raw.get("client_id"):
        cid = str(raw["client_id"]).strip()
    elif raw.get("client_id_ref"):
        cid = _resolve_ref(raw["client_id_ref"], "client_id")
    else:
        raise OAuthError("oauth trazi client_id (ili client_id_ref)")
    if not cid or len(cid) > 512 or CTRL_RE.search(cid):
        raise OAuthError("oauth.client_id je neispravan")
    cfg["client_id"] = cid
    secret_ref = raw.get("client_secret_ref") or raw.get("secret_ref")
    method = str(raw.get("token_auth_method") or "").strip()
    if secret_ref:
        cfg["client_secret"] = _resolve_ref(secret_ref, "client_secret")
        method = method or "client_secret_post"
    else:
        method = method or "none"
    if method not in AUTH_METHODS:
        raise OAuthError("token_auth_method mora biti client_secret_post|client_secret_basic|none")
    if method != "none" and not cfg["client_secret"]:
        raise OAuthError("%s trazi client_secret_ref" % method)
    if method == "none" and cfg["client_secret"]:
        raise OAuthError("client_secret_ref je postavljen ali token_auth_method=none")
    cfg["token_auth_method"] = method
    if raw.get("audience"):
        cfg["audience"] = _sanitize(raw.get("audience"), 256)
    if raw.get("resource"):
        cfg["resource"] = _safe_url(raw.get("resource"), "resource")
    return cfg


def _token_request(cfg, form: dict) -> dict:
    data = {k: str(v) for k, v in form.items() if v is not None}
    headers = {"Accept": "application/json", "User-Agent": "gama-mcp-oauth/%s" % VERSION}
    secret = cfg.get("client_secret")
    method = cfg.get("token_auth_method")
    if secret and method == "client_secret_basic":
        raw = ("%s:%s" % (cfg["client_id"], secret)).encode("utf-8")
        headers["Authorization"] = "Basic " + base64.b64encode(raw).decode("ascii")
    elif secret and method == "client_secret_post":
        data["client_secret"] = secret
    body = urllib.parse.urlencode(data, quote_via=urllib.parse.quote).encode("utf-8")
    headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(cfg["token_url"], data=body, headers=headers, method="POST")
    try:
        with _OPENER.open(req, timeout=TIMEOUT) as resp:
            payload = resp.read(MAX_BODY)
            status = resp.getcode()
    except urllib.error.HTTPError as exc:
        raw = b""
        with contextlib.suppress(Exception):
            raw = exc.read(MAX_BODY)
        detail = ""
        perr = pdesc = puri = None
        with contextlib.suppress(Exception):
            parsed = json.loads(raw.decode("utf-8", "replace"))
            if isinstance(parsed, dict):
                perr = _sanitize(parsed.get("error"), 128) or None
                pdesc = _sanitize(parsed.get("error_description"), 512) or None
                puri = _sanitize(parsed.get("error_uri"), 512) or None
                detail = "%s %s" % (perr or "", pdesc or "")
        raise OAuthError("token endpoint HTTP %s %s" % (exc.code, _sanitize(detail)),
                         error=perr, error_description=pdesc, status=exc.code, error_uri=puri)
    except urllib.error.URLError as exc:
        raise OAuthError("token endpoint nedostupan: %s" % _sanitize(getattr(exc, "reason", exc)))
    except OSError as exc:
        raise OAuthError("token endpoint greska: %s" % _sanitize(exc))
    if status != 200:
        raise OAuthError("token endpoint vratio HTTP %s" % status)
    try:
        doc = json.loads(payload.decode("utf-8", "replace"))
    except ValueError:
        raise OAuthError("token endpoint nije vratio JSON")
    if not isinstance(doc, dict):
        raise OAuthError("token endpoint JSON nije objekat")
    if doc.get("error"):
        raise OAuthError("token endpoint: %s %s" % (_sanitize(doc.get("error")),
                                                     _sanitize(doc.get("error_description"))),
                         error=_sanitize(doc.get("error"), 128) or None,
                         error_description=_sanitize(doc.get("error_description"), 512) or None,
                         status=status, error_uri=_sanitize(doc.get("error_uri"), 512) or None)
    token = doc.get("access_token")
    if not isinstance(token, str) or not token or CTRL_RE.search(token):
        raise OAuthError("token endpoint nije vratio access_token")
    expires_at = None
    if doc.get("expires_in") is not None:
        try:
            expires_at = _now() + max(0, int(doc["expires_in"]))
        except (TypeError, ValueError):
            raise OAuthError("token endpoint expires_in nije broj")
    out = {
        "has_access_token": True,
        "access_token": token,
        "refresh_token": doc.get("refresh_token") if isinstance(doc.get("refresh_token"), str) else None,
        "token_type": _sanitize(doc.get("token_type"), 32) or "Bearer",
        "scope": _sanitize(doc.get("scope"), 1024) or cfg.get("scope") or "",
        "expires_at": expires_at,
        "obtained_at": _now(),
    }
    return out


def _token_request_retry_scope(cfg, form: dict) -> dict:
    """_token_request; na invalid_scope ponovi bez `scope` polja (OpenCode 2.6.7)."""
    try:
        return _token_request(cfg, form)
    except OAuthError as exc:
        if exc.error == "invalid_scope" and "scope" in form:
            retry = {k: v for k, v in form.items() if k != "scope"}
            return _token_request(cfg, retry)
        raise


def _mask(value: str) -> str:
    text = str(value or "")
    if len(text) <= 6:
        return "***"
    return "%s***%s" % (text[:4], text[-2:])


def _public(cfg, tok) -> dict:
    expires_at = (tok or {}).get("expires_at")
    expired = bool(expires_at and _now() >= float(expires_at))
    return {
        "server": cfg["server"] if cfg else None,
        "configured": bool(cfg),
        "has_access_token": bool(tok and tok.get("access_token")),
        "has_refresh_token": bool(tok and tok.get("refresh_token")),
        "token_type": (tok or {}).get("token_type") or None,
        "scope": (tok or {}).get("scope") or (cfg or {}).get("scope") or "",
        "expires_at": _iso(expires_at) if expires_at else None,
        "expires_in": max(0, int(expires_at - _now())) if expires_at else None,
        "expired": expired,
        "client_id": _mask(cfg["client_id"]) if cfg else None,
        "authorization_endpoint": cfg["authorize_url"] if cfg else None,
        "token_endpoint": cfg["token_url"] if cfg else None,
        "redirect_uri": cfg.get("redirect_uri") if cfg else None,
        "token_auth_method": cfg.get("token_auth_method") if cfg else None,
    }


def status(server=None, path=None, store=None) -> dict:
    store_path = store or STORE_PATH
    doc = _load_store(store_path)
    tokens = doc.get("tokens") or {}
    pending = doc.get("pending") or {}
    if server:
        name = _check_name(server)
        cfg = None
        cfg_err = None
        try:
            cfg = _load_config(name, path)
        except OAuthError as exc:
            cfg_err = str(exc)
        out = _public(cfg, tokens.get(name))
        p = pending.get(name)
        out["pending"] = bool(p)
        out["pending_expires_in"] = max(0, int(float(p.get("expires_at") or 0) - _now())) if p else None
        if cfg_err:
            out["config_error"] = cfg_err
        out["ok"] = True
        return out
    modes = {}
    with contextlib.suppress(OSError):
        modes["store_mode"] = oct(stat.S_IMODE(os.stat(store_path).st_mode)) if os.path.exists(store_path) else None
    items = {}
    names = sorted(set(tokens) | set(pending))
    for name in names:
        cfg = None
        cfg_err = None
        try:
            cfg = _load_config(name, path)
        except OAuthError as exc:
            cfg_err = str(exc)
        item = _public(cfg, tokens.get(name))
        item["pending"] = name in pending
        if cfg_err:
            item["config_error"] = cfg_err
        items[name] = item
    return {"ok": True, "servers": items, "count": len(items), **modes}


def start(server, path=None, store=None, redirect_uri=None, extra_params=None) -> dict:
    cfg = _load_config(server, path)
    redirect = _safe_url(redirect_uri, "redirect_uri") if redirect_uri else cfg.get("redirect_uri")
    if not redirect:
        raise OAuthError("oauth.redirect_uri nije postavljen (dodaj ga u config ili --redirect-uri)")
    verifier, challenge = _pkce_pair()
    state = secrets.token_urlsafe(32)
    params = {
        "response_type": "code",
        "client_id": cfg["client_id"],
        "redirect_uri": redirect,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if cfg["scope"]:
        params["scope"] = cfg["scope"]
    if cfg.get("audience"):
        params["audience"] = cfg["audience"]
    if cfg.get("resource"):
        params["resource"] = cfg["resource"]
    if extra_params:
        if not isinstance(extra_params, dict):
            raise OAuthError("extra_params mora biti objekat")
        for k, v in extra_params.items():
            key = str(k)
            if key in params or key in {"client_secret", "code", "code_verifier"}:
                raise OAuthError("extra_params ne smije mijenjati %r" % key)
            params[key] = str(v)
    split = urllib.parse.urlsplit(cfg["authorize_url"])
    query = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    url = urllib.parse.urlunsplit((split.scheme, split.netloc, split.path,
                                   (split.query + "&" + query) if split.query else query, ""))
    store_path = store or STORE_PATH
    with _locked(store_path):
        doc = _load_store(store_path)
        doc["pending"][cfg["server"]] = {
            "state": state,
            "verifier": verifier,
            "challenge": challenge,
            "redirect_uri": redirect,
            "created_at": _iso(),
            "expires_at": _now() + PENDING_TTL,
        }
        _save_store(store_path, doc)
    return {
        "ok": True,
        "server": cfg["server"],
        "url": url,
        "state": state,
        "redirect_uri": redirect,
        "expires_in": PENDING_TTL,
        "scopes": cfg["scopes"],
    }


def complete(server, code, state, path=None, store=None, error=None, error_description=None) -> dict:
    cfg = _load_config(server, path)
    if error:
        err = _sanitize(error, 128)
        desc = _sanitize(error_description, 512) or None
        raise OAuthError("authorization callback error: %s %s" % (err, desc or ""),
                         error=err, error_description=desc)
    code = str(code or "").strip()
    state = str(state or "").strip()
    if not code or len(code) > 8192 or CTRL_RE.search(code):
        raise OAuthError("code je neispravan")
    if not state or len(state) > 256 or CTRL_RE.search(state):
        raise OAuthError("state je neispravan")
    store_path = store or STORE_PATH
    doc = _load_store(store_path)
    pending = (doc.get("pending") or {}).get(cfg["server"])
    if not isinstance(pending, dict):
        raise OAuthError("nema zapocetog OAuth toka za %r (pokreni start)" % cfg["server"])
    if _now() > float(pending.get("expires_at") or 0):
        with _locked(store_path):
            doc = _load_store(store_path)
            doc["pending"].pop(cfg["server"], None)
            _save_store(store_path, doc)
        raise OAuthError("OAuth tok je istekao (pokreni start ponovo)")
    if not hmac.compare_digest(str(pending.get("state") or ""), state):
        raise OAuthError("state se ne poklapa")
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": pending.get("redirect_uri"),
        "client_id": cfg["client_id"],
        "code_verifier": pending.get("verifier"),
    }
    if cfg.get("scope"):
        form["scope"] = cfg["scope"]
    tok = _token_request_retry_scope(cfg, form)
    with _locked(store_path):
        doc = _load_store(store_path)
        current = (doc.get("pending") or {}).get(cfg["server"])
        if not isinstance(current, dict) or not hmac.compare_digest(str(current.get("state") or ""), state):
            raise OAuthError("OAuth tok je u medjuvremenu promijenjen")
        doc["tokens"][cfg["server"]] = tok
        doc["pending"].pop(cfg["server"], None)
        _save_store(store_path, doc)
    return {"ok": True, **_public(cfg, tok)}


def _usable(tok) -> bool:
    if not isinstance(tok, dict) or not tok.get("access_token"):
        return False
    exp = tok.get("expires_at")
    return not (exp and _now() >= float(exp) - REFRESH_SKEW)


def refresh(server, path=None, store=None) -> dict:
    cfg = _load_config(server, path)
    store_path = store or STORE_PATH
    seen = (_load_store(store_path).get("tokens") or {}).get(cfg["server"])
    seen_rt = seen.get("refresh_token") if isinstance(seen, dict) else None
    with _refresh_lock(store_path, cfg["server"]):
        doc = _load_store(store_path)
        tok = (doc.get("tokens") or {}).get(cfg["server"])
        if not isinstance(tok, dict) or not tok.get("refresh_token"):
            raise OAuthError("nema refresh tokena za %r" % cfg["server"])
        if seen_rt and tok.get("refresh_token") != seen_rt and _usable(tok):
            # drugi refresh je u medjuvremenu rotirao token - ne trosi refresh token opet
            return {"ok": True, **_public(cfg, tok)}
        form = {
            "grant_type": "refresh_token",
            "refresh_token": tok["refresh_token"],
            "client_id": cfg["client_id"],
        }
        if cfg.get("scope"):
            form["scope"] = cfg["scope"]
        new = _token_request_retry_scope(cfg, form)
        if not new.get("refresh_token"):
            new["refresh_token"] = tok.get("refresh_token")
        if not new.get("scope"):
            new["scope"] = tok.get("scope") or cfg.get("scope") or ""
        with _locked(store_path):
            doc = _load_store(store_path)
            doc["tokens"][cfg["server"]] = new
            _save_store(store_path, doc)
    return {"ok": True, **_public(cfg, new)}


def access_token(server, path=None, store=None, refresh_token_if_expired=True, force_refresh=False) -> str:
    cfg = _load_config(server, path)
    store_path = store or STORE_PATH
    name = cfg["server"]
    with _refresh_lock(store_path, name):
        tok = (_load_store(store_path).get("tokens") or {}).get(name)
        has_rt = isinstance(tok, dict) and tok.get("refresh_token")
        if force_refresh:
            if not has_rt:
                raise OAuthError("nema refresh tokena za %r" % name)
            refresh(name, path=path, store=store_path)
            return _load_store(store_path)["tokens"][name]["access_token"]
        if not isinstance(tok, dict) or not tok.get("access_token"):
            if refresh_token_if_expired and has_rt:  # npr. nakon invalidate()
                refresh(name, path=path, store=store_path)
                return _load_store(store_path)["tokens"][name]["access_token"]
            raise OAuthError("nema access tokena za %r (pokreni start/complete)" % name)
        expires_at = tok.get("expires_at")
        if expires_at and _now() >= float(expires_at) - REFRESH_SKEW:
            if refresh_token_if_expired and has_rt:
                refresh(name, path=path, store=store_path)
                tok = _load_store(store_path)["tokens"][name]
            elif _now() >= float(expires_at):
                raise OAuthError("access token je istekao i nema refresh tokena")
        return tok["access_token"]


def invalidate(server, path=None, store=None, keep_refresh=True) -> dict:
    """Nakon 401: odbaci access_token/expires_at; zadrzi refresh_token ako keep_refresh."""
    name = _check_name(server)
    store_path = store or STORE_PATH
    with _refresh_lock(store_path, name):
        with _locked(store_path):
            doc = _load_store(store_path)
            tok = (doc.get("tokens") or {}).get(name)
            if not isinstance(tok, dict):
                return {"ok": True, "server": name, "invalidated": False, "has_refresh_token": False}
            tok.pop("access_token", None)
            tok["has_access_token"] = False
            tok["expires_at"] = None
            if not keep_refresh:
                tok.pop("refresh_token", None)
            has_rt = bool(tok.get("refresh_token"))
            if not has_rt:
                doc["tokens"].pop(name, None)
            _save_store(store_path, doc)
    return {"ok": True, "server": name, "invalidated": True, "has_refresh_token": has_rt}


class _MockHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # noqa: A003
        pass

    def _json(self, obj, code=200):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/authorize"):
            self._json({"ok": True})
        else:
            self._json({"error": "not_found"}, 404)

    def do_POST(self):  # noqa: N802
        srv = self.server
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(min(length, MAX_BODY)).decode("utf-8", "replace")
        form = {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}
        srv.requests.append(dict(form))
        if self.path != "/token":
            self._json({"error": "not_found"}, 404)
            return
        secret = srv.client_secret
        if secret:
            auth = self.headers.get("Authorization") or ""
            got = form.get("client_secret")
            if auth.startswith("Basic "):
                with contextlib.suppress(Exception):
                    got = base64.b64decode(auth[6:]).decode("utf-8").split(":", 1)[1]
            if got != secret:
                self._json({"error": "invalid_client"}, 401)
                return
        grant = form.get("grant_type")
        if grant == "authorization_code":
            rec = srv.codes.get(form.get("code"))
            if not rec or rec.get("used"):
                self._json({"error": "invalid_grant", "error_description": "bad code"}, 400)
                return
            if form.get("client_id") != srv.client_id or form.get("redirect_uri") != rec["redirect_uri"]:
                self._json({"error": "invalid_grant", "error_description": "client/redirect"}, 400)
                return
            verifier = form.get("code_verifier") or ""
            zbroj = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
            if zbroj != rec["challenge"]:
                self._json({"error": "invalid_grant", "error_description": "pkce"}, 400)
                return
            rec["used"] = True
            access = "at-" + secrets.token_hex(12)
            refresh_tok = "rt-" + secrets.token_hex(12)
            srv.access.add(access)
            srv.refresh.add(refresh_tok)
            self._json({"access_token": access, "refresh_token": refresh_tok,
                        "token_type": "Bearer", "expires_in": srv.ttl,
                        "scope": rec.get("scope") or ""})
            return
        if grant == "refresh_token":
            rt = form.get("refresh_token")
            if rt not in srv.refresh:
                self._json({"error": "invalid_grant", "error_description": "bad refresh"}, 400)
                return
            srv.refresh.discard(rt)
            access = "at-" + secrets.token_hex(12)
            new_rt = "rt-" + secrets.token_hex(12)
            srv.access.add(access)
            srv.refresh.add(new_rt)
            self._json({"access_token": access, "refresh_token": new_rt,
                        "token_type": "Bearer", "expires_in": srv.ttl})
            return
        self._json({"error": "unsupported_grant_type"}, 400)


class MockOAuthServer:
    def __init__(self, client_id="test-client", client_secret=None, ttl=3600):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
        self.httpd.daemon_threads = True
        self.httpd.codes = {}
        self.httpd.access = set()
        self.httpd.refresh = set()
        self.httpd.requests = []
        self.httpd.client_id = client_id
        self.httpd.client_secret = client_secret
        self.httpd.ttl = ttl
        self.thread = threading.Thread(target=lambda: self.httpd.serve_forever(poll_interval=0.05), daemon=True)

    @property
    def base(self) -> str:
        return "http://127.0.0.1:%d" % self.httpd.server_address[1]

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=3)

    def issue_code(self, challenge, redirect_uri, scope=""):
        code = "code-" + secrets.token_hex(8)
        self.httpd.codes[code] = {"challenge": challenge, "redirect_uri": redirect_uri,
                                  "scope": scope, "used": False}
        return code


def selftest(write_marker=True) -> dict:
    import tempfile
    checks = []

    def ok(name, cond, extra=None):
        checks.append({"check": name, "ok": bool(cond)})
        if not cond:
            raise OAuthError("selftest pao: %s" % name)

    tmp = tempfile.mkdtemp(prefix="gama-oauth-")
    reg = os.path.join(tmp, "servers.json")
    store = os.path.join(tmp, "tokens.json")
    mock = MockOAuthServer().start()
    try:
        redirect = "http://127.0.0.1:9/callback"
        reg_doc = {"version": 1, "servers": {"mock": {"type": "remote", "url": mock.base + "/mcp", "oauth": {
            "authorization_endpoint": mock.base + "/authorize",
            "token_endpoint": mock.base + "/token",
            "client_id": "test-client",
            "scopes": ["read", "write"],
            "redirect_uri": redirect,
        }}}}
        with open(reg, "w", encoding="utf-8") as fh:
            json.dump(reg_doc, fh)
        s = start("mock", path=reg, store=store)
        ok("start vrati URL i state", s.get("url", "").startswith(mock.base + "/authorize?") and s.get("state"))
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(s["url"]).query)
        ok("PKCE S256 challenge", q.get("code_challenge_method") == ["S256"] and q.get("code_challenge"))
        ok("scope u URL", q.get("scope") == ["read write"])
        code = mock.issue_code(q["code_challenge"][0], redirect, "read write")
        st = complete("mock", code, s["state"], path=reg, store=store)
        ok("complete ok", st.get("ok") and st.get("has_access_token"))
        ok("store mode 0600", stat.S_IMODE(os.stat(store).st_mode) == 0o600)
        with open(store, encoding="utf-8") as fh:
            raw_store = fh.read()
        ok("tokens u storeu", "access_token" in raw_store and "refresh_token" in raw_store)
        dumped = json.dumps(status("mock", path=reg, store=store), ensure_ascii=False)
        ok("status ne curi tajne", "at-" not in dumped and "rt-" not in dumped
           and '"access_token":' not in dumped and '"refresh_token":' not in dumped)
        old_access = mock.httpd.access.copy()
        rf = refresh("mock", path=reg, store=store)
        ok("refresh daje novi token", rf.get("ok") and rf.get("has_access_token"))
        ok("refresh rotira token", mock.httpd.access != old_access)
        ok("refresh rotira refresh", len(mock.httpd.refresh) == 1)
        doc = _load_store(store)
        doc["tokens"]["mock"]["expires_at"] = _now() - 5
        _save_store(store, doc)
        ok("expired se vidi u statusu", status("mock", path=reg, store=store).get("expired") is True)
        tok = access_token("mock", path=reg, store=store)
        ok("access_token auto-refresh", isinstance(tok, str) and tok.startswith("at-"))
        s2 = start("mock", path=reg, store=store)
        try:
            complete("mock", "code-x", "wrong-state", path=reg, store=store)
            ok("state mismatch odbijen", False)
        except OAuthError as exc:
            ok("state mismatch odbijen", "state" in str(exc))
        doc = _load_store(store)
        doc["pending"]["mock"]["expires_at"] = _now() - 1
        _save_store(store, doc)
        try:
            complete("mock", "code-x", s2["state"], path=reg, store=store)
            ok("istekao pending odbijen", False)
        except OAuthError as exc:
            ok("istekao pending odbijen", "istekao" in str(exc))
        s3 = start("mock", path=reg, store=store)
        q3 = urllib.parse.parse_qs(urllib.parse.urlsplit(s3["url"]).query)
        code3 = mock.issue_code(q3["code_challenge"][0], redirect)
        doc = _load_store(store)
        doc["pending"]["mock"]["verifier"] = "tampered-verifier"
        _save_store(store, doc)
        try:
            complete("mock", code3, s3["state"], path=reg, store=store)
            ok("pogresan PKCE verifier odbijen", False)
        except OAuthError as exc:
            ok("pogresan PKCE verifier odbijen", "invalid_grant" in str(exc) or "token endpoint" in str(exc))
    finally:
        mock.stop()
    if write_marker:
        with open("/tmp/mcp_oauth_done", "w", encoding="utf-8") as fh:
            fh.write("%s v%s %s\n" % (_iso(), VERSION, len(checks)))
    return {"ok": True, "checks": checks, "passed": len(checks)}


def _cli(argv=None):
    parser = argparse.ArgumentParser(description="GAMA MCP OAuth 2.1 PKCE")
    parser.add_argument("--json", action="store_true", help="JSON izlaz")
    parser.add_argument("--path", help="MCP registar (default %s)" % SERVERS_PATH)
    parser.add_argument("--store", help="token store (default %s)" % STORE_PATH)
    sub = parser.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    common.add_argument("--path", default=argparse.SUPPRESS)
    common.add_argument("--store", default=argparse.SUPPRESS)
    p_status = sub.add_parser("status", parents=[common])
    p_status.add_argument("--server")
    p_start = sub.add_parser("start", parents=[common])
    p_start.add_argument("--server", required=True)
    p_start.add_argument("--redirect-uri")
    p_start.add_argument("--param", action="append", default=[], metavar="K=V")
    p_complete = sub.add_parser("complete", parents=[common])
    p_complete.add_argument("--server", required=True)
    p_complete.add_argument("--code", required=True)
    p_complete.add_argument("--state", required=True)
    p_refresh = sub.add_parser("refresh", parents=[common])
    p_refresh.add_argument("--server", required=True)
    sub.add_parser("selftest", parents=[common])
    args = parser.parse_args(argv)
    try:
        if args.cmd == "status":
            out = status(args.server, path=args.path, store=args.store)
        elif args.cmd == "start":
            extra = {}
            for item in args.param:
                if "=" not in item:
                    raise OAuthError("--param trazi K=V")
                k, v = item.split("=", 1)
                extra[k] = v
            out = start(args.server, path=args.path, store=args.store,
                        redirect_uri=args.redirect_uri, extra_params=extra or None)
        elif args.cmd == "complete":
            out = complete(args.server, args.code, args.state, path=args.path, store=args.store)
        elif args.cmd == "refresh":
            out = refresh(args.server, path=args.path, store=args.store)
        else:
            out = selftest()
    except OAuthError as exc:
        out = {"ok": False, "err": str(exc)}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, sort_keys=True))
    else:
        if not out.get("ok"):
            print("GRESKA: %s" % out.get("err"))
        elif args.cmd == "start":
            print("Otvori URL (istice za %ss):\n%s\nstate: %s" % (out.get("expires_in"), out.get("url"), out.get("state")))
        elif args.cmd == "selftest":
            print("selftest: %d/%d OK" % (out.get("passed"), len(out.get("checks") or [])))
        else:
            for key in ("server", "has_access_token", "has_refresh_token", "expired",
                        "expires_at", "expires_in", "scope", "client_id", "pending", "config_error", "count"):
                if key in out:
                    print("%s: %s" % (key, out.get(key)))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(_cli())
