#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_mcp_native.py - GAMA native MCP add/remove (MCP_NATIVE_V1).

Standalone module (stdlib only) for managing stdio/remote MCP servers.
Default registry: ~/.gamacode/mcp_servers.json
(override: GAMA_MCP_SERVERS_PATH or --path).

Does not touch gama_harness.py or gama_mcp_stdio.py; production MCP servers
(default_servers/_mcp_disabled.json) remain untouched. Every write creates
a backup `<path>.bak_mcp_<YYYYmmdd_HHMMSS>_<pid>` (last 20 are kept).

Security:
  * executable allowlist: npx, python3, node, uvx
    (an absolute path is allowed only if its basename is in the allowlist)
  * forbidden shell operators (; | & $ ` > < and control characters)
  * forbidden code-exec flags (-c/-e/--eval/-p/--print/-r/--require,
    npx -c/--call/--shell)
  * forbidden env keys that hijack the runtime (LD_PRELOAD, PYTHONPATH,
    NODE_OPTIONS, PATH, ...)
  * OAuth is a placeholder: provider/scopes/*_ref/auth_url are allowed;
    secrets (token/secret/password/api_key and secret-like values) are rejected
  * name: ^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$
  * atomic write (tmp + fsync + os.replace), mode 0600, flock
  * list/add/remove NEVER print env values; secrets in the command are masked

Example:
  python3 gama_mcp_native.py list
  python3 gama_mcp_native.py add --name demo --command python3 /tmp/demo_mcp.py --env FOO=bar
  python3 gama_mcp_native.py tools --name demo
  python3 gama_mcp_native.py remove --name demo
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time

try:
    import fcntl
except Exception:
    fcntl = None

VERSION = "1.0"
WORKDIR = os.path.expanduser(os.environ.get("GAMA_HARNESS_WORKDIR") or "~/.gamacode")
_DATA_ROOT = os.path.abspath(os.path.expanduser(os.environ["GAMA_DATA_DIR"])) if os.environ.get("GAMA_DATA_DIR") else WORKDIR
DEFAULT_PATH = os.path.expanduser(os.environ.get("GAMA_MCP_SERVERS_PATH") or os.path.join(_DATA_ROOT, "mcp_servers.json"))

CONTAINERS = ("servers", "mcpServers", "mcp")
ALLOWED_BINS = {"npx", "python3", "node", "uvx"}
MAX_SERVERS = 200
MAX_CMD_TOKENS = 64
MAX_TOKEN_LEN = 4096
MAX_ENV_KEYS = 64
MAX_ENV_VAL = 8192
MAX_LINE = 4 * 1024 * 1024
MAX_TOOLS = 300
KEEP_BACKUPS = 20
DEFAULT_TOOLS_TIMEOUT = 45.0

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
SHELL_META_RE = re.compile(r"[;|&$`><\r\n\x00]")

BLOCKED_ENV = {
    "PATH", "LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT", "LD_DEBUG",
    "DYLD_INSERT_LIBRARIES", "DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH",
    "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONEXECUTABLE",
    "PYTHONNOUSERSITE", "PYTHONUSERBASE",
    "NODE_OPTIONS", "NODE_PATH", "NODE_EXTRA_CA_CERTS",
    "BASH_ENV", "ENV", "SHELLOPTS", "BASHOPTS", "CDPATH", "GLOBIGNORE",
    "GIT_SSH_COMMAND", "GIT_EXTERNAL_DIFF", "GIT_CONFIG_GLOBAL",
    "PERL5LIB", "PERLLIB", "RUBYOPT", "RUBYLIB",
    "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS",
}

_CODE_FLAGS = {
    "python3": (re.compile(r"^-[A-Za-z]*c[A-Za-z]*$"), re.compile(r"^--command$"),
                re.compile(r"^-m$"), re.compile(r"^-X"), re.compile(r"^-$")),
    "node": (
        re.compile(r"^(-e|--eval)"),
        re.compile(r"^(-p|--print)"),
        re.compile(r"^(-r|--require)"),
        re.compile(r"^--(import|loader|experimental-loader)"),
        re.compile(r"^-$"),
    ),
    "npx": (
        re.compile(r"^(-c|--call)"),
        re.compile(r"^--shell"),
        re.compile(r"^--shell-auto-fallback"),
    ),
}
_CODE_FLAGS["python"] = _CODE_FLAGS["python3"]
MCP_SECRETS_DIR = os.path.expanduser(os.environ.get("GAMA_MCP_SECRETS_DIR") or os.path.join(_DATA_ROOT, "secrets"))
MCP_ENV_ALLOW = set(x.strip() for x in str(os.environ.get("GAMA_MCP_ENV_ALLOW", "") or "").split(",") if x.strip())

_SECRET_RES = (
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"eyJ[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{8,}\."),
    re.compile(r"\b[0-9a-fA-F]{40,}\b"),
)
_URL_CRED_RE = re.compile(r"(://[^/\s:@]+:)([^@\s/]+)(@)")

