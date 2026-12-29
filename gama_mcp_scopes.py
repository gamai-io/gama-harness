#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_mcp_scopes.py - MCP scope/approval layer (MCP_SCOPES_V1).

Standalone module (stdlib only), Claude Code style scopes:

  * project  <root>/.mcp.json                       (not approved until approved)
  * user     ~/.config/gama/mcp.user.json           (override: GAMA_MCP_USER_PATH)
  * local    ~/.config/gama/mcp.local.json          (override: GAMA_MCP_LOCAL_PATH, mode 0600)

Precedence: local > user > project. Project servers are NOT activated automatically:
they go into `pending` until approved. Approval is remembered as a sha256 hash
of the normalized entry in the approval ledger (`gamaApprovals` in the local file);
if the project entry changes, the server returns to `pending` (reason=changed).

Security:
  * NEVER prints env values (keys only) or secrets from command/url
  * blocks NUL/control characters and shell operators in the executable file
  * warns (does not block) on absolute and `..` paths in arguments
  * atomic write (tmp + fsync + os.replace), mode 0600, flock, backup .bak_scopes_*

Does not touch gama_harness.py or mcp_servers.json.

Examples:
  python3 gama_mcp_scopes.py list /path/to/project --json
  python3 gama_mcp_scopes.py pending . --json
  python3 gama_mcp_scopes.py approve . moj-server --json
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import os
import re
import shlex
import shutil
import sys
import time

try:
    import fcntl
except Exception:
    fcntl = None

VERSION = "1.0"
APPROVAL_KEY = "gamaApprovals"
CONTAINERS = ("mcpServers", "servers", "mcp")
SCOPES = ("local", "user")
KEEP_BACKUPS = 20
MAX_TOKENS = 64
MAX_TOKEN_LEN = 4096

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
SHELL_META_RE = re.compile(r"[;|&$`><\r\n\x00]")
ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,127}$")
PARENT_RE = re.compile(r"(^|[/\\])\.\.([/\\]|$)")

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
_KV_SECRET_RE = re.compile(
    r"(?i)\b([A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|PRIVATE_?KEY)[A-Z0-9_]*)=([^\s\"']+)"
)


class ScopesError(RuntimeError):
    pass


# ---------------------------------------------------------------- helpers ---

def _ts() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def _iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _user_path() -> str:
    return os.path.abspath(os.path.expanduser(
        os.environ.get("GAMA_MCP_USER_PATH")
        or os.path.join(os.path.expanduser("~"), ".config", "gama", "mcp.user.json")
    ))


def _local_path() -> str:
    return os.path.abspath(os.path.expanduser(
        os.environ.get("GAMA_MCP_LOCAL_PATH")
        or os.path.join(os.path.expanduser("~"), ".config", "gama", "mcp.local.json")
    ))


def _mask_text(value) -> str:
    out = _URL_CRED_RE.sub(r"\1***\3", str(value))
    out = _KV_SECRET_RE.sub(r"\1=***", out)
    for rx in _SECRET_RES:
        out = rx.sub("***", out)
    return out


def _secret_like(value) -> bool:
    s = str(value or "")
    return bool(_KV_SECRET_RE.search(s)) or any(rx.search(s) for rx in _SECRET_RES)


@contextlib.contextmanager
def _locked(path: str):
    lock_path = path + ".lock"
    try:
        os.makedirs(os.path.dirname(lock_path) or ".", exist_ok=True)
        fh = open(lock_path, "a+", encoding="utf-8")
    except OSError as exc:
        raise ScopesError("ne mogu otvoriti lock %s: %s" % (lock_path, exc))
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


def _read_doc(path: str, required: bool = False) -> dict:
    if not os.path.exists(path):
        if required:
            raise ScopesError("fajl ne postoji: %s" % path)
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ScopesError("%s nije validan JSON: %s" % (path, exc))
    except OSError as exc:
        raise ScopesError("ne mogu citati %s: %s" % (path, exc))
    if not isinstance(doc, dict):
        raise ScopesError("%s mora biti JSON objekat" % path)
    return doc


def _container(doc: dict, path: str = "") -> str:
    for key in CONTAINERS:
        if isinstance(doc.get(key), dict):
            return key
    if set(doc) <= {APPROVAL_KEY, "version", "updated"}:
        return "mcpServers"
    if doc:
        raise ScopesError(
            "nepoznat format %s (ocekujem kljuc: %s)" % (path or "dokumenta", ", ".join(CONTAINERS))
        )
    return "mcpServers"


