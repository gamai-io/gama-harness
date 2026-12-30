"""Headless CLI brain wrappers (dsh/codex/openhands + generic _cli_sister); live harness context resolved at call time."""


def tool_dsh(harness, prompt, timeout=180):
    """Run the official DeepSeek Harness CLI (dsh headless) — one-off task."""
    h = harness
    DATA_DIR = h.DATA_DIR
    json = h.json
    os = h.os
    import subprocess
    try:
        p = str(prompt)[:6000]
        env = dict(os.environ)
        try:
            _provs = json.load(open(os.path.join(DATA_DIR, "providers.json"), encoding="utf-8"))
            _ds = next((x for x in _provs if x.get("name") == "deepseek"), {})
            if _ds.get("key"):
                env["DEEPSEEK_API_KEY"] = _ds.get("key")
        except Exception:
            pass
        r = subprocess.run(["dsh", "headless", p], cwd=os.path.expanduser("~"), stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=timeout, env=env)
        out = (r.stdout or "").strip()
        return {"ok": bool(out), "engine": "dsh", "out": out[-8000:], "err": (r.stderr or "")[:300]}
    except Exception as e:
        return {"ok": False, "err": "dsh: %s" % str(e)[:200]}


def cli_sister(harness, name, prompt, timeout=900):
    """Generic call to new CLI brains (headless), backend = our deepseek (OpenAI-compat) where needed."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _cwd_effective = h._cwd_effective
    json = h.json
    os = h.os
    import subprocess
    if name == "kilo":
        timeout = min(timeout, 60)
    p = str(prompt)[:6000]
    env = dict(os.environ)
    if name == "crush":  # crush uses its own config -> clean env so service env doesn't interfere
        env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG", "TERM") if k in os.environ}
    if name in ("qwen", "kilo", "goose", "pi"):
        try:
            _provs = json.load(open(os.path.join(DATA_DIR, "providers.json"), encoding="utf-8-sig"))
            ds = next((x for x in _provs if x.get("name") == "deepseek"), {})
            if ds.get("key"):
                env["OPENAI_API_KEY"] = ds.get("key")
                env["OPENAI_BASE_URL"] = "https://api.deepseek.com/v1"
                env["DEEPSEEK_API_KEY"] = ds.get("key")
                if name == "goose":
                    env["GOOSE_PROVIDER"] = "openai"
                    env["GOOSE_MODEL"] = "deepseek-flash"
                    env["OPENAI_HOST"] = "https://api.deepseek.com"
        except Exception:
            pass
    if name == "gemini":
        try:
            _provs = json.load(open(os.path.join(DATA_DIR, "providers.json"), encoding="utf-8-sig"))
            _gk = next((x.get("key") for x in _provs if x.get("name") == "gemini"), "")
            if _gk:
                env["GEMINI_API_KEY"] = _gk
        except Exception:
            pass
    if name == "antigravity":
        # ANTIGRAVITY_FAST_V1 (22.12.2026): agy headless with --no-server and explicit model
        # (without this, hang >80s); ~8-11s response.
        import subprocess as _spa
        _amodel = str(os.environ.get("GAMA_AGY_MODEL", "gemini-4-hydrogen-low") or "gemini-4-hydrogen-low")
        _apto = max(10, min(int(timeout or 60) - 5, 90))
        _aargv = ["agy", "-p", p, "--mode", "plan", "--no-server", "--disable-slash-commands",
                  "--print-timeout", "%ds" % _apto, "--model", _amodel]
        try:
            _ar = _spa.run(_aargv, cwd="/tmp", stdin=_spa.DEVNULL, capture_output=True,
                           text=True, timeout=max(15, int(timeout or 60)), env=env)
            _aout = (_ar.stdout or "").strip()
            return {"ok": bool(_aout), "engine": "antigravity", "out": _aout[-8000:],
                    "err": (_ar.stderr or "")[:300]}
        except Exception as _ae:
            return {"ok": False, "engine": "antigravity", "err": "antigravity: %s" % str(_ae)[:200]}
    CMDS = {
        "gemini": (["gemini", "-m", "gemini-3.8-flash", "-p"], False, {"GEMINI_CLI_TRUST_WORKSPACE": "true"}),
        "qwen": (["qwen", "--safe-mode", "--auth-type", "openai", "-m", "deepseek-flash", "-p"], False, {}),
        "kilo": (["kilo", "run", "--model", "deepseek/deepseek-flash"], False, {}),
        "crush": (["crush", "run", "--quiet"], False, {}),
        "goose": (["goose", "run", "--quiet", "--no-session", "-t"], False, {}),
        "grok": (["grok", "--output-format", "json", "--yolo", "-p"], False, {}),
        "gemini-vertex": (["vertex-gen"], False, {}),
        "vertex-gen": (["vertex-gen"], False, {}),
        "pi": (["pi", "-p", "--no-context-files", "--no-skills", "--no-prompt-templates"], True, {}),
    }
    if name not in CMDS:
        return {"ok": False, "err": "unknown cli brain: %s" % name}
    argv, use_stdin, extra = CMDS[name]
    env.update(extra)
    full = argv if use_stdin else argv + [p]
    try:
        _cwd_s = os.path.expanduser("~")
        try:
            _cwd_s = _cwd_effective() or _cwd_s
        except Exception:
            pass
        r = subprocess.run(full, cwd=_cwd_s,
                           input=(p if use_stdin else None),
                           stdin=(None if use_stdin else subprocess.DEVNULL),
                           capture_output=True, text=True, timeout=timeout, env=env)
        out = (r.stdout or "").strip()
        if name == "grok" and out:
            try:
                _d = json.loads(out)
                out = str(_d.get("text") or "").strip() or out
            except Exception:
                pass
        _rc = int(r.returncode or 0)
        _ok = bool(out) and _rc == 0
        return {"ok": _ok, "rc": _rc, "engine": name, "out": out[-8000:], "err": (r.stderr or "")[:300]}
    except Exception as e:
        return {"ok": False, "err": "%s: %s" % (name, str(e)[:200])}


def tool_codex(harness, prompt, timeout=180, dir=None):
    """KO: Codex CLI agent (Codex exec). V2: prompt via STDIN + --json (parser takes the last agent_message),
    working dir GAMA_CODEX_DIR (default workspace/codex_work) so it does not scan ~; fallback to plain output."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _re = h._re
    json = h.json
    os = h.os
    import subprocess
    p = str(prompt or "").strip()[:6000]
    if not p:
        return {"ok": False, "err": "empty prompt"}
    try:
        timeout = max(5, min(int(timeout or 150), int(os.environ.get("GAMA_CODEX_TMO", "150") or 150)))
    except Exception:
        timeout = 55
    wd = dir or os.environ.get("GAMA_CODEX_DIR") or os.environ.get("SISTER_DIR") or "workspace/codex_work"
    try:
        os.makedirs(wd, exist_ok=True)
    except Exception:
        wd = "~"
    # -> without 2000 skills/MCP/hooks, ~6s instead of 20-35s; model gpt-6-astra (ChatGPT auth).
    _chome = str(os.environ.get("GAMA_CODEX_HOME", "workspace/.codex-sister"))
    _auth_main = os.path.join(os.path.expanduser("~"), ".codex", "auth.json")
    _auth_before = ""
    try:
        import hashlib as _hl
        os.makedirs(_chome, mode=0o700, exist_ok=True)
        if os.path.exists(_auth_main):
            _araw = open(_auth_main, "rb").read()
            _auth_before = _hl.sha256(_araw).hexdigest()
            _adst = os.path.join(_chome, "auth.json")
            with open(_adst, "wb") as _af:
                _af.write(_araw)
            os.chmod(_adst, 0o600)
    except Exception:
        _auth_before = ""
    _cenv = dict(os.environ)
    _cenv["CODEX_HOME"] = _chome
    _cmodel = str(os.environ.get("GAMA_CODEX_MODEL", "gpt-5.6-luna") or "gpt-5.6-luna")
    _csandbox = str(os.environ.get("GAMA_CODEX_SANDBOX", "danger-full-access"))
    _cargv = ["codex", "exec", "--json", "--skip-git-repo-check", "--ephemeral",
              "--ignore-user-config", "--ignore-rules", "-C", wd, "-s", _csandbox,
              "-m", _cmodel, "-c", 'model_provider="openai"', "-"]
    def _codex_auth_restore():
        try:
            import hashlib as _hl2
            _sfile = os.path.join(_chome, "auth.json")
            if not (_auth_before and os.path.exists(_auth_main) and os.path.exists(_sfile)):
                return
            _mraw = open(_auth_main, "rb").read()
            if _hl2.sha256(_mraw).hexdigest() != _auth_before:
                return
            _sraw = open(_sfile, "rb").read()
            if _hl2.sha256(_sraw).hexdigest() != _auth_before:
                try:
                    open(_auth_main + ".bak_sister_sync", "wb").write(_mraw)
                except Exception:
                    pass
                with open(_auth_main, "wb") as _mf:
                    _mf.write(_sraw)
            os.chmod(_auth_main, 0o600)
        except Exception:
            pass
    try:
        r = subprocess.run(_cargv, input=p, stdin=None, capture_output=True, text=True,
                           timeout=timeout, cwd=wd, env=_cenv)
        _codex_auth_restore()
        raw = (r.stdout or "")
        txt = ""
        for ln in raw.splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if not isinstance(d, dict):
                continue
            cand = ""
            it = d.get("item")
            if isinstance(it, dict):
                cand = it.get("text") or ""
            mg = d.get("msg")
            if isinstance(mg, dict):
                cand = mg.get("text") or cand
            if not cand:
                cand = d.get("text") or ""
            if not cand:
                m = d.get("message")
                if isinstance(m, dict) and isinstance(m.get("content"), str):
                    cand = m.get("content")
            if isinstance(cand, str) and cand.strip():
                txt = cand.strip()
        out = txt or _re.sub(r"\x1b\[[0-9;]*m", "", raw).strip()
        _low = ((out or "") + " " + (r.stderr or "")).lower()
        if "429" in _low or "too many requests" in _low or "rate limit" in _low:
            return {"ok": False, "engine": "codex", "out": "", "err": "codex_rate_limited: " + (out or r.stderr or "")[:180]}
        if any(_k in _low for _k in ("code mode is unavailable", "401 unauthorized", "missing bearer", "not logged in",
                                     "remote end closed connection", "connection closed", "stream disconnected",
                                     "connection reset", "error sending request")):
            return {"ok": False, "engine": "codex", "out": "", "err": "codex_unavailable: " + (out or r.stderr or "")[:180]}
        if (r.returncode or 0) != 0:
            return {"ok": False, "rc": int(r.returncode or 0), "engine": "codex", "out": "",
                    "err": "codex_exit_%s: %s" % (r.returncode, ((r.stderr or "") or (txt or out or ""))[:180])}
        return {"ok": bool(out), "rc": 0, "engine": "codex", "out": out[-8000:],
                "via": "codex-exec-json" if txt else "codex-exec", "err": (r.stderr or "")[:300]}
    except subprocess.TimeoutExpired:
        return {"ok": False, "engine": "codex", "out": "", "err": "codex_timeout_%ss" % timeout}
    except Exception as e:
        _es = str(e)[:120].lower()
        if "timeout" in _es or "timed out" in _es:
            return {"ok": False, "engine": "codex", "out": "", "err": "codex_timeout_%ss" % timeout}
        try:
            r2 = subprocess.run(_cargv[:-1] + [p], cwd=wd, env=_cenv,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=min(timeout, 30))
            out = (r2.stdout or "").strip()
            if (r2.returncode or 0) != 0:
                return {"ok": False, "rc": int(r2.returncode or 0), "engine": "codex", "out": "", "err": "codex_unavailable: " + (r2.stderr or str(e))[:180]}
            return {"ok": bool(out), "rc": 0, "engine": "codex", "out": out[-8000:], "via": "codex-fallback", "err": (r2.stderr or "")[:300]}
        except Exception as e2:
            return {"ok": False, "err": "codex: %s / %s" % (str(e)[:100], str(e2)[:100])}