OAUTH_ALLOWED = {
    "provider", "scopes", "auth_url", "authorize_url", "token_url",
    "redirect_uri", "token_ref", "client_id", "client_id_ref",
    "secret_ref", "enabled", "notes",
    "authorization_endpoint", "token_endpoint", "client_secret_ref",
    "token_auth_method", "audience", "resource",
}
HEADER_NAME_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")
OAUTH_FORBIDDEN = {
    "token", "access_token", "refresh_token", "id_token", "secret",
    "client_secret", "password", "api_key", "apikey", "key", "private_key",
    "bearer", "authorization",
}
REF_RE = re.compile(r"^(env:[A-Za-z_][A-Za-z0-9_]*|vault:[A-Za-z0-9_./-]{1,128})$")


def _ref_allowed(text: str) -> bool:
    """REVIEW_REF_ALLOW_V1: env refs restricted to MCP_/GAMA_/allowlist; vault inside secrets dir only."""
    if text.startswith("env:"):
        var = text[4:]
        if var in MCP_ENV_ALLOW or var.startswith(("MCP_", "GAMA_")):
            return True
        return False
    if text.startswith("vault:"):
        rel = text[6:]
        if os.path.isabs(rel) or ".." in re.split(r"[\\/]+", rel):
            return False
        base = os.path.realpath(MCP_SECRETS_DIR)
        cand = os.path.realpath(os.path.join(base, rel))
        return cand == base or cand.startswith(base + os.sep)
    return False


class NativeError(RuntimeError):
    pass


class _Timeout(NativeError):
    pass


class _Dead(NativeError):
    pass


def _ts() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def _iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _mask_text(value: str) -> str:
    out = _URL_CRED_RE.sub(r"\1***\3", str(value))
    for rx in _SECRET_RES:
        out = rx.sub("***", out)
    return out


def _secret_like(value: str) -> bool:
    s = str(value or "")
    return any(rx.search(s) for rx in _SECRET_RES)


def _resolve_path(path=None) -> str:
    return os.path.abspath(os.path.expanduser(path or DEFAULT_PATH))


@contextlib.contextmanager
def _locked(path: str):
    lock_path = path + ".lock"
    try:
        os.makedirs(os.path.dirname(lock_path) or ".", exist_ok=True)
        fh = open(lock_path, "a+", encoding="utf-8")
    except OSError as exc:
        raise NativeError("ne mogu otvoriti lock %s: %s" % (lock_path, exc))
    try:
        try:
            os.chmod(lock_path, 0o600)
        except OSError:
            pass
        if fcntl is not None:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            if fcntl is not None:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        fh.close()