def _entries(doc: dict, path: str = "") -> dict:
    return doc.get(_container(doc, path), {})


def _backup(path: str):
    if not os.path.exists(path):
        return None
    backup = "%s.bak_scopes_%s_%d" % (path, _ts(), os.getpid())
    try:
        shutil.copy2(path, backup)
        os.chmod(backup, 0o600)
    except OSError as exc:
        raise ScopesError("backup nije uspio: %s" % exc)
    folder = os.path.dirname(path) or "."
    prefix = os.path.basename(path) + ".bak_scopes_"
    try:
        items = sorted(
            (os.path.join(folder, n) for n in os.listdir(folder) if n.startswith(prefix)),
            key=os.path.getmtime, reverse=True,
        )
        for old in items[KEEP_BACKUPS:]:
            try:
                os.remove(old)
            except OSError:
                pass
    except OSError:
        pass
    return backup


def _write_doc(path: str, doc: dict) -> str:
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    backup = _backup(path)
    key = _container(doc, path)
    doc = copy.deepcopy(doc)
    doc[key] = doc.get(key) or {}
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
        raise ScopesError("upis nije uspio (%s): %s" % (path, exc))
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return backup


# ------------------------------------------------------------- validation ---

def _validate_name(name) -> str:
    text = str(name or "").strip()
    if not NAME_RE.match(text):
        raise ScopesError(
            "neispravno ime %r (slovo/cifra na pocetku pa [A-Za-z0-9_.-], max 64)" % name
        )
    return text


def _normalize_type(value) -> str:
    text = str(value or "").strip().lower()
    if text in ("", "local", "stdio"):
        return "local"
    if text in ("remote", "http", "https", "sse", "streamable-http", "streamable_http"):
        return "remote"
    raise ScopesError("type mora biti local|stdio ili remote (dobijeno %r)" % value)


def _tokens(value, label: str) -> list:
    if value is None:
        return []
    if isinstance(value, str):
        try:
            value = shlex.split(value)
        except ValueError as exc:
            raise ScopesError("%s se ne moze parsirati: %s" % (label, exc))
    if not isinstance(value, (list, tuple)):
        raise ScopesError("%s mora biti string ili lista stringova" % label)
    if len(value) > MAX_TOKENS:
        raise ScopesError("previse argumenata u %s (max %d)" % (label, MAX_TOKENS))
    out = []
    for token in value:
        text = str(token)
        if not text:
            raise ScopesError("prazan argument u %s" % label)
        if len(text) > MAX_TOKEN_LEN:
            raise ScopesError("argument duzi od %d znakova u %s" % (MAX_TOKEN_LEN, label))
        if CTRL_RE.search(text):
            raise ScopesError("kontrolni znak u %s: %r" % (label, _mask_text(text)[:80]))
        out.append(text)
    return out


def _safe_url(url: str) -> bool:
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
    host = (split.hostname or "").lower()
    if not host:
        return False
    if scheme == "http" and host in {"127.0.0.1", "localhost", "::1"}:
        return True
    if scheme != "https":
        return False
    try:
        import ipaddress
        from gama_ssrf import _ssrf_host_allowed, _ssrf_bad_name, _ip_internal
        if _ssrf_host_allowed(host):
            return True
        if _ssrf_bad_name(host):
            return False
        try:
            return not _ip_internal(ipaddress.ip_address(host.strip("[]")))
        except Exception:
            return True
    except Exception:
        return True


def _normalize_transport(value) -> str:
    text = str(value or "").strip().lower()
    if text in ("", "streamable-http", "streamable_http", "http", "https", "remote"):
        return "streamable-http"
    if text == "sse":
        return "sse"
    raise ScopesError("transport mora biti streamable-http ili sse (dobijeno %r)" % value)


def _validate_headers(headers) -> dict:
    if headers is None:
        return {}
    if not isinstance(headers, dict) or len(headers) > 32:
        raise ScopesError("headers mora biti objekat (max 32)")
    out = {}
    for key, value in headers.items():
        name = str(key)
        if not re.match(r"^[A-Za-z0-9-]{1,64}$", name):
            raise ScopesError("neispravan header: %r" % name[:80])
        if name.lower() in ("host", "content-length", "transfer-encoding", "connection"):
            raise ScopesError("header %r nije dozvoljen" % name)
        text = str(value)
        if not (text.startswith("env:") or text.startswith("vault:")) or ".." in text.split(":", 1)[1].split("/"):
            raise ScopesError("header %s mora biti env:/vault: ref" % name)
        out[name] = text
    return out


