"""RECIPES_V1 — deterministicki recepti sa parametrima (Goose stil, bez LLM-a).

Format (JSON; YAML ako je pyyaml dostupan):
{
  "name": "ime", "version": "1",
  "params": {"p": {"type": "string|integer|number|boolean",
                   "required": true, "default": ...}},
  "steps": [
    {"id": "s1", "tool": "run|fs_write|fs_read|http_get",
     "args": {...}, "verify": {"exit": 0} ili {"contains": "..."}}
  ]
}

Sigurnost:
- run: argv lista, shell=False, allowlist komandi
  (python3/pytest/echo/cat/ls/grep/df/date).
- fs_write/fs_read: samo /tmp/gama_work (bez path traversal i symlink bijega).
- http_get: samo https i samo javni hostovi (ne interni/rezervisani IP-ovi).
- timeout po koraku, stop na prvoj gresci, tajne se ne ispisuju.

Javni API: load_recipes(dir) -> {name: recipe}, run(name|recipe, params,
dry_run=False, timeout=None) -> rezultat, tool_recipe(args) za harness dispatch.

Timeouti:
- step["timeout"]: sekunde po koraku (default 60, min 1, max 300).
- recipe["timeout"]: ukupno za recept (default 300, min 1, max 900);
  run(timeout=...) ga moze nadjacati.
"""
from __future__ import annotations

import contextlib
import hashlib
import ipaddress
import json
import os
import re
import shlex
import shutil
import signal
import socket
import ssl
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
ALLOWED_TOOLS = {"run", "fs_write", "fs_read", "http_get"}
MAX_TIMEOUT = 600
STEP_TIMEOUT_DEFAULT = 60
STEP_TIMEOUT_MAX = 300
RECIPE_TIMEOUT_DEFAULT = 300
RECIPE_TIMEOUT_MAX = 900
MAX_OUT = 20000
MAX_HTTP_BYTES = 1024 * 1024

LAST_LOAD_ERRORS = []


class RecipeError(Exception):
    """Greska u receptu, parametrima, sigurnosti ili verifikaciji."""


class StepTimeout(RecipeError):
    """Korak (ili recept) je prekoracio dozvoljeno vrijeme; proces je ubijen."""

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
    """Pokreni argv bez shell-a; na timeout ubij cijelu process grupu."""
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
    return os.path.join(real_parent, name)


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
    return base in ALLOWED_COMMANDS or base.startswith("python3")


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
    if not os.path.isabs(exe):
        exe = shutil.which(base)
        if not exe:
            raise RecipeError("run: komanda nije nadjena: %s" % argv[0])
        if not _allowed_command(os.path.basename(exe)):
            raise RecipeError("run: komanda nije dozvoljena: %s" % exe)
    argv = [exe, *argv[1:]]
    cwd = _safe_cwd(args.get("cwd") or WORK_DIR)
    tmo = _clamp_timeout(args.get("timeout", timeout))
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
    with open(real, "w", encoding="utf-8") as fh:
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
    if not os.path.isfile(real):
        raise RecipeError("fs_read: fajl ne postoji: %s" % path)
    with open(real, encoding="utf-8", errors="replace") as fh:
        text = fh.read(MAX_OUT)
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
        with urllib.request.urlopen(
                req, timeout=tmo, context=ssl.create_default_context()) as resp:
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


def _run_recipe(recipe, params=None, dry_run=False, timeout=None):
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
                out["err"] = "recipe timeout posle %ss" % _fmt_secs(recipe_limit)
                out["ms"] = int((time.monotonic() - started) * 1000)
                return out
            step_limit = _clamp_step_timeout(step.get("timeout"))
            effective = min(step_limit, remaining)
            recipe_limited = remaining < step_limit
            try:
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
                out["err"] = "korak '%s' nije prosao verifikaciju" % step_id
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


def load_recipes(directory=None):
    """Ucitaj sve recepte iz foldera. Vrati {name: recipe}; greske u LAST_LOAD_ERRORS."""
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
    """Pokreni recept po imenu (ili direktno dict recepta)."""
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
    """Harness dispatch: action=list|run. Radi i sa 'dir' za drugi folder."""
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
    if action != "run":
        return {"ok": False, "err": "action mora biti run|list"}
    name = payload.get("name")
    params = payload.get("params") or {}
    dry_run = bool(payload.get("dry_run"))
    timeout = payload.get("timeout")
    if directory:
        recipes = load_recipes(directory)
        if name not in recipes:
            return {"ok": False, "err": "recept ne postoji: %s" % name}
        return _run_recipe(recipes[name], params, dry_run=dry_run, timeout=timeout)
    return run(name, params, dry_run=dry_run, timeout=timeout)


__all__ = ["VERSION", "RecipeError", "load_recipes", "run", "tool_recipe"]