def _read_registry(path: str):
    if not os.path.exists(path):
        doc = {"version": 1, "updated": None, "servers": {}}
        return doc, "servers"
    try:
        with open(path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
    except json.JSONDecodeError as exc:
        raise NativeError(
            "registar nije validan JSON (%s); JSONC/komentari nisu podrzani za upis" % exc
        )
    except OSError as exc:
        raise NativeError("ne mogu citati registar %s: %s" % (path, exc))
    if not isinstance(doc, dict):
        raise NativeError("registar mora biti JSON objekat")
    for key in CONTAINERS:
        if isinstance(doc.get(key), dict):
            return doc, key
    raise NativeError(
        "nepoznat format registra (ocekujem jedan od kljuceva: %s)" % ", ".join(CONTAINERS)
    )


def _entries(doc: dict, key: str) -> dict:
    value = doc.get(key)
    if not isinstance(value, dict):
        value = {}
        doc[key] = value
    return value


def _backup(path: str):
    if not os.path.exists(path):
        return None
    backup = "%s.bak_mcp_%s_%d" % (path, _ts(), os.getpid())
    try:
        shutil.copy2(path, backup)
        os.chmod(backup, 0o600)
    except OSError as exc:
        raise NativeError("backup nije uspio: %s" % exc)
    _prune_backups(path)
    return backup


def _prune_backups(path: str) -> None:
    try:
        folder = os.path.dirname(path) or "."
        prefix = os.path.basename(path) + ".bak_mcp_"
        items = [
            os.path.join(folder, name)
            for name in os.listdir(folder)
            if name.startswith(prefix)
        ]
        items.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        for old in items[KEEP_BACKUPS:]:
            try:
                os.remove(old)
            except OSError:
                pass
    except OSError:
        pass


def _write_registry(path: str, doc: dict, key: str) -> str:
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    backup = _backup(path)
    doc["updated"] = _iso()
    tmp = "%s.tmp.%d" % (path, os.getpid())
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2, ensure_ascii=False, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError as exc:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise NativeError("upis registra nije uspio: %s" % exc)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return backup


def _validate_name(name) -> str:
    text = str(name or "").strip()
    if not NAME_RE.match(text):
        raise NativeError(
            "neispravno ime %r (dozvoljeno: slovo/cifra na pocetku, pa [A-Za-z0-9_.-], max 64)" % name
        )
    return text


def _validate_command(command) -> list:
    if isinstance(command, str):
        try:
            command = shlex.split(command)
        except ValueError as exc:
            raise NativeError("komanda se ne moze parsirati: %s" % exc)
    if not isinstance(command, (list, tuple)):
        raise NativeError("command mora biti lista stringova (ili string)")
    cmd = [str(x) for x in command]
    # `--` is the option separator; in the documented form
    while cmd and cmd[0] == "--":
        cmd.pop(0)
    if not cmd:
        raise NativeError("command je prazan")
    if len(cmd) > MAX_CMD_TOKENS:
        raise NativeError("previse argumenata (max %d)" % MAX_CMD_TOKENS)
    for token in cmd:
        if not token:
            raise NativeError("prazan argument u command")
        if len(token) > MAX_TOKEN_LEN:
            raise NativeError("argument duzi od %d znakova" % MAX_TOKEN_LEN)
        if SHELL_META_RE.search(token):
            raise NativeError("zabranjen shell operator u argumentu: %r" % _mask_text(token)[:120])
    exe = cmd[0]
    base = os.path.basename(exe)
    if base not in ALLOWED_BINS:
        raise NativeError(
            "izvrsni fajl %r nije dozvoljen (allowlist: %s)" % (base, ", ".join(sorted(ALLOWED_BINS)))
        )
    if os.path.sep in exe:
        if not os.path.isabs(exe):
            raise NativeError("relativna putanja do izvrsnog fajla nije dozvoljena")
        if not (os.path.isfile(exe) and os.access(exe, os.X_OK)):
            raise NativeError("izvrsni fajl ne postoji ili nije izvrsan: %s" % exe)
    flags = _CODE_FLAGS.get(base, ())
    for token in cmd[1:]:
        for rx in flags:
            if rx.search(token):
                raise NativeError("zabranjen code-exec flag za %s: %r" % (base, token))
    if base == "npx":
        _allow = set(x.strip() for x in str(os.environ.get("GAMA_MCP_NPX_ALLOW", "") or "").split(",") if x.strip())
        _pins = ("@modelcontextprotocol/", "mcp-server-", "@upstash/", "@playwright/mcp", "chrome-devtools-mcp")
        _pkg = None
        _args = list(cmd[1:])
        _i = 0
        while _i < len(_args):
            _t = str(_args[_i])
            if _t in ("-p", "--package"):
                if _i + 1 < len(_args):
                    _pkg = str(_args[_i + 1]); _i += 2; continue
                raise NativeError("npx %s trazi vrijednost" % _t)
            if _t.startswith("-"):
                _i += 1; continue
            _pkg = _t
            break
        if not _pkg:
            raise NativeError("npx paket nije naveden")
        if _pkg not in _allow and not any(_pkg.startswith(pre) for pre in _pins):
            raise NativeError("npx paket %r nije u allowlisti (GAMA_MCP_NPX_ALLOW)" % _pkg[:80])
    return cmd


def _validate_env(env) -> dict:
    if env is None:
        return {}
    if not isinstance(env, dict):
        raise NativeError("env mora biti objekat kljuc->vrijednost")
    if len(env) > MAX_ENV_KEYS:
        raise NativeError("previse env kljuceva (max %d)" % MAX_ENV_KEYS)
    out = {}
    for key, value in env.items():
        name = str(key)
        if not ENV_KEY_RE.match(name):
            raise NativeError("neispravan env kljuc: %r" % name)
        if name.upper() in BLOCKED_ENV:
            raise NativeError("zabranjen env kljuc (runtime hijack): %s" % name)
        if isinstance(value, bool):
            value = "1" if value else "0"
        elif isinstance(value, (int, float)):
            value = str(value)
        if not isinstance(value, str):
            raise NativeError("env %s mora biti string" % name)
        if len(value) > MAX_ENV_VAL:
            raise NativeError("env %s je duzi od %d" % (name, MAX_ENV_VAL))
        if any(ch in value for ch in ("\x00", "\n", "\r")):
            raise NativeError("env %s sadrzi kontrolne znakove" % name)
        out[name] = value
    return out


def _validate_oauth(oauth) -> dict | None:
    if oauth is None:
        return None
    if not isinstance(oauth, dict):
        raise NativeError("oauth mora biti objekat (placeholder, bez tajni)")
    clean = {}
    for key, value in oauth.items():
        name = str(key)
        lowered = name.lower()
        if lowered in OAUTH_FORBIDDEN:
            raise NativeError(
                "oauth polje %r nije dozvoljeno; koristi referencu (npr. token_ref: env:VAR)" % name
            )
        if name not in OAUTH_ALLOWED:
            raise NativeError(
                "nepoznato oauth polje %r (dozvoljeno: %s)" % (name, ", ".join(sorted(OAUTH_ALLOWED)))
            )
        if name == "scopes":
            if not isinstance(value, (list, tuple)) or len(value) > 32:
                raise NativeError("oauth.scopes mora biti lista (max 32)")
            scopes = []
            for item in value:
                text = str(item)
                if len(text) > 128 or SHELL_META_RE.search(text):
                    raise NativeError("neispravan oauth scope: %r" % text[:80])
                scopes.append(text)
            clean[name] = scopes
            continue
        if name in ("enabled",):
            clean[name] = bool(value)
            continue
        text = str(value)
        if _secret_like(text):
            raise NativeError("oauth.%s izgleda kao tajna; koristi *_ref (env:/vault:)" % name)
        if name in ("token_ref", "client_id_ref", "secret_ref", "client_secret_ref"):
            if not REF_RE.match(text) or not _ref_allowed(text):
                raise NativeError("oauth.%s ref nije dozvoljen (env:MCP_*/GAMA_* ili vault:<secrets_dir>/<fajl>)" % name)
        elif name in ("auth_url", "authorize_url", "token_url", "authorization_endpoint",
                      "token_endpoint", "resource"):
            if not _safe_url(text, allow_loopback_http=True, resolve_dns=False):
                raise NativeError("oauth.%s mora biti https URL (ili http localhost)" % name)
        elif name == "redirect_uri":
            if not _safe_url(text, allow_loopback_http=True, resolve_dns=False):
                raise NativeError("oauth.redirect_uri mora biti https URL (ili http localhost)" % name)
        elif name == "token_auth_method":
            if text not in ("client_secret_post", "client_secret_basic", "none"):
                raise NativeError("oauth.token_auth_method mora biti client_secret_post|client_secret_basic|none")
        elif len(text) > 500:
            raise NativeError("oauth.%s je predug" % name)
        clean[name] = text
    return clean or None


def _hostname(split) -> str:
    return (split.hostname or "").lower()


def _safe_url(url: str, allow_loopback_http: bool = False, resolve_dns: bool = True) -> bool:
    try:
        from urllib.parse import urlsplit
        split = urlsplit(str(url))
    except Exception:
        return False
    if split.username or split.password:
        return False
    try:
        _ = split.port
    except Exception:
        return False
    scheme = (split.scheme or "").lower()
    host = _hostname(split)
    if not host:
        return False
    if scheme == "http" and allow_loopback_http and host in {"127.0.0.1", "localhost", "::1"}:
        return True
    if scheme != "https":
        return False
    try:
        import ipaddress
        from gama_ssrf import _ssrf_host_allowed, _ssrf_bad_name, _ip_internal, _ssrf_resolve
    except Exception:
        return True
    if _ssrf_host_allowed(host):
        return True
    if _ssrf_bad_name(host):
        return False
    try:
        _ip = ipaddress.ip_address(host.strip("[]"))
        return not _ip_internal(_ip)
    except Exception:
        pass
    if resolve_dns:
        _ips = _ssrf_resolve(host, split.port)
        if not _ips or any(_ip_internal(x) for x in _ips):
            return False
    return True


def _normalize_transport(value) -> str:
    text = str(value or "").strip().lower()
    if text in ("", "streamable-http", "streamable_http", "http", "https", "remote"):
        return "streamable-http"
    if text == "sse":
        return "sse"
    raise NativeError("transport mora biti streamable-http ili sse (dobijeno %r)" % value)


def _validate_headers(headers) -> dict:
    if headers is None:
        return {}
    if not isinstance(headers, dict):
        raise NativeError("headers mora biti objekat ime->ref")
    if len(headers) > 32:
        raise NativeError("previse header polja (max 32)")
    out = {}
    for key, value in headers.items():
        name = str(key)
        if not HEADER_NAME_RE.match(name):
            raise NativeError("neispravan header: %r" % name[:80])
        if name.lower() in ("host", "content-length", "transfer-encoding", "connection"):
            raise NativeError("header %r nije dozvoljen" % name)
        text = str(value)
        if _secret_like(text) or not REF_RE.match(text) or not _ref_allowed(text):
            raise NativeError("header %s mora biti ref (env:MCP_*/GAMA_* ili vault:<secrets_dir>/<fajl>)" % name)
        out[name] = text
    return out


def _normalize_type(value) -> str:
    text = str(value or "").strip().lower()
    if text in ("", "local", "stdio"):
        return "local"
    if text in ("remote", "http", "https", "sse", "streamable-http", "streamable_http"):
        return "remote"
    raise NativeError("type mora biti local|stdio ili remote (dobijeno %r)" % value)


def _norm_entry(raw: dict) -> dict:
    typ = _normalize_type(raw.get("type"))
    _traw = str(raw.get("type") or "").strip().lower()
    _tr_raw = raw.get("transport")
    if typ == "remote":
        transport = _normalize_transport(_tr_raw if _tr_raw is not None else (_traw if _traw in ("sse", "streamable-http", "streamable_http") else None))
    else:
        transport = None
    command = raw.get("command")
    if isinstance(command, str):
        try:
            command = shlex.split(command)
        except ValueError:
            command = [command]
    elif isinstance(command, (list, tuple)):
        command = [str(x) for x in command]
    else:
        command = []
    env = raw.get("environment")
    if env is None:
        env = raw.get("env") or {}
    if not isinstance(env, dict):
        env = {}
    return {
        "type": typ,
        "transport": transport,
        "headers": raw.get("headers") if isinstance(raw.get("headers"), dict) else {},
        "command": command,
        "url": raw.get("url"),
        "environment": {str(k): str(v) for k, v in env.items()},
        "enabled": bool(raw.get("enabled", True)),
        "oauth": raw.get("oauth"),
        "added_at": raw.get("added_at"),
        "added_by": raw.get("added_by"),
    }


def _validate_entry(name: str, raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise NativeError("zapis servera %s nije objekat" % name)
    entry = _norm_entry(raw)
    typ = entry["type"]
    if typ == "local":
        entry["command"] = _validate_command(entry["command"])
        if entry.get("url"):
            raise NativeError("local server ne smije imati url")
        entry["transport"] = None
        entry["headers"] = {}
    else:
        if entry["command"]:
            raise NativeError("remote server ne smije imati command")
        _allow_lo = str(os.environ.get("GAMA_MCP_ALLOW_LOOPBACK", "0")).strip().lower() in ("1", "true", "on", "yes")
        if not _safe_url(entry.get("url") or "", allow_loopback_http=_allow_lo, resolve_dns=True):
            raise NativeError("remote server trazi javni https url (ili http localhost uz GAMA_MCP_ALLOW_LOOPBACK=1)")
        entry["transport"] = _normalize_transport(entry.get("transport"))
        entry["headers"] = _validate_headers(entry.get("headers"))
    entry["environment"] = _validate_env(entry["environment"])
    entry["oauth"] = _validate_oauth(entry.get("oauth"))
    return entry


def _mask_entry(name: str, raw: dict) -> dict:
    try:
        entry = _norm_entry(raw)
    except Exception:
        return {"name": name, "valid": False, "error": "neispravan zapis"}
    out = {
        "name": name,
        "type": entry["type"],
        "transport": entry.get("transport"),
        "header_keys": sorted((entry.get("headers") or {}).keys()),
        "enabled": bool(entry["enabled"]),
        "command": [_mask_text(tok) for tok in entry["command"]] if entry["command"] else None,
        "url": _mask_text(entry["url"]) if entry.get("url") else None,
        "env_keys": sorted(entry["environment"].keys()),
        "oauth": None,
        "added_at": entry.get("added_at"),
        "valid": True,
    }
    oauth = entry.get("oauth")
    if isinstance(oauth, dict):
        out["oauth"] = {
            "provider": oauth.get("provider"),
            "scopes": oauth.get("scopes") or [],
            "has_refs": any(k in oauth for k in ("token_ref", "client_id_ref", "secret_ref", "client_secret_ref")),
        }
    warnings = []
    if any(_secret_like(tok) for tok in entry["command"]):
        warnings.append("secret_in_command")
    if any(_secret_like(v) for v in entry["environment"].values()):
        warnings.append("secret_in_env")
    if warnings:
        out["warnings"] = warnings
    return out


def _prod_names() -> set:
    path = os.path.join(WORKDIR, "gama_mcp_stdio.py")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            src = fh.read()
    except OSError:
        return set()
    return set(re.findall(r'^\s{8}"([A-Za-z0-9_.-]+)":\s*\(', src, re.M))


def list_servers(path=None) -> dict:
    target = _resolve_path(path)
    with _locked(target):
        doc, key = _read_registry(target)
        entries = _entries(doc, key)
        prod = _prod_names()
        rows = []
        for name in sorted(entries):
            row = _mask_entry(name, entries[name])
            try:
                _validate_entry(name, entries[name])
            except NativeError as exc:
                row["valid"] = False
                row["error"] = str(exc)
            row["prod_conflict"] = name in prod
            rows.append(row)
    return {
        "ok": True,
        "version": VERSION,
        "path": target,
        "container": key,
        "count": len(rows),
        "servers": rows,
        "backup_prefix": os.path.basename(target) + ".bak_mcp_",
    }


def add(name, command=None, env=None, type=None, oauth=None, url=None,
        replace=False, path=None, transport=None, headers=None) -> dict:
    target = _resolve_path(path)
    clean_name = _validate_name(name)
    if type is None:
        type = "remote" if (url and not command) else "local"
    typ = _normalize_type(type)
    if typ == "local":
        if not command:
            raise NativeError("local server trazi command")
        cmd = _validate_command(command)
        remote_url = None
    else:
        if command:
            raise NativeError("remote server ne smije imati command")
        _allow_lo = str(os.environ.get("GAMA_MCP_ALLOW_LOOPBACK", "0")).strip().lower() in ("1", "true", "on", "yes")
        if not _safe_url(url or "", allow_loopback_http=_allow_lo, resolve_dns=True):
            raise NativeError("remote server trazi javni https url (ili http localhost uz GAMA_MCP_ALLOW_LOOPBACK=1)")
        cmd = []
        remote_url = str(url)
    clean_transport = _normalize_transport(transport if transport is not None else (type if typ == "remote" else None)) if typ == "remote" else None
    clean_headers = _validate_headers(headers) if typ == "remote" else {}
    clean_env = _validate_env(env)
    clean_oauth = _validate_oauth(oauth)
    entry = {
        "type": typ,
        "transport": clean_transport,
        "headers": clean_headers,
        "command": cmd,
        "url": remote_url,
        "environment": clean_env,
        "enabled": True,
        "oauth": clean_oauth,
        "added_at": _iso(),
        "added_by": "gama_mcp_native/%s" % VERSION,
    }
    with _locked(target):
        doc, key = _read_registry(target)
        entries = _entries(doc, key)
        if clean_name in entries and not replace:
            raise NativeError(
                "server %r vec postoji (koristi replace=True/--replace za zamjenu)" % clean_name
            )
        if clean_name not in entries and len(entries) >= MAX_SERVERS:
            raise NativeError("registar je pun (max %d servera)" % MAX_SERVERS)
        entries[clean_name] = entry
        backup = _write_registry(target, doc, key)
    warnings = []
    if any(_secret_like(tok) for tok in cmd):
        warnings.append("secret_in_command")
    if any(_secret_like(v) for v in clean_env.values()):
        warnings.append("secret_in_env")
    bin_present = None
    missing_scripts = []
    if typ == "local":
        exe = cmd[0]
        bin_present = bool(os.path.isfile(exe)) if os.path.isabs(exe) else shutil.which(exe) is not None
        for tok in cmd[1:]:
            if tok.startswith("-"):
                continue
            if os.path.isabs(tok) and re.search(r"\.(py|js|mjs|cjs|ts)$", tok) and not os.path.isfile(tok):
                missing_scripts.append(tok)
    return {
        "ok": True,
        "version": VERSION,
        "path": target,
        "server": _mask_entry(clean_name, entry),
        "backup": backup,
        "warnings": warnings,
        "bin_present": bin_present,
        "missing_scripts": missing_scripts,
        "prod_conflict": clean_name in _prod_names(),
    }


def remove(name, path=None) -> dict:
    target = _resolve_path(path)
    clean_name = _validate_name(name)
    with _locked(target):
        doc, key = _read_registry(target)
        entries = _entries(doc, key)
        if clean_name not in entries:
            raise NativeError("nepoznat server: %s" % clean_name)
        removed = _mask_entry(clean_name, entries.pop(clean_name))
        backup = _write_registry(target, doc, key)
    return {
        "ok": True,
        "version": VERSION,
        "path": target,
        "removed": removed,
        "remaining": len(entries),
        "backup": backup,
    }


def _reader(stream, out_queue):
    try:
        while True:
            line = stream.readline(MAX_LINE)
            if not line:
                break
            out_queue.put(line)
    except Exception:
        pass
    finally:
        try:
            out_queue.put(None)
        except Exception:
            pass


def _stderr_reader(stream, sink):
    try:
        while True:
            line = stream.readline(4096)
            if not line:
                break
            sink.append(line.rstrip()[:300])
            if len(sink) > 20:
                del sink[0]
    except Exception:
        pass


def _kill(proc) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is None:
            if os.name == "posix":
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except Exception:
                    proc.kill()
            else:
                proc.kill()
    except Exception:
        pass
    try:
        proc.wait(timeout=3)
    except Exception:
        pass
    for handle in (proc.stdin, proc.stdout, proc.stderr):
        try:
            if handle:
                handle.close()
        except Exception:
            pass


def _rpc_tools(cmd, env_extra, timeout) -> dict:
    started = time.time()
    deadline = started + max(1.0, float(timeout))
    _safe_env = {
        "PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TMP", "TEMP",
        "PYTHONIOENCODING", "SYSTEMROOT", "COMSPEC", "PATHEXT", "WINDIR", "APPDATA", "LOCALAPPDATA",
    }
    env = {k: v for k, v in os.environ.items()
           if (k in _safe_env or k.startswith(("npm_config_", "XDG_", "NPM_CONFIG_"))
               or k.endswith(("_PROXY", "_proxy"))
               or k in ("SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE",
                        "NODE_EXTRA_CA_CERTS", "UV_CACHE_DIR", "UV_OFFLINE"))}
    env.update({str(k): str(v) for k, v in (env_extra or {}).items()})
    cwd = WORKDIR if os.path.isdir(WORKDIR) else None
    proc = None
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
            cwd=cwd,
            start_new_session=True,
        )
    except FileNotFoundError:
        return {"ok": False, "err": "izvrsni fajl nije nadjen: %s" % cmd[0],
                "ms": int((time.time() - started) * 1000)}
    except OSError as exc:
        return {"ok": False, "err": "spawn greska: %s" % exc,
                "ms": int((time.time() - started) * 1000)}

    lines = queue.Queue()
    err_lines = []
    threading.Thread(target=_reader, args=(proc.stdout, lines), daemon=True).start()
    threading.Thread(target=_stderr_reader, args=(proc.stderr, err_lines), daemon=True).start()

    def send(obj) -> None:
        try:
            proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
            proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise _Dead("server je zatvorio stdin: %s" % exc)

    def read_until(msg_id) -> dict:
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise _Timeout("timeout %.1fs" % float(timeout))
            try:
                line = lines.get(timeout=remaining)
            except queue.Empty:
                raise _Timeout("timeout %.1fs" % float(timeout))
            if line is None:
                raise _Dead("server je zavrsio prije odgovora")
            text = line.strip()
            if not text:
                continue
            try:
                msg = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(msg, dict) and msg.get("id") == msg_id:
                return msg

    try:
        send({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "gama-mcp-native", "version": VERSION},
            },
        })
        init = read_until(1)
        if init.get("error"):
            raise NativeError("initialize: %s" % json.dumps(init["error"])[:300])
        send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        reply = read_until(2)
        if reply.get("error"):
            raise NativeError("tools/list: %s" % json.dumps(reply["error"])[:300])
        raw_tools = ((reply.get("result") or {}).get("tools") or [])
        tools = []
        for item in raw_tools[:MAX_TOOLS]:
            if not isinstance(item, dict):
                continue
            schema = item.get("inputSchema") or item.get("input_schema") or {}
            props = schema.get("properties") if isinstance(schema, dict) else {}
            tools.append({
                "name": item.get("name"),
                "description": str(item.get("description") or "")[:300],
                "args": sorted(props.keys()) if isinstance(props, dict) else [],
            })
        return {
            "ok": True,
            "tools": tools,
            "count": len(tools),
            "truncated": len(raw_tools) > len(tools),
            "ms": int((time.time() - started) * 1000),
        }
    except (_Timeout, _Dead) as exc:
        return {"ok": False, "err": str(exc), "stderr": err_lines[-5:],
                "ms": int((time.time() - started) * 1000)}
    except NativeError as exc:
        return {"ok": False, "err": str(exc), "stderr": err_lines[-5:],
                "ms": int((time.time() - started) * 1000)}
    finally:
        _kill(proc)