def tool_openhands(harness, prompt, timeout=300, dir=None, background=False):
    """OpenHands agent (DeepSeek via env override). WORKS in a separate dir (GAMA_OH_DIR) so it does not scan ~.
    background=True -> return immediately (ack), works in the background, at the end file out/openhands_<ts>.md + notify
    (OpenHands CLI 1.16 is inherently heavy ~40-75s; do not block chat)."""
    h = harness
    DATA_DIR = h.DATA_DIR
    emit_gama = h.emit_gama
    exec_tool = h.exec_tool
    json = h.json
    log = h.log
    os = h.os
    threading = h.threading
    time = h.time
    import subprocess
    import re as _re2
    p = str(prompt or "").strip()[:6000]
    if not p:
        return {"ok": False, "err": "no prompt"}
    wd = dir or os.environ.get("GAMA_OH_DIR", "workspace/oh_work")
    try:
        os.makedirs(wd, exist_ok=True)
    except Exception:
        wd = "~"
    env = dict(os.environ)
    env["OPENHANDS_SUPPRESS_BANNER"] = "1"
    env["TTY_INTERACTIVE"] = "1"
    try:
        _provs = json.load(open(os.path.join(DATA_DIR, "providers.json"), encoding="utf-8"))
        _ds = next((x for x in _provs if x.get("name") == "deepseek"), {})
        if _ds.get("key"):
            env.setdefault("LLM_MODEL", _ds.get("model") or "deepseek-flash")
            env["LLM_API_KEY"] = _ds.get("key")
            env["LLM_BASE_URL"] = _ds.get("base") or "https://api.deepseek.com/v1"
    except Exception:
        pass
    _cmd = ["openhands", "-t", p, "--headless", "--always-approve", "--override-with-envs"]

    def _clean(_o):
        _o = _re2.sub(r"\x1b\[[0-9;]*m", "", _o or "")
        return "\n".join(ln for ln in _o.splitlines()
                         if ln.strip() and "Rich detected" not in ln and "TTY_" not in ln
                         and "Goodbye" not in ln and "Conversation ID" not in ln and "resume" not in ln)

    if background:
        def _bg():
            try:
                r = subprocess.run(_cmd, cwd=wd, stdin=subprocess.DEVNULL, capture_output=True,
                                   text=True, timeout=timeout, env=env)
                out = _clean(r.stdout)
                try:
                    os.makedirs(os.path.join(DATA_DIR, "out"), exist_ok=True)
                    _fp = os.path.join(DATA_DIR, "out", "openhands_%d.md" % int(time.time()))
                    open(_fp, "w", encoding="utf-8").write("# OpenHands: %s\n\n%s\n" % (p[:200], out or "(prazno)"))
                except Exception:
                    _fp = ""
                try:
                    exec_tool("notify", {"text": "🤝 OpenHands gotov: %s\n\n%s" % (p[:80], (out or "")[:600])})
                except Exception:
                    pass
                try:
                    emit_gama("✅ openhands gotov: %s" % p[:60])
                except Exception:
                    pass
                log("OPENHANDS_BG done: %s" % p[:60])
            except Exception as _e2:
                log("openhands bg greska: %s" % str(_e2)[:150], "error")
        threading.Thread(target=_bg, daemon=True).start()
        return {"ok": True, "background": True, "engine": "openhands",
                "say": "🤝 OpenHands is running in the background (~40-75s). I will report the result (notification + file `out/openhands_*.md`)."}
    try:
        r = subprocess.run(_cmd, cwd=wd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=env)
        blob = (r.stdout or "") + (r.stderr or "")
        if "requires existing settings" in blob or "Missing required environment variable" in blob:
            return {"ok": False, "engine": "openhands", "err": "openhands config: %s" % blob[-200:]}
        out = _clean(r.stdout)
        return {"ok": bool(out), "engine": "openhands", "out": out[-4000:], "err": (r.stderr or "")[:200]}
    except Exception as e:
        return {"ok": False, "err": "openhands: %s" % str(e)[:200]}


