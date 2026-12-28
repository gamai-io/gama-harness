"""RECIPES_V1 — deterministic recipes with parameters (Goose style, no LLM).

Format (JSON; YAML if pyyaml is available):
{
  "name": "name", "version": "1",
  "params": {"p": {"type": "string|integer|number|boolean",
                   "required": true, "default": ...}},
  "steps": [
    {"id": "s1", "tool": "run|fs_write|fs_read|http_get",
     "args": {...}, "verify": {"exit": 0} or {"contains": "..."}}
  ]
}

Security:
- run: argv list, shell=False, command allowlist
  (python3/pytest/echo/cat/ls/grep/df/date).
- fs_write/fs_read: only /tmp/gama_work (no path traversal or symlink escape).
- http_get: only https and only public hosts (no internal/reserved IPs).
- timeout per step, stop on first error, secrets are not printed.

Public API: load_recipes(dir) -> {name: recipe}, run(name|recipe, params,
dry_run=False, timeout=None) -> result, tool_recipe(args) for harness dispatch.

Timeouts:
- step["timeout"]: seconds per step (default 60, min 1, max 300).
- recipe["timeout"]: total for the recipe (default 300, min 1, max 900);
  run(timeout=...) can override it.
"""
from __future__ import annotations

import contextlib
import hashlib
import http.client
import ipaddress
import json
import os
import re
import shlex
import shutil
import signal
import socket
import ssl
import stat
import subprocess
import time
import urllib.parse
import urllib.request

try:
    import yaml as _yaml
except Exception:
    _yaml = None

VERSION = "RECIPES_V1"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RECIPES_DIR = os.path.join(BASE_DIR, "recipes")
WORK_DIR = "/tmp/gama_work"
ALLOWED_COMMANDS = {"python3", "pytest", "echo", "cat", "ls", "grep", "df", "date"}
ALLOWED_TOOLS = {"run", "fs_write", "fs_read", "http_get", "recipe"}
RECIPE_MAX_DEPTH_DEFAULT = 3
MAX_TIMEOUT = 600
STEP_TIMEOUT_DEFAULT = 60
STEP_TIMEOUT_MAX = 300
RECIPE_TIMEOUT_DEFAULT = 300
RECIPE_TIMEOUT_MAX = 900
MAX_OUT = 20000
MAX_HTTP_BYTES = 1024 * 1024

LAST_LOAD_ERRORS = []


class RecipeError(Exception):
    """Error in recipe, parameters, security, or verification."""


class StepTimeout(RecipeError):
    """Step (or recipe) exceeded the allowed time; process was killed."""

    def __init__(self, seconds):
        self.seconds = float(seconds)
        super().__init__("timeout posle %ss" % _fmt_secs(self.seconds))


_TYPES = {
    "string": str, "str": str,
    "integer": int, "int": int,
    "number": float, "float": float,
    "boolean": bool, "bool": bool,
}
_SECRET_KEY = re.compile(
    r"(?i)(pass(word)?|secret|token|api[_-]?key|apikey|credential|private[_-]?key)")
_PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def _fmt_secs(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return str(value)
    if value.is_integer():
        return str(int(value))
    return ("%.1f" % value).rstrip("0").rstrip(".")


def _clamp_timeout(value, default=120):
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = float(default)
    if value <= 0:
        value = float(default)
    return max(1.0, min(value, float(MAX_TIMEOUT)))


def _clamp_step_timeout(value, default=STEP_TIMEOUT_DEFAULT):
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = float(default)
    if value <= 0:
        value = float(default)
    return max(1.0, min(value, float(STEP_TIMEOUT_MAX)))


def _clamp_recipe_timeout(value, default=RECIPE_TIMEOUT_DEFAULT):
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = float(default)
    if value <= 0:
        value = float(default)
    return max(1.0, min(value, float(RECIPE_TIMEOUT_MAX)))


def _kill_process(proc):
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        with contextlib.suppress(Exception):
            proc.kill()


def _run_argv(argv, cwd, timeout, env):
    """Run argv without a shell; on timeout kill the entire process group."""
    proc = subprocess.Popen(
        argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, shell=False, env=env, start_new_session=True)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_process(proc)
        with contextlib.suppress(Exception):
            proc.communicate(timeout=5)
        raise StepTimeout(timeout) from None
    return proc.returncode, out or "", err or ""


def _redact(obj):
    if isinstance(obj, dict):
        return {
            k: ("***" if _SECRET_KEY.search(str(k)) else _redact(v))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_redact(v) for v in obj]
    return obj


def _coerce(value, typ):
    t = str(typ or "string").strip().lower()
    if t not in _TYPES:
        raise RecipeError("nepoznat tip parametra: %s" % typ)
    if t in ("string", "str"):
        if isinstance(value, (dict, list)):
            raise RecipeError("parametar mora biti string, dobio %s" % type(value).__name__)
        return str(value)
    if t in ("integer", "int"):
        if isinstance(value, bool):
            raise RecipeError("parametar mora biti integer, dobio bool")
        if isinstance(value, int):
            return value
        try:
            if isinstance(value, float):
                if not value.is_integer():
                    raise ValueError
                return int(value)
            return int(str(value).strip())
        except (TypeError, ValueError):
            raise RecipeError("parametar mora biti integer, dobio %r" % (value,)) from None
    if t in ("number", "float"):
        if isinstance(value, bool):
            raise RecipeError("parametar mora biti number, dobio bool")
        try:
            return float(value)
        except (TypeError, ValueError):
            raise RecipeError("parametar mora biti number, dobio %r" % (value,)) from None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in ("1", "true", "yes", "y", "on", "da"):
        return True
    if s in ("0", "false", "no", "n", "off", "ne"):
        return False
    raise RecipeError("parametar mora biti boolean, dobio %r" % (value,))


def _validate_recipe(recipe):
    if not isinstance(recipe, dict):
        raise RecipeError("recept mora biti JSON/YAML objekat")
    name = recipe.get("name")
    if not isinstance(name, str) or not name.strip():
        raise RecipeError("recept nema ispravan 'name'")
    steps = recipe.get("steps")
    if not isinstance(steps, list) or not steps:
        raise RecipeError("recept '%s' nema 'steps'" % name)
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            raise RecipeError("korak %d nije objekat" % (i + 1))
        tool = str(step.get("tool") or "").strip().lower()
        if tool not in ALLOWED_TOOLS:
            raise RecipeError(
                "korak %d: tool nije dozvoljen: %s (dozvoljeno: %s)"
                % (i + 1, tool or "(prazno)", ", ".join(sorted(ALLOWED_TOOLS))))
        args = step.get("args")
        if args is not None and not isinstance(args, dict):
            raise RecipeError("korak %d: args mora biti objekat" % (i + 1))
        if tool == "recipe":
            if not isinstance(args, dict) or not isinstance(args.get("name"), str) or not args.get("name").strip():
                raise RecipeError("korak %d: recipe step trazi args.name" % (i + 1))
            if not re.match(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}$", args.get("name").strip()):
                raise RecipeError("korak %d: recipe args.name nije validan" % (i + 1))
            if "dir" in args:
                raise RecipeError("korak %d: recipe step ne dozvoljava args.dir" % (i + 1))
            if args.get("params") is not None and not isinstance(args.get("params"), dict):
                raise RecipeError("korak %d: recipe args.params mora biti objekat" % (i + 1))
        verify = step.get("verify")
        if verify is not None and not isinstance(verify, dict):
            raise RecipeError("korak %d: verify mora biti objekat" % (i + 1))
    return recipe


def _validate_params(recipe, params):
    params = params or {}
    if not isinstance(params, dict):
        raise RecipeError("params mora biti objekat")
    spec = recipe.get("params") or {}
    if not isinstance(spec, dict):
        raise RecipeError("'params' u receptu mora biti objekat")
    resolved = {}
    for name, pspec in spec.items():
        pspec = pspec or {}
        if name in params:
            raw = params[name]
        elif "default" in pspec:
            raw = pspec["default"]
        elif pspec.get("required"):
            raise RecipeError("nedostaje obavezan parametar: %s" % name)
        else:
            continue
        resolved[name] = _coerce(raw, pspec.get("type") or "string")
    for name in params:
        if name not in spec:
            raise RecipeError("nepoznat parametar: %s" % name)
    return resolved


def _subst(obj, params):
    if isinstance(obj, str):
        def _repl(m):
            key = m.group(1)
            if key not in params:
                raise RecipeError("nepoznat parametar u sablonu: {{%s}}" % key)
            return str(params[key])
        return _PLACEHOLDER.sub(_repl, obj)
    if isinstance(obj, list):
        return [_subst(v, params) for v in obj]
    if isinstance(obj, dict):
        return {k: _subst(v, params) for k, v in obj.items()}
    return obj


def _ensure_workdir():
    os.makedirs(WORK_DIR, exist_ok=True)


def _resolve_work_path(path, create_parent=False):
    if not path:
        raise RecipeError("fs: nedostaje 'path'")
    _ensure_workdir()
    p = os.path.abspath(str(path))
    root_abs = os.path.abspath(WORK_DIR)
    real_root = os.path.realpath(WORK_DIR)
    if not (p == root_abs or p.startswith(root_abs + os.sep)) and not (
        p == real_root or p.startswith(real_root + os.sep)
    ):
        raise RecipeError("fs: putanja van %s nije dozvoljena: %s" % (WORK_DIR, path))
    name = os.path.basename(p)
    if name in ("", ".", ".."):
        raise RecipeError("fs: neispravno ime fajla: %s" % path)
    parent = os.path.dirname(p)
    if create_parent:
        os.makedirs(parent, exist_ok=True)
    real_parent = os.path.realpath(parent)
    if not (real_parent == real_root or real_parent.startswith(real_root + os.sep)):
        raise RecipeError("fs: putanja van %s nije dozvoljena (symlink): %s" % (WORK_DIR, path))
    final = os.path.join(real_parent, name)
    if os.path.islink(final):
        raise RecipeError("fs: symlink nije dozvoljen: %s" % path)
    return final


def _safe_cwd(value):
    _ensure_workdir()
    c = os.path.abspath(str(value or WORK_DIR))
    real_root = os.path.realpath(WORK_DIR)
    real = os.path.realpath(c)
    if not (real == real_root or real.startswith(real_root + os.sep)):
        raise RecipeError("run: cwd van %s nije dozvoljen: %s" % (WORK_DIR, value))
    if not os.path.isdir(real):
        raise RecipeError("run: cwd ne postoji: %s" % value)
    return real


def _allowed_command(base):
    base = str(base or "")
    return base in ALLOWED_COMMANDS or bool(re.fullmatch(r"python3(?:\.\d{1,2})?", base))


def _do_run(args, timeout):
    argv = args.get("argv")
    if argv is None:
        cmd = str(args.get("cmd") or args.get("command") or "").strip()
        if not cmd:
            raise RecipeError("run: nedostaje 'cmd'")
        try:
            argv = shlex.split(cmd)
        except ValueError as exc:
            raise RecipeError("run: neispravna komanda: %s" % exc) from exc
    if not isinstance(argv, list) or not argv:
        raise RecipeError("run: 'argv' mora biti neprazna lista")
    argv = [str(x) for x in argv]
    base = os.path.basename(argv[0])
    if not _allowed_command(base):
        raise RecipeError(
            "run: komanda nije dozvoljena: %s (dozvoljeno: %s)"
            % (base, ", ".join(sorted(ALLOWED_COMMANDS))))
    exe = argv[0]
    if os.path.isabs(exe):
        allowed = shutil.which(base)
        if not allowed or os.path.realpath(exe) != os.path.realpath(allowed):
            raise RecipeError("run: apsolutna putanja nije dozvoljena: %s" % exe[:200])
        exe = os.path.realpath(exe)
    else:
        exe = shutil.which(base)
        if not exe:
            raise RecipeError("run: komanda nije nadjena: %s" % argv[0])
        if not _allowed_command(os.path.basename(exe)):
            raise RecipeError("run: komanda nije dozvoljena: %s" % exe)
    argv = [exe, *argv[1:]]
    cwd = _safe_cwd(args.get("cwd") or WORK_DIR)
    tmo = min(_clamp_timeout(timeout, default=timeout),
              _clamp_timeout(args.get("timeout", timeout), default=timeout))
    env = {k: v for k, v in os.environ.items() if not _SECRET_KEY.search(k)}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env.setdefault("HOME", "/tmp")
    env.setdefault("LANG", "C.UTF-8")
    try:
        proc = subprocess.run(
            argv, cwd=cwd, capture_output=True, text=True,
            timeout=tmo, shell=False, env=env)
    except subprocess.TimeoutExpired:
        raise StepTimeout(tmo) from None
    except FileNotFoundError:
        raise RecipeError("run: komanda nije nadjena: %s" % argv[0]) from None
    except OSError as exc:
        raise RecipeError("run: greska: %s" % str(exc)[:200]) from exc
    out = (proc.stdout or "")[-MAX_OUT:]
    err = (proc.stderr or "")[-MAX_OUT:]
    result = {"ok": proc.returncode == 0, "rc": proc.returncode, "out": out, "err": err}
    return result, out + "\n" + err


def _do_fs_write(args, timeout):
    path = args.get("path") or args.get("file")
    content = args.get("content")
    if content is None:
        content = ""
    content = str(content)
    real = _resolve_work_path(path, create_parent=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    try:
        fd = os.open(real, flags, 0o600)
    except OSError as exc:
        raise RecipeError("fs_write: ne mogu otvoriti fajl: %s" % str(exc)[:120]) from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            os.close(fd)
            raise RecipeError("fs_write: nije regularan fajl: %s" % path)
    except RecipeError:
        raise
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(content)
    data = content.encode("utf-8")
    result = {
        "ok": True,
        "path": real,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    return result, content


def _do_fs_read(args, timeout):
    path = args.get("path") or args.get("file")
    real = _resolve_work_path(path, create_parent=False)
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    try:
        fd = os.open(real, flags)
    except OSError as exc:
        raise RecipeError("fs_read: fajl ne postoji/ne moze se otvoriti: %s (%s)" % (path, str(exc)[:80])) from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise RecipeError("fs_read: nije regularan fajl: %s" % path)
        with os.fdopen(fd, encoding="utf-8", errors="replace") as fh:
            fd = None
            text = fh.read(MAX_OUT)
    finally:
        if fd is not None:
            os.close(fd)
    result = {
        "ok": True,
        "path": real,
        "bytes": len(text.encode("utf-8")),
        "text": text,
    }
    return result, text


def _check_public_https(url):
    parts = urllib.parse.urlsplit(str(url))
    if parts.scheme.lower() != "https":
        raise RecipeError("http_get: samo https je dozvoljen")
    host = (parts.hostname or "").strip().lower()
    if not host:
        raise RecipeError("http_get: nedostaje host")
    if host in ("localhost", "ip6-localhost", "ip6-loopback"):
        raise RecipeError("http_get: interni host nije dozvoljen: %s" % host)
    if host.endswith((".localhost", ".local", ".internal", ".lan", ".home", ".intranet")):
        raise RecipeError("http_get: interni host nije dozvoljen: %s" % host)
    ips = []
    try:
        ips = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, parts.port or 443, proto=socket.IPPROTO_TCP)
            ips = [ipaddress.ip_address(info[4][0]) for info in infos]
        except Exception:
            raise RecipeError("http_get: ne mogu provjeriti host: %s" % host) from None
    if not ips:
        raise RecipeError("http_get: ne mogu provjeriti host: %s" % host)
    for ip in ips:
        if not ip.is_global:
            raise RecipeError("http_get: interni/rezervisan IP nije dozvoljen (%s)" % ip)
    return parts


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RecipeError("http_get: redirect nije dozvoljen (%s)" % str(code))


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect only to a validated global IP (prevents DNS rebinding/SSRF)."""
    def connect(self):
        host = self.host
        port = self.port or 443
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
        chosen = None
        for info in infos:
            try:
                ip = ipaddress.ip_address(info[4][0])
            except Exception:
                continue
            if ip.is_global:
                chosen = info[4][0]
                break
        if not chosen:
            raise OSError("no global IP for host")
        sock = socket.create_connection((chosen, port), self.timeout, self.source_address)
        self.sock = self._context.wrap_socket(sock, server_hostname=host)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_PinnedHTTPSConnection, req, context=self._context)


_SSL_CTX = ssl.create_default_context()
_SAFE_HTTP = urllib.request.build_opener(_NoRedirect(), _PinnedHTTPSHandler(context=_SSL_CTX))


def _do_http_get(args, timeout):
    url = str(args.get("url") or "")
    if not url:
        raise RecipeError("http_get: nedostaje 'url'")
    _check_public_https(url)
    tmo = _clamp_timeout(timeout, default=timeout)
    if args.get("timeout") is not None:
        tmo = min(tmo, _clamp_timeout(args.get("timeout"), default=tmo))
    req = urllib.request.Request(url, headers={"User-Agent": "GAMA-RECIPES/1"})
    try:
        with _SAFE_HTTP.open(req, timeout=tmo) as resp:
            status = getattr(resp, "status", 200)
            raw = resp.read(MAX_HTTP_BYTES + 1)
    except RecipeError:
        raise
    except Exception as exc:
        raise RecipeError("http_get: greska: %s" % str(exc)[:200]) from exc
    truncated = len(raw) > MAX_HTTP_BYTES
    raw = raw[:MAX_HTTP_BYTES]
    text = raw.decode("utf-8", errors="replace")
    result = {
        "ok": 200 <= int(status) < 400,
        "status": int(status),
        "bytes": len(raw),
        "truncated": truncated,
        "text": text[:4000],
    }
    return result, text


def _exec_tool(tool, args, timeout):
    tool = str(tool or "").strip().lower()
    if tool not in ALLOWED_TOOLS:
        raise RecipeError("tool nije dozvoljen: %s" % (tool or "(prazno)"))
    if not isinstance(args, dict):
        raise RecipeError("args mora biti objekat")
    limit = _clamp_step_timeout(timeout)
    if tool == "run":
        return _do_run(args, limit)
    if tool == "fs_write":
        return _do_fs_write(args, limit)
    if tool == "fs_read":
        return _do_fs_read(args, limit)
    return _do_http_get(args, limit)


def _verify(step, result, verify_text):
    spec = step.get("verify")
    if not spec:
        return bool(result.get("ok", True)), None
    checks = []
    if "exit" in spec:
        rc = result.get("rc")
        try:
            want = int(spec["exit"])
        except (TypeError, ValueError):
            raise RecipeError("verify.exit mora biti broj") from None
        checks.append(("exit", rc is not None and int(rc) == want,
                       "rc=%s ocekivano=%s" % (rc, want)))
    if "contains" in spec:
        needle = str(spec["contains"])
        checks.append(("contains", needle in (verify_text or ""),
                       "sadrzi %r" % needle))
    if not checks:
        return bool(result.get("ok", True)), None
    return all(c[1] for c in checks), checks


def _max_sub_depth():
    try:
        return max(1, min(10, int(os.environ.get("GAMA_RECIPE_MAX_DEPTH", str(RECIPE_MAX_DEPTH_DEFAULT)) or RECIPE_MAX_DEPTH_DEFAULT)))
    except Exception:
        return RECIPE_MAX_DEPTH_DEFAULT


def _validate_recipe_ref(args, depth, stack, current_name, recipes_dir=None):
    if depth >= _max_sub_depth():
        raise RecipeError("sub-recipe max depth %d dostignut" % _max_sub_depth())
    sub_name = str(args.get("name") or "").strip()
    if not sub_name:
        raise RecipeError("recipe step: args.name je obavezan")
    if not re.match(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}$", sub_name):
        raise RecipeError("recipe step: args.name nije validan")
    if sub_name == current_name or sub_name in stack:
        raise RecipeError("sub-recipe cycle: %s" % " -> ".join(list(stack) + [current_name, sub_name]))
    sub_params = args.get("params") or {}
    if not isinstance(sub_params, dict):
        raise RecipeError("recipe step: params mora biti objekat")
    subs = load_recipes(recipes_dir)
    if sub_name not in subs:
        raise RecipeError("sub-recept ne postoji: %s" % sub_name)
    _validate_params(subs[sub_name], sub_params)


def _exec_recipe_step(args, timeout, depth, stack, current_name, recipes_dir=None, dry_run=False):
    if depth >= _max_sub_depth():
        raise RecipeError("sub-recipe max depth %d dostignut" % _max_sub_depth())
    sub_name = str(args.get("name") or "").strip()
    if not sub_name:
        raise RecipeError("recipe step: args.name je obavezan")
    if not re.match(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}$", sub_name):
        raise RecipeError("recipe step: args.name nije validan")
    if sub_name == current_name or sub_name in stack:
        raise RecipeError("sub-recipe cycle: %s" % " -> ".join(list(stack) + [current_name, sub_name]))
    sub_params = args.get("params") or {}
    if not isinstance(sub_params, dict):
        raise RecipeError("recipe step: params mora biti objekat")
    subs = load_recipes(recipes_dir)
    if sub_name not in subs:
        raise RecipeError("sub-recept ne postoji: %s" % sub_name)
    sub_out = _run_recipe(subs[sub_name], sub_params, dry_run=dry_run, timeout=timeout,
                          _depth=depth + 1, _stack=list(stack) + [current_name],
                          _recipes_dir=recipes_dir)
    if sub_out.get("timeout"):
        raise StepTimeout(timeout)
    result = {"ok": bool(sub_out.get("ok")), "sub_recipe": sub_name,
              "steps": len(sub_out.get("steps") or []), "ms": sub_out.get("ms")}
    if sub_out.get("err"):
        result["err"] = sub_out.get("err")
    verify_text = json.dumps(sub_out, ensure_ascii=False)[:MAX_OUT]
    return result, verify_text


def _run_recipe(recipe, params=None, dry_run=False, timeout=None, _depth=0, _stack=None, _recipes_dir=None):
    started = time.monotonic()
    name = recipe.get("name") if isinstance(recipe, dict) else "?"
    out = {
        "ok": False,
        "recipe": name,
        "version": (recipe.get("version") if isinstance(recipe, dict) else None) or "1",
        "dry_run": bool(dry_run),
        "params": {},
        "steps": [],
        "failed_step": None,
    }
    stack = list(_stack or [])
    try:
        _validate_recipe(recipe)
        resolved = _validate_params(recipe, params)
        out["params"] = _redact(resolved)
        recipe_raw = timeout if timeout is not None else recipe.get("timeout")
        recipe_limit = _clamp_recipe_timeout(recipe_raw)
        deadline = started + recipe_limit
        for index, step in enumerate(recipe.get("steps") or []):
            step_id = str(step.get("id") or ("step%d" % (index + 1)))
            tool = str(step.get("tool") or "").strip().lower()
            args = _subst(step.get("args") or {}, resolved)
            step_started = time.monotonic()
            if dry_run:
                if tool == "recipe":
                    _validate_recipe_ref(args, _depth, stack, str(name or ""), _recipes_dir)
                out["steps"].append({
                    "id": step_id,
                    "tool": tool,
                    "ok": True,
                    "dry_run": True,
                    "args": _redact(args),
                    "ms": int((time.monotonic() - step_started) * 1000),
                })
                continue
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                out["steps"].append({
                    "id": step_id, "tool": tool, "ok": False,
                    "timeout": True, "err": "recipe timeout",
                    "ms": int((time.monotonic() - step_started) * 1000),
                })
                out["failed_step"] = step_id
                out["timeout"] = True
                out["err"] = "recipe timeout posle %ss" % _fmt_secs(recipe_limit)
                out["ms"] = int((time.monotonic() - started) * 1000)
                return out
            step_limit = _clamp_step_timeout(step.get("timeout"))
            effective = min(step_limit, remaining)
            recipe_limited = remaining < step_limit
            try:
                if tool == "recipe":
                    result, verify_text = _exec_recipe_step(
                        args, effective, _depth, stack, str(name or ""),
                        recipes_dir=_recipes_dir, dry_run=dry_run)
                else:
                    result, verify_text = _exec_tool(tool, args, effective)
            except StepTimeout:
                if recipe_limited:
                    msg = "recipe timeout posle %ss" % _fmt_secs(recipe_limit)
                else:
                    msg = "timeout posle %ss" % _fmt_secs(step_limit)
                out["steps"].append({
                    "id": step_id, "tool": tool, "ok": False,
                    "verified": False, "timeout": True, "err": msg,
                    "ms": int((time.monotonic() - step_started) * 1000),
                })
                out["failed_step"] = step_id
                out["timeout"] = True
                out["err"] = msg
                out["ms"] = int((time.monotonic() - started) * 1000)
                return out
            step_verify = dict(step)
            step_verify["verify"] = _subst(step.get("verify") or {}, resolved)
            verified, checks = _verify(step_verify, result, verify_text)
            entry = dict(result)
            entry.update({
                "id": step_id,
                "tool": tool,
                "verified": verified,
                "ok": bool(verified),
                "ms": int((time.monotonic() - step_started) * 1000),
            })
            if checks is not None:
                entry["checks"] = [
                    {"name": n, "ok": o, "detail": d} for n, o, d in checks]
            out["steps"].append(entry)
            if not verified:
                out["failed_step"] = step_id
                _detail = str((result or {}).get("err") or "")[:200] if (
                    tool == "recipe" and isinstance(result, dict)) else ""
                out["err"] = ("korak '%s' nije prosao verifikaciju" % step_id) + (
                    ": " + _detail if _detail else "")
                out["ms"] = int((time.monotonic() - started) * 1000)
                return out
        out["ok"] = True
        out["ms"] = int((time.monotonic() - started) * 1000)
        return out
    except RecipeError as exc:
        out["ok"] = False
        out["err"] = str(exc)
        out["ms"] = int((time.monotonic() - started) * 1000)
        return out
    except Exception as exc:
        out["ok"] = False
        out["err"] = "interna greska: %s" % str(exc)[:300]
        out["ms"] = int((time.monotonic() - started) * 1000)
        return out


def _cron_field(spec, lo, hi):
    vals = set()
    for part in str(spec or "").split(","):
        p = part.strip()
        if not p:
            return None
        step = 1
        if "/" in p:
            p, st = p.split("/", 1)
            try:
                step = int(st)
            except Exception:
                return None
            if step < 1:
                return None
        if p == "*":
            a, b = lo, hi
        elif "-" in p:
            x, y = p.split("-", 1)
            try:
                a, b = int(x), int(y)
            except Exception:
                return None
        else:
            try:
                a = b = int(p)
            except Exception:
                return None
        if a < lo or b > hi or a > b:
            return None
        vals.update(range(a, b + 1, step))
    return vals or None


def validate_cron(expr):
    """Validate 5-field cron (min hour dom mon dow) with field ranges; raises RecipeError."""
    s = str(expr or "").strip()
    parts = s.split()
    if len(parts) != 5:
        raise RecipeError("cron mora imati 5 polja (min hour dom mon dow)")
    bounds = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 6))
    for p, (lo, hi) in zip(parts, bounds):
        if _cron_field(p, lo, hi) is None:
            raise RecipeError("cron polje nije validno: %r" % p[:40])
    return " ".join(parts)


def schedule_spec(recipe_name, cron, params=None, name=None, timezone="", directory=None):
    """Build a schedule job dict for the existing harness `schedule` tool (action=add)."""
    rn = str(recipe_name or "").strip()
    if not rn or not re.match(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}$", rn):
        return {"ok": False, "err": "ime recepta je obavezno/nevalidno"}
    try:
        cr = validate_cron(cron)
    except RecipeError as exc:
        return {"ok": False, "err": str(exc)}
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return {"ok": False, "err": "params mora biti objekat"}
    tz = str(timezone or "").strip()
    if tz:
        return {"ok": False, "err": "timezone nije podrzan u harness schedule"}
    recipes = load_recipes(directory)
    if rn not in recipes:
        return {"ok": False, "err": "recept ne postoji: %s" % rn}
    try:
        _validate_params(recipes[rn], params)
    except RecipeError as exc:
        return {"ok": False, "err": "params: %s" % str(exc)[:200]}
    sched_name = str(name or ("recipe-" + rn))[:64]
    if not re.match(r"^[A-Za-z0-9._-]{1,64}$", sched_name):
        return {"ok": False, "err": "ime zakazanog posla nije validno (A-Za-z0-9._-, max 64)"}
    job = {
        "action": "add",
        "name": sched_name,
        "cron": cr,
        "tool": "recipe_run",
        "args": {"action": "run", "name": rn, "params": dict(params)},
        "replace": False,
    }
    if tz:
        job["timezone"] = tz
    return {"ok": True, "schedule": job}


def load_recipes(directory=None):
    """Load all recipes from the folder. Return {name: recipe}; errors in LAST_LOAD_ERRORS."""
    global LAST_LOAD_ERRORS
    LAST_LOAD_ERRORS = []
    folder = directory or os.environ.get("GAMA_RECIPES_DIR") or DEFAULT_RECIPES_DIR
    recipes = {}
    if not os.path.isdir(folder):
        return recipes
    for filename in sorted(os.listdir(folder)):
        path = os.path.join(folder, filename)
        if not os.path.isfile(path):
            continue
        low = filename.lower()
        try:
            if low.endswith(".json"):
                with open(path, encoding="utf-8") as fh:
                    data = json.load(fh)
            elif low.endswith((".yaml", ".yml")):
                if _yaml is None:
                    LAST_LOAD_ERRORS.append("%s: pyyaml nije dostupan" % filename)
                    continue
                with open(path, encoding="utf-8") as fh:
                    data = _yaml.safe_load(fh)
            else:
                continue
            _validate_recipe(data)
            recipes[data["name"]] = data
        except Exception as exc:
            LAST_LOAD_ERRORS.append("%s: %s" % (filename, str(exc)[:200]))
    return recipes


def run(name, params=None, dry_run=False, timeout=None):
    """Run a recipe by name (or directly a recipe dict)."""
    if isinstance(name, dict):
        return _run_recipe(name, params, dry_run=dry_run, timeout=timeout)
    if not isinstance(name, str) or not name.strip():
        return {"ok": False, "err": "ime recepta je obavezno"}
    recipes = load_recipes()
    if name not in recipes:
        available = ", ".join(sorted(recipes)) or "-"
        return {"ok": False, "err": "recept ne postoji: %s (dostupni: %s)" % (name, available)}
    return _run_recipe(recipes[name], params, dry_run=dry_run, timeout=timeout)


def tool_recipe(args=None):
    """Harness dispatch: action=list|run. Also works with 'dir' for another folder."""
    payload = args if isinstance(args, dict) else {}
    action = str(payload.get("action") or "run").strip().lower()
    directory = payload.get("dir") or None
    if action == "list":
        recipes = load_recipes(directory)
        items = [
            {
                "name": rec.get("name"),
                "version": rec.get("version") or "1",
                "params": _redact(rec.get("params") or {}),
                "steps": len(rec.get("steps") or []),
            }
            for rec in recipes.values()
        ]
        return {"ok": True, "recipes": items, "count": len(items),
                "errors": LAST_LOAD_ERRORS[-20:]}
    if action == "schedule":
        return schedule_spec(payload.get("name"), payload.get("cron"), payload.get("params"),
                             name=payload.get("schedule_name"), timezone=payload.get("timezone") or "",
                             directory=directory)
    if action != "run":
        return {"ok": False, "err": "action mora biti run|list|schedule"}
    name = payload.get("name")
    params = payload.get("params") or {}
    dry_run = bool(payload.get("dry_run"))
    timeout = payload.get("timeout")
    if directory:
        recipes = load_recipes(directory)
        if name not in recipes:
            return {"ok": False, "err": "recept ne postoji: %s" % name}
        return _run_recipe(recipes[name], params, dry_run=dry_run, timeout=timeout,
                           _recipes_dir=directory)
    return run(name, params, dry_run=dry_run, timeout=timeout)


__all__ = ["VERSION", "RecipeError", "load_recipes", "run", "tool_recipe",
           "validate_cron", "schedule_spec", "RECIPE_MAX_DEPTH_DEFAULT"]