def tools(name, timeout=DEFAULT_TOOLS_TIMEOUT, path=None) -> dict:
    target = _resolve_path(path)
    clean_name = _validate_name(name)
    with _locked(target):
        doc, key = _read_registry(target)
        entries = _entries(doc, key)
        if clean_name not in entries:
            return {"ok": False, "err": "nepoznat server: %s" % clean_name,
                    "servers": sorted(entries)}
        try:
            entry = _validate_entry(clean_name, entries[clean_name])
        except NativeError as exc:
            return {"ok": False, "err": "zapis nije validan: %s" % exc}
        typ = entry["type"]
        cmd = list(entry["command"])
        env_extra = dict(entry["environment"])
    if typ != "local":
        return {"ok": False, "err": "tools() podrzava samo local (stdio) servere", "type": typ}
    result = _rpc_tools(cmd, env_extra, timeout)
    result["server"] = clean_name
    return result


def init_registry(path=None, replace=False) -> dict:
    target = _resolve_path(path)
    with _locked(target):
        if os.path.exists(target) and not replace:
            doc, key = _read_registry(target)
            return {"ok": True, "path": target, "created": False,
                    "container": key, "count": len(_entries(doc, key))}
        doc = {"version": 1, "updated": None, "servers": {}}
        backup = _write_registry(target, doc, "servers")
    return {"ok": True, "path": target, "created": True, "container": "servers",
            "count": 0, "backup": backup}