def _path_warning(token: str):
    if os.path.isabs(token):
        return "absolute_path_arg"
    if PARENT_RE.search(token):
        return "parent_path_arg"
    return None


def _validate_entry(name: str, raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ScopesError("zapis servera %s nije objekat" % name)
    typ = _normalize_type(raw.get("type"))
    command = _tokens(raw.get("command"), "command")
    extra_args = _tokens(raw.get("args"), "args")
    url = raw.get("url")
    url = str(url).strip() if url not in (None, "") else None

    warnings = []
    if typ == "local":
        if not command and not extra_args:
            raise ScopesError("local server %s trazi command" % name)
        if url:
            raise ScopesError("local server %s ne smije imati url" % name)
        cmd = command + extra_args
        if SHELL_META_RE.search(os.path.basename(cmd[0])):
            raise ScopesError("zabranjen shell operator u izvrsnom fajlu: %r" % _mask_text(cmd[0]))
        if os.path.basename(cmd[0]) in {"sh", "bash", "zsh", "dash", "ksh", "cmd", "powershell", "pwsh"}:
            if "-c" in cmd[1:] or "-Command" in cmd[1:]:
                warnings.append("shell_c_wrapper")
        for token in cmd[1:]:
            warn = _path_warning(token)
            if warn:
                warnings.append(warn)
    else:
        if command or extra_args:
            raise ScopesError("remote server %s ne smije imati command/args" % name)
        if not url or not _safe_url(url):
            raise ScopesError(
                "remote server %s trazi https url (ili http localhost)" % name
            )
        cmd = []

    env = raw.get("environment")
    if env is None:
        env = raw.get("env") or {}
    if not isinstance(env, dict):
        raise ScopesError("env za %s mora biti objekat kljuc->vrijednost" % name)
    clean_env = {}
    for key, value in env.items():
        key_text = str(key)
        if not ENV_KEY_RE.match(key_text):
            raise ScopesError("neispravan env kljuc za %s: %r" % (name, key_text))
        clean_env[key_text] = "" if value is None else str(value)

    if any(_secret_like(tok) for tok in cmd):
        warnings.append("secret_in_command")
    if any(_secret_like(v) for v in clean_env.values()):
        warnings.append("secret_in_env")
    if len(set(warnings)) != len(warnings):
        warnings = sorted(set(warnings))

    transport = _normalize_transport(raw.get("transport") if raw.get("transport") is not None else
                                     (raw.get("type") if typ == "remote" else None)) if typ == "remote" else None
    headers = _validate_headers(raw.get("headers")) if typ == "remote" else {}
    return {
        "type": typ,
        "transport": transport,
        "headers": headers,
        "command": command,
        "args": extra_args,
        "url": url,
        "env": clean_env,
        "enabled": bool(raw.get("enabled", True)),
        "warnings": warnings,
    }


def _entry_hash(raw: dict) -> str:
    entry = _validate_entry("(hash)", raw)
    payload = {
        "type": entry["type"],
        "transport": entry.get("transport"),
        "headers": sorted((entry.get("headers") or {}).items()),
        "command": entry["command"],
        "args": entry["args"],
        "url": entry["url"],
        "env": sorted(entry["env"].items()),
        "enabled": entry["enabled"],
    }
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _mask_entry(name: str, raw: dict, scope: str, pending: bool = False,
                reason: str = None) -> dict:
    row = {
        "name": name,
        "scope": scope,
        "type": None,
        "enabled": True,
        "command": None,
        "args": None,
        "url": None,
        "env_keys": [],
        "valid": True,
        "pending": pending,
        "warnings": [],
    }
    if pending and reason:
        row["reason"] = reason
    try:
        entry = _validate_entry(name, raw)
    except ScopesError as exc:
        row["valid"] = False
        row["error"] = _mask_text(exc)
        if isinstance(raw, dict):
            try:
                row["type"] = _normalize_type(raw.get("type"))
            except ScopesError:
                pass
        return row
    row["type"] = entry["type"]
    row["enabled"] = entry["enabled"]
    row["command"] = [_mask_text(t) for t in entry["command"]] or None
    row["args"] = [_mask_text(t) for t in entry["args"]] or None
    row["url"] = _mask_text(entry["url"]) if entry["url"] else None
    row["env_keys"] = sorted(entry["env"])
    row["warnings"] = entry["warnings"]
    return row


# ------------------------------------------------------------------ public ---

def load(root: str = ".") -> dict:
    """Load user+local, and put project servers into pending unless they are approved."""
    root_abs = os.path.abspath(os.path.expanduser(root or "."))
    project_path = os.path.join(root_abs, ".mcp.json")
    user_path, local_path = _user_path(), _local_path()

    project_doc = _read_doc(project_path)
    user_doc = _read_doc(user_path)
    local_doc = _read_doc(local_path)
    project = _entries(project_doc, project_path)
    user = _entries(user_doc, user_path)
    local = _entries(local_doc, local_path)
    approvals = {}
    for source in (user_doc.get(APPROVAL_KEY), local_doc.get(APPROVAL_KEY)):
        if isinstance(source, dict):
            approvals.update(source)

    servers = {}
    for name in sorted(user):
        servers[name] = _mask_entry(name, user[name], "user")
    for name in sorted(local):
        servers[name] = _mask_entry(name, local[name], "local")
    for name in sorted(approvals):
        if name in servers and isinstance(approvals[name], dict):
            servers[name]["approved"] = True
            servers[name]["approved_at"] = approvals[name].get("approved_at")

    pending = []
    for name in sorted(project):
        raw = project[name]
        try:
            digest = _entry_hash(raw)
        except ScopesError:
            pending.append(_mask_entry(name, raw, "project", True, "invalid"))
            continue

        approved = name in approvals and isinstance(approvals[name], dict)
        if approved and approvals[name].get("hash") == digest and name in servers:
            servers[name]["approved"] = True
            servers[name]["approved_at"] = approvals[name].get("approved_at")
            continue
        if approved and approvals[name].get("hash") == digest:
            continue

        reason = "changed" if approved else "unapproved"
        row = _mask_entry(name, raw, "project", True, reason)
        if name in local:
            row["warnings"] = sorted(set(row["warnings"] + ["shadowed_by_local"]))
        elif name in user:
            row["warnings"] = sorted(set(row["warnings"] + ["shadowed_by_user"]))
        pending.append(row)

    return {
        "ok": True,
        "version": VERSION,
        "root": root_abs,
        "project_path": project_path,
        "user_path": user_path,
        "local_path": local_path,
        "servers": servers,
        "pending": pending,
        "counts": {
            "servers": len(servers),
            "pending": len(pending),
            "project": len(project),
            "user": len(user),
            "local": len(local),
        },
    }


def approve(root: str, name: str, scope: str = "local") -> dict:
    """Odobri projektni server: kopiraj ga u local/user i zapamti hash."""
    clean_name = _validate_name(name)
    scope_text = str(scope or "local").strip().lower()
    if scope_text not in SCOPES:
        raise ScopesError("scope mora biti local ili user (dobijeno %r)" % scope)
    root_abs = os.path.abspath(os.path.expanduser(root or "."))
    project_path = os.path.join(root_abs, ".mcp.json")
    project = _entries(_read_doc(project_path, required=True), project_path)
    if clean_name not in project:
        raise ScopesError("server %r nema u %s" % (clean_name, project_path))

    raw = project[clean_name]
    entry = _validate_entry(clean_name, raw)
    digest = _entry_hash(raw)

    target = _local_path() if scope_text == "local" else _user_path()
    with _locked(target):
        doc = _read_doc(target)
        key = _container(doc, target)
        entries = doc.get(key)
        if not isinstance(entries, dict):
            entries = {}
            doc[key] = entries
        entries[clean_name] = copy.deepcopy(raw)
        ledger = doc.get(APPROVAL_KEY)
        if not isinstance(ledger, dict):
            ledger = {}
        ledger[clean_name] = {
            "hash": digest,
            "scope": scope_text,
            "approved_at": _iso(),
        }
        doc[APPROVAL_KEY] = ledger
        backup = _write_doc(target, doc)

    return {
        "ok": True,
        "version": VERSION,
        "name": clean_name,
        "scope": scope_text,
        "path": target,
        "approved_hash": digest,
        "approved_at": _iso(),
        "warnings": entry["warnings"],
        "backup": backup,
    }


def list_scopes(root: str = ".") -> list:
    """Tabela: name, scope, approved, type, status (za CLI i pregled)."""
    data = load(root)
    rows = []
    for name, row in data["servers"].items():
        rows.append({
            "name": name,
            "scope": row["scope"],
            "approved": bool(row.get("approved")),
            "type": row["type"],
            "status": "ok" if row["valid"] else "invalid",
        })
    for row in data["pending"]:
        rows.append({
            "name": row["name"],
            "scope": "project",
            "approved": False,
            "type": row["type"],
            "status": "pending" if row["valid"] else "invalid",
            "reason": row.get("reason"),
        })
    rows.sort(key=lambda r: (r["scope"] != "local", r["name"]))
    return rows


# --------------------------------------------------------------------- CLI ---

def _emit(obj) -> None:
    json.dump(obj, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")


def _usage() -> str:
    return (
        "gama_mcp_scopes.py %s\n"
        "  list [ROOT] [--json]\n"
        "  pending [ROOT] [--json]\n"
        "  approve [ROOT] NAME [--scope local|user] [--json]\n"
        "Opcije: --root R, --name N, --json\n"
        "Env: GAMA_MCP_USER_PATH, GAMA_MCP_LOCAL_PATH\n" % VERSION
    )


def _parse_args(argv):
    action = None
    positional = []
    opts = {"json": False, "root": None, "name": None, "scope": "local"}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help", "help"):
            raise SystemExit(_usage())
        if arg in ("-v", "--version", "version"):
            raise SystemExit(json.dumps({"ok": True, "version": VERSION}))
        if arg == "--json":
            opts["json"] = True
            i += 1
        elif arg in ("--root", "--name", "--scope"):
            if i + 1 >= len(argv):
                raise ScopesError("%s trazi vrijednost" % arg)
            opts[arg.lstrip("-")] = argv[i + 1]
            i += 2
        elif arg.startswith("-"):
            raise ScopesError("nepoznat argument: %s" % arg)
        elif action is None:
            action = arg
            i += 1
        else:
            positional.append(arg)
            i += 1
    if action not in ("list", "pending", "approve"):
        raise ScopesError("nepoznata akcija %r (list|pending|approve)" % action)
    if action == "approve":
        if len(positional) > 2:
            raise ScopesError("previse argumenata za approve")
        if positional:
            opts["root"] = opts["root"] or positional[0]
        if len(positional) > 1:
            opts["name"] = opts["name"] or positional[1]
        if not opts["name"]:
            raise ScopesError("approve trazi <root> <name> ili --root/--name")
    else:
        if len(positional) > 1:
            raise ScopesError("previse argumenata za %s" % action)
        if positional:
            opts["root"] = opts["root"] or positional[0]
    return action, opts


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        sys.stdout.write(_usage())
        return 0
    try:
        action, opts = _parse_args(argv)
        root = opts["root"] or "."
        if action == "list":
            data = load(root)
            if opts["json"]:
                _emit(data)
            else:
                _print_table(list_scopes(root))
            return 0
        if action == "pending":
            data = load(root)
            if opts["json"]:
                _emit({"ok": True, "root": data["root"], "pending": data["pending"],
                       "count": len(data["pending"])})
            else:
                _print_table([r for r in list_scopes(root) if r.get("status", "").startswith("pending")
                              or r.get("scope") == "project"])
                if not data["pending"]:
                    print("nema pending servera")
            return 0
        result = approve(root, opts["name"], opts["scope"])
        if opts["json"]:
            _emit(result)
        else:
            print("odobren %s -> %s (%s)" % (result["name"], result["scope"], result["path"]))
        return 0
    except ScopesError as exc:
        if "--json" in argv:
            _emit({"ok": False, "error": _mask_text(exc)})
        else:
            sys.stderr.write("greska: %s\n" % _mask_text(exc))
        return 2


def _print_table(rows) -> None:
    if not rows:
        print("nema servera")
        return
    print("%-28s %-8s %-9s %-8s %s" % ("NAME", "SCOPE", "APPROVED", "TYPE", "STATUS"))
    for row in rows:
        print("%-28s %-8s %-9s %-8s %s" % (
            row["name"], row["scope"], "yes" if row["approved"] else "no",
            row["type"] or "?", row["status"],
        ))


if __name__ == "__main__":
    raise SystemExit(main())
