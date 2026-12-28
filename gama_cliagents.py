# -*- coding: utf-8 -*-
"""GAMA CLI agents: launching external CLI agents as subprocesses (without shell=True).

Security:
- argv list, prompt is a separate argument (no shell interpretation)
- env = safe minimum + env_allow per agent; never GAMA_* secrets
- cwd restricted to allowed roots (realpath)
- timeout -> killpg(SIGKILL)
- output cap 100k"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

OUT_CAP = 100_000
DEFAULT_TIMEOUT = 90
ALLOWED_CWD_ROOTS = ("/tmp", "~", "/opt", "/home", "/workspace")
_BASE_ENV_KEYS = ("PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TERM",
                  "TMPDIR", "TEMP", "TMP")
_DENY_SUB = ("GAMA_", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")

DI_BASE = "https://api.deepinfra.com/v1/openai"
DI_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash"


PROVIDERS = {
    "deepinfra": {"base": DI_BASE, "key": "@DEEPINFRA_API_KEY", "model": DI_MODEL},
    "deepseek": {"base": "https://api.deepseek.com/v1", "key": "@DEEPSEEK_API_KEY",
                 "model": "deepseek-flash"},
    "openrouter": {"base": "https://openrouter.ai/api/v1",
                   "key": "@file:~/.gamacode/~/.gamacode/secrets/openrouter.key",
                   "model": "deepseek/deepseek-v4.1-flash-1017"},
}


try:
    _or_cands = (os.path.expanduser("~/.config/opencode/secrets/openrouter.key"),
                 "~/.gamacode/~/.gamacode/secrets/openrouter.key")
    for _orc in _or_cands:
        if os.path.isfile(_orc):
            PROVIDERS["openrouter"]["key"] = "@file:" + _orc
            break
except Exception:
    pass

REGISTRY = {
    "opencode": {"argv": ["opencode", "run"], "model_flag": "-m", "env_allow": ("OPENCODE_CONFIG", "DEEPINFRA_API_KEY", "OPENCODE_API_KEY")},
    "claude": {"argv": ["claude", "-p"], "model_flag": "--model", "env_allow": ()},
    # GEMINI_OAUTH_V1: bez GEMINI_API_KEY -> gemini koristi Google OAuth (~/.gemini/google_accounts.json),
    # jer free-tier API key konstantno vraca 429 (vidi RATE_LIMIT_RETRY_V1)
    "gemini": {"argv": ["gemini", "--skip-trust", "-p"], "model_flag": "-m", "env_allow": ()},
    "qwen": {"argv": ["qwen", "-p"], "model_flag": "-m",
             "env_allow": ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "DASHSCOPE_API_KEY"),
             "env_set": {"OPENAI_API_KEY": "@DEEPINFRA_API_KEY", "OPENAI_BASE_URL": DI_BASE, "OPENAI_MODEL": DI_MODEL}},
    "codex": {"argv": ["codex", "exec", "--skip-git-repo-check"], "model_flag": "--model",
              "env_allow": ("OPENAI_API_KEY", "OPENAI_BASE_URL", "DEEPINFRA_API_KEY"),
              "env_set": {"OPENAI_API_KEY": "@DEEPINFRA_API_KEY", "OPENAI_BASE_URL": DI_BASE}},
    "kilo": {"argv": ["kilo", "run"], "model_flag": "-m",
             "env_allow": ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "DEEPINFRA_API_KEY"),
             "env_set": {"OPENAI_API_KEY": "@DEEPINFRA_API_KEY", "OPENAI_BASE_URL": DI_BASE, "OPENAI_MODEL": DI_MODEL}},
    "goose": {"argv": ["goose", "run", "-t"], "model_flag": None,
              "env_allow": ("OPENAI_API_KEY", "OPENAI_HOST", "GOOSE_PROVIDER", "GOOSE_MODEL"),
              "env_set": {"OPENAI_API_KEY": "@DEEPINFRA_API_KEY", "OPENAI_HOST": DI_BASE,
                          "GOOSE_PROVIDER": "openai", "GOOSE_MODEL": DI_MODEL}},
    "crush": {"argv": ["crush", "run"], "model_flag": "--model",
              "env_allow": ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL"),
              "env_set": {"OPENAI_API_KEY": "@DEEPINFRA_API_KEY", "OPENAI_BASE_URL": DI_BASE, "OPENAI_MODEL": DI_MODEL}},
    "pi": {"argv": ["pi", "-p"], "model_flag": "--model",
           "env_allow": ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL"),
           "env_set": {"OPENAI_API_KEY": "@DEEPINFRA_API_KEY", "OPENAI_BASE_URL": DI_BASE, "OPENAI_MODEL": DI_MODEL}},
    "agy": {"argv": ["agy", "--print"], "model_flag": "--model", "env_allow": ()},
    # without reliable headless mode (TUI / profile-based) — intentionally not in the registry:
    # dsh (profile app), grok (TUI), openhands (interactive)
}

_VER_CACHE = {}


_ENV_FILES = ("/etc/gama-harness.env", "/etc/deepinfra.env",
             "~/.gamacode/.gamacode_keys.env", "/var/lib/gama/shared/.gamacode_keys.env",
             os.path.join(os.path.expanduser("~"), ".gamacode_keys.env"))


def _env_file_get(key):
    """ENVFILE_ALLOWLIST_V1: only for explicitly allowed keys."""
    try:
        for fp in _ENV_FILES:
            if not os.path.isfile(fp):
                continue
            for ln in open(fp, encoding="utf-8", errors="ignore"):
                if ln.startswith(key + "="):
                    return ln.split("=", 1)[1].strip().strip('"').strip("'")
    except Exception:
        pass
    try:
        if key in ("DEEPSEEK_API_KEY", "DEEPINFRA_API_KEY"):
            _pj = os.path.join(os.path.dirname(os.path.abspath(__file__)), "providers.json")
            if os.path.isfile(_pj):
                _names = ("deepseek-pro", "deepseek") if key == "DEEPSEEK_API_KEY" else ("deepinfra",)
                for _ent in json.load(open(_pj, encoding="utf-8")):
                    if str(_ent.get("name") or "") in _names and _ent.get("key"):
                        return str(_ent.get("key"))
    except Exception:
        pass
    return ""


def _base_env(env_allow=(), env_set=None):
    out = {}
    for k in _BASE_ENV_KEYS:
        if k in os.environ:
            out[k] = os.environ[k]
    out.setdefault("PATH", os.defpath)
    out.setdefault("HOME", os.path.expanduser("~") or "~")
    for k in env_allow or ():
        v = os.environ.get(k) or _env_file_get(k)
        if v:
            out[k] = v
    for k, v in (env_set or {}).items():
        if isinstance(v, str) and v.startswith("@file:"):
            try:
                v = open(v[6:], encoding="utf-8").read().strip()
            except Exception:
                v = ""
        elif isinstance(v, str) and v.startswith("@"):
            v = os.environ.get(v[1:]) or _env_file_get(v[1:])
        if v:
            out[str(k)] = str(v)
    return {k: v for k, v in out.items()
            if not any(d in str(k).upper() for d in _DENY_SUB)
            or k in (env_allow or ())}


def _safe_cwd(cwd):
    if not cwd:
        return None
    try:
        rp = os.path.realpath(str(cwd))
    except Exception:
        return None
    if not os.path.isdir(rp):
        return None
    if not any(rp == r or rp.startswith(r + os.sep) for r in ALLOWED_CWD_ROOTS):
        return None
    return rp


def _cap(text):
    s = text or ""
    if len(s) > OUT_CAP:
        return s[:OUT_CAP] + "\n... [TRUNCATED %d chars]" % (len(s) - OUT_CAP), True
    return s, False


def list_agents(force=False):
    now = time.time()
    out = []
    for name, spec in REGISTRY.items():
        binp = spec["argv"][0]
        path = shutil.which(binp)
        ver = ""
        if path:
            c = _VER_CACHE.get(name)
            if force or not c or (now - c[0]) > 300:
                ver = ""
                try:
                    p = subprocess.run([path, "--version"], capture_output=True,
                                       text=True, timeout=6,
                                       env=_base_env(spec.get("env_allow"), spec.get("env_set")))
                    ver = ((p.stdout or "") + (p.stderr or "")).strip().splitlines()[0][:80]
                except Exception:
                    ver = ""
                _VER_CACHE[name] = (now, ver)
            else:
                ver = c[1]
        out.append({"name": name, "available": bool(path), "path": path or "",
                    "version": ver})
    return out


def _ratelimited(err):
    """RATE_LIMIT_RETRY_V1: detect 429 / rate-limit errors from CLI agents."""
    s = str(err or "").lower()
    return ("429" in s) or ("rate limit" in s) or ("rate-limit" in s) \
        or ("too many requests" in s)


def _retry_after(err, default=20.0):
    """RATE_LIMIT_RETRY_V1: parse 'retry in Ns' / 'retry after Ns' hint (capped)."""
    m = re.search(r"retry[^0-9]{0,12}(\d+(?:\.\d+)?)\s*s", str(err or ""), re.I)
    w = float(m.group(1)) if m else default
    return max(1.0, min(75.0, w))


def run(agent, prompt, model=None, timeout=None, cwd=None, provider=None, _no_retry=False):
    """Run the CLI agent. Returns {ok, rc, out, err, ms, agent, truncated}."""
    t0 = time.time()
    name = str(agent or "").strip().lower()
    spec = REGISTRY.get(name)
    if not spec:
        return {"ok": False, "rc": -1, "out": "", "err": "nepoznat agent: %s" % (name or "(prazno)"),
                "ms": 0, "agent": name, "truncated": False}
    if cwd:
        _cw_pre = _safe_cwd(cwd)
        if not _cw_pre:
            return {"ok": False, "rc": -1, "out": "",
                    "err": "cwd nije dozvoljen ili ne postoji: %s" % str(cwd)[:120],
                    "ms": 0, "agent": name, "truncated": False}
    exe = shutil.which(spec["argv"][0])
    if not exe:
        return {"ok": False, "rc": -1, "out": "", "err": "binarij nije instaliran: %s" % spec["argv"][0],
                "ms": 0, "agent": name, "truncated": False}
    ptext = str(prompt or "")
    if not ptext.strip():
        return {"ok": False, "rc": -1, "out": "", "err": "prazan prompt",
                "ms": 0, "agent": name, "truncated": False}
    if ptext.startswith("-"):
        # ARG_INJECTION_GUARD_V1: prevent the prompt from being interpreted as a flag
        ptext = "\n" + ptext
    _env_set = dict(spec.get("env_set") or {})
    _prov = str(provider or "").strip().lower()
    if _prov:
        _pd = PROVIDERS.get(_prov)
        if not _pd:
            return {"ok": False, "rc": -1, "out": "", "err": "nepoznat provider: %s" % _prov,
                    "ms": 0, "agent": name, "truncated": False}
        if "OPENAI_BASE_URL" in _env_set or _prov in ("deepinfra", "deepseek"):
            _env_set["OPENAI_BASE_URL"] = _pd["base"]
            _env_set["OPENAI_API_KEY"] = _pd["key"]
            _env_set["OPENAI_MODEL"] = _pd["model"]
        if not model:
            model = _pd["model"]
    argv = [exe] + list(spec["argv"][1:])
    if model and spec.get("model_flag"):
        argv += [spec["model_flag"], str(model)]
    argv.append(ptext)
    tmo = float(timeout or spec.get("timeout") or DEFAULT_TIMEOUT)
    tmo = max(5.0, min(600.0, tmo))
    workdir = _safe_cwd(cwd)
    if cwd and not workdir:
        return {"ok": False, "rc": -1, "out": "", "err": "cwd nije dozvoljen ili ne postoji: %s" % str(cwd)[:120],
                "ms": 0, "agent": name, "truncated": False}
    try:
        proc = subprocess.Popen(argv, cwd=workdir, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, env=_base_env(spec.get("env_allow"), _env_set),
                                start_new_session=True)
    except Exception as e:
        return {"ok": False, "rc": -1, "out": "", "err": "spawn: %s" % str(e)[:200],
                "ms": int((time.time() - t0) * 1000), "agent": name, "truncated": False}
    try:
        out, err = proc.communicate(timeout=tmo)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        try:
            out, err = proc.communicate(timeout=5)
        except Exception:
            out, err = "", ""
        out, tr = _cap(out)
        return {"ok": False, "rc": -1, "out": out,
                "err": "timeout posle %ss" % int(tmo), "ms": int((time.time() - t0) * 1000),
                "agent": name, "truncated": tr}
    out, tr1 = _cap(out)
    err, tr2 = _cap(err)
    _res = {"ok": rc == 0, "rc": rc, "out": out, "err": err,
            "ms": int((time.time() - t0) * 1000), "agent": name,
            "truncated": bool(tr1 or tr2)}
    # RATE_LIMIT_RETRY_V1: 429/rate-limit (npr. gemini free tier) -> sacekaj retry-after i ponovi jednom
    if (not _res["ok"]) and (not _no_retry) and _ratelimited(err):
        _w = _retry_after(err)
        if _w <= 80:
            time.sleep(_w)
            return run(agent, prompt, model=model, timeout=timeout,
                       cwd=cwd, provider=provider, _no_retry=True)
    return _res


CHAIN_DEFAULT = ("deepinfra", "openrouter", "deepseek")
CHAIN_RETRY_MARKERS = ("402", "401", "auth", "api key", "unauthorized",
                       "insufficient", "quota", "timeout",
                       "429", "rate limit", "too many requests")


def _retryable(err):
    """CHAIN_RETRY_V1: only auth/balance/timeout errors go to the next provider."""
    s = str(err or "").lower()
    return any(m in s for m in CHAIN_RETRY_MARKERS)


def run_chain(agent, prompt, providers=None, model=None, timeout=None, cwd=None):
    """Pokusaj provajdere redom. Vraca rezultat + provider_used + attempts."""
    plist = list(providers) if providers else list(CHAIN_DEFAULT)
    plist = [str(p).strip().lower() for p in plist if str(p).strip()]
    if not plist:
        return {"ok": False, "rc": -1, "out": "", "err": "prazna lista provajdera",
                "ms": 0, "agent": str(agent or "").strip().lower(),
                "truncated": False, "attempts": []}
    tmo = timeout
    t_all = time.time()
    attempts = []
    last = None
    for p in plist:
        t0 = time.time()
        r = run(agent, prompt, model=model, timeout=tmo, cwd=cwd, provider=p)
        ms = r.get("ms")
        if ms is None:
            ms = int((time.time() - t0) * 1000)
        attempts.append({"provider": p, "ok": bool(r.get("ok")),
                         "ms": ms, "err": str(r.get("err") or "")[:300]})
        last = r
        if r.get("ok"):
            r["provider_used"] = p
            r["attempts"] = attempts
            return r
        if not _retryable(r.get("err")):
            r["provider_used"] = p
            r["attempts"] = attempts
            return r
    out = dict(last or {})
    out.update({"ok": False, "rc": -1, "out": (last or {}).get("out", ""),
                "err": "svi provajderi pali", "ms": int((time.time() - t_all) * 1000),
                "agent": str(agent or "").strip().lower(), "truncated": False,
                "attempts": attempts})
    return out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("usage: gama_cliagents.py list|run <agent> <prompt> | run-chain <agent> <prompt> "
              "[--providers a,b] [--model M] [--timeout S] [--cwd D] [--json]")
        return 2
    cmd = argv.pop(0)
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if cmd == "list":
        res = {"ok": True, "agents": list_agents()}
    elif cmd == "run":
        if len(argv) < 2:
            print("run zahtijeva <agent> <prompt>")
            return 2
        agent, prompt = argv[0], argv[1]
        model = timeout = cwd = None
        rest = argv[2:]
        i = 0
        while i < len(rest):
            if rest[i] == "--model" and i + 1 < len(rest):
                model = rest[i + 1]; i += 2
            elif rest[i] == "--timeout" and i + 1 < len(rest):
                timeout = rest[i + 1]; i += 2
            elif rest[i] == "--cwd" and i + 1 < len(rest):
                cwd = rest[i + 1]; i += 2
            else:
                i += 1
        res = run(agent, prompt, model=model, timeout=timeout, cwd=cwd)
    elif cmd == "run-chain":
        if len(argv) < 2:
            print("run-chain zahtijeva <agent> <prompt>")
            return 2
        agent, prompt = argv[0], argv[1]
        model = timeout = cwd = providers = None
        rest = argv[2:]
        i = 0
        while i < len(rest):
            if rest[i] == "--model" and i + 1 < len(rest):
                model = rest[i + 1]; i += 2
            elif rest[i] == "--timeout" and i + 1 < len(rest):
                timeout = rest[i + 1]; i += 2
            elif rest[i] == "--cwd" and i + 1 < len(rest):
                cwd = rest[i + 1]; i += 2
            elif rest[i] == "--providers" and i + 1 < len(rest):
                providers = [x for x in rest[i + 1].split(",") if x.strip()]; i += 2
            else:
                i += 1
        res = run_chain(agent, prompt, providers=providers, model=model,
                        timeout=timeout, cwd=cwd)
    else:
        print("nepoznata komanda: %s" % cmd)
        return 2
    if as_json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