def _mask_env(env: dict, reveal: bool) -> dict:
    if reveal:
        return dict(env)
    out = {}
    for k, v in env.items():
        if re.search(r"(?i)(KEY|TOKEN|SECRET|PASS|PWD|CREDENTIAL|AUTH)", str(k)) or _secret_like(str(v)):
            out[k] = "***REDACTED***"
        else:
            out[k] = v
    return out


def export(path=None, reveal: bool = False) -> dict:
    target = _resolve_path(path)
    with _locked(target):
        doc, key = _read_registry(target)
        entries = _entries(doc, key)
        extra = []
        opencode = {}
        for name in sorted(entries):
            try:
                entry = _validate_entry(name, entries[name])
            except NativeError:
                continue
            if not entry["enabled"] or entry["type"] != "local":
                continue
            env_out = _mask_env(entry["environment"], reveal)
            extra.append({
                "name": name,
                "command": entry["command"],
                "environment": env_out,
            })
            opencode[name] = {
                "type": "local",
                "command": entry["command"],
                "environment": env_out,
                "enabled": True,
            }
    return {
        "ok": True,
        "path": target,
        "redacted": not reveal,
        "gama_extra_mcp": extra,
        "opencode_mcp": opencode,
        "note": "GAMA_EXTRA_MCP istovremeno ukljucuje eksterne MCP seme (EXT_MCP_OFF_V1); "
                "koristi svjesno.",
    }


def _emit(obj) -> None:
    json.dump(obj, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")


def _parse_env(items) -> dict:
    env = {}
    for item in items or []:
        if "=" not in item:
            raise NativeError("--env mora biti K=V (dobijeno %r)" % item)
        key, value = item.split("=", 1)
        env[key] = value
    return env


def _parse_add(argv) -> dict:
    opts = {"env": [], "type": None, "oauth": None, "oauth_file": None,
            "replace": False, "path": None, "url": None, "name": None, "command": None}
    stop = {"--name", "--command", "--env", "--type", "--oauth", "--oauth-file",
            "--replace", "--path", "--url"}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--name", "--type", "--oauth", "--oauth-file", "--path", "--url"):
            if i + 1 >= len(argv):
                raise NativeError("%s trazi vrijednost" % arg)
            opts[arg.lstrip("-").replace("-", "_")] = argv[i + 1]
            i += 2
        elif arg == "--env":
            if i + 1 >= len(argv):
                raise NativeError("--env trazi K=V")
            opts["env"].append(argv[i + 1])
            i += 2
        elif arg == "--replace":
            opts["replace"] = True
            i += 1
        elif arg == "--command":
            i += 1
            command = []
            while i < len(argv) and argv[i] not in stop:
                command.append(argv[i])
                i += 1
            opts["command"] = command
        elif arg in ("--help", "-h"):
            raise SystemExit(_usage())
        else:
            raise NativeError("nepoznat argument: %s" % arg)
    return opts


def _usage() -> str:
    return (
        "gama_mcp_native.py %s\n"
        "  list [--path P]\n"
        "  add --name N --command -- <exe> [args...] [--env K=V]... [--type local|remote]\n"
        "      [--url https://...] [--oauth JSON] [--oauth-file F] [--replace] [--path P]\n"
        "  remove --name N [--path P]\n"
        "  tools --name N [--timeout S] [--path P]\n"
        "  export [--path P]\n"
        "  init [--path P] [--replace]\n"
        "Napomena: 'add --command' guta sve do sljedeceg --opcije, pa '-' flagovi rade.\n"
        % VERSION
    )


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        sys.stdout.write(_usage())
        return 0
    if argv[0] in ("-v", "--version", "version"):
        _emit({"ok": True, "version": VERSION})
        return 0
    action = argv[0]
    rest = argv[1:]
    try:
        if action == "list":
            parser = argparse.ArgumentParser(prog="gama_mcp_native.py list")
            parser.add_argument("--path")
            args = parser.parse_args(rest)
            _emit(list_servers(args.path))
            return 0
        if action == "add":
            opts = _parse_add(rest)
            oauth = None
            if opts["oauth_file"]:
                with open(opts["oauth_file"], "r", encoding="utf-8") as fh:
                    oauth = json.load(fh)
            elif opts["oauth"]:
                oauth = json.loads(opts["oauth"])
            result = add(
                name=opts["name"],
                command=opts["command"],
                env=_parse_env(opts["env"]),
                type=opts["type"],
                oauth=oauth,
                url=opts["url"],
                replace=opts["replace"],
                path=opts["path"],
            )
            _emit(result)
            return 0
        if action == "remove":
            parser = argparse.ArgumentParser(prog="gama_mcp_native.py remove")
            parser.add_argument("--name", required=True)
            parser.add_argument("--path")
            args = parser.parse_args(rest)
            _emit(remove(args.name, args.path))
            return 0
        if action == "tools":
            parser = argparse.ArgumentParser(prog="gama_mcp_native.py tools")
            parser.add_argument("--name", required=True)
            parser.add_argument("--timeout", type=float, default=DEFAULT_TOOLS_TIMEOUT)
            parser.add_argument("--path")
            args = parser.parse_args(rest)
            result = tools(args.name, args.timeout, args.path)
            _emit(result)
            return 0 if result.get("ok") else 2
        if action == "export":
            parser = argparse.ArgumentParser(prog="gama_mcp_native.py export")
            parser.add_argument("--path")
            parser.add_argument("--reveal", action="store_true",
                                help="prikazi tajne u env (default: maskirano)")
            args = parser.parse_args(rest)
            _emit(export(args.path, reveal=args.reveal))
            return 0
        if action == "init":
            parser = argparse.ArgumentParser(prog="gama_mcp_native.py init")
            parser.add_argument("--path")
            parser.add_argument("--replace", action="store_true")
            args = parser.parse_args(rest)
            _emit(init_registry(args.path, args.replace))
            return 0
        raise NativeError("nepoznata akcija: %s" % action)
    except NativeError as exc:
        _emit({"ok": False, "err": str(exc)})
        return 2
    except json.JSONDecodeError as exc:
        _emit({"ok": False, "err": "neispravan JSON: %s" % exc})
        return 2
    except SystemExit:
        raise
    except Exception as exc:
        _emit({"ok": False, "err": "interna greska: %s" % exc})
        return 3


if __name__ == "__main__":
    sys.exit(main())
