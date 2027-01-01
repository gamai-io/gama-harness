"""Extracted from gama_harness (gama_opencode_tool); live harness context resolved at call time."""


def opencode_exe(harness, ):
    h = harness
    os = h.os
    import shutil as _sh
    for _c in (_sh.which("opencode"), os.path.expanduser("~/.opencode/bin/opencode"), "/usr/local/bin/opencode"):
        if _c and os.path.isfile(_c):
            return _c
    return ""


def opencode_safe_env(harness, ):
    """Subprocess env for OpenCode: keep provider/CLI config, drop GAMA secrets and generic tokens."""
    h = harness
    os = h.os
    try:
        _env = dict(os.environ)
        for _k in list(_env.keys()):
            _ku = str(_k).upper()
            if _ku.startswith("GAMA_") or any(_x in _ku for _x in ("TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")):
                if _k not in ("OPENCODE_API_KEY", "OPENCODE_ZEN_KEY", "OPENCODE_GO_KEY"):
                    _env.pop(_k, None)
        return _env
    except Exception:
        return None


def opencode_parse_json_output(harness, out):
    """Tolerant parser for `opencode run --format json` NDJSON lines."""
    h = harness
    json = h.json
    texts = []
    session_id = ""
    cost = None
    tokens = None
    errors = []
    for ln in str(out or "").splitlines():
        ln = ln.strip()
        if not ln or not ln.startswith("{"):
            continue
        try:
            o = json.loads(ln)
        except Exception:
            continue
        if not isinstance(o, dict):
            continue
        t = str(o.get("type") or "")
        part = o.get("part") if isinstance(o.get("part"), dict) else {}
        for _k in ("sessionID", "session_id", "session"):
            if o.get(_k):
                session_id = str(o.get(_k)); break
        if not session_id and part.get("sessionID"):
            session_id = str(part.get("sessionID"))
        if t == "text":
            txt = o.get("text") or part.get("text")
            if txt:
                texts.append(str(txt))
        elif t == "error":
            errors.append(str(o.get("error") or o.get("message") or part)[:300])
        elif t == "step_finish":
            if part.get("cost") is not None:
                cost = part.get("cost")
            if part.get("tokens") is not None:
                tokens = part.get("tokens")
    say = "".join(texts).strip()
    return {"text": say, "session_id": session_id, "cost": cost, "tokens": tokens, "errors": errors}


def tool_opencode_free(harness, q, model="mimo-v2.6-flash-free", timeout=90):
    """OPENCODE_FREE_V1: free opencode Zen model (WORKS ONLY via opencode CLI; direct API = 403)."""
    h = harness
    _opencode_exe = h._opencode_exe
    _opencode_parse_json_output = h._opencode_parse_json_output
    _opencode_safe_env = h._opencode_safe_env
    _re = h._re
    os = h.os
    import subprocess
    exe = _opencode_exe()
    if not exe:
        return {"ok": False, "err": "opencode CLI is not installed"}
    m = str(model or "mimo-v2.6-flash-free").strip()
    if "/" not in m:
        m = "opencode/" + m
    if not m.endswith("-free"):
        m = m + "-free"
    p = str(q or "").strip()
    if not p:
        return {"ok": False, "err": "treba q"}
    try:
        r = subprocess.run([exe, "run", "--format", "json", "-m", m], input=p, capture_output=True, text=True,
                           timeout=timeout, cwd=os.path.expanduser("~"), start_new_session=True, env=_opencode_safe_env())
        _raw = _re.sub(r"\x1b\[[0-9;]*m", "", r.stdout or "").strip()
        _parsed = _opencode_parse_json_output(_raw)
        _txt = _parsed.get("text") or ""
        if not _txt:
            lines = [ln for ln in _raw.splitlines() if ln.strip() and not ln.lstrip().startswith(">") and not ln.lstrip().startswith("{")]
            _txt = "\n".join(lines).strip()
        return {"ok": r.returncode == 0 and bool(_txt), "engine": "opencode-free", "model": m,
                "out": _txt[-4000:], "say": _txt[:4000], "session_id": _parsed.get("session_id") or "",
                "cost": _parsed.get("cost"), "err": (r.stderr or "")[:400]}
    except subprocess.TimeoutExpired:
        return {"ok": False, "err": "opencode-free timeout after %ss" % int(timeout)}
    except Exception as e:
        return {"ok": False, "err": "opencode-free: %s" % str(e)[:150]}


def tool_opencode(harness, prompt, model="", timeout=300, agent="", session="", fork=False, worktree="", archived=False):
    """Run the LOCAL opencode agent via argv/stdin (no shell, no missing relative binary)."""
    h = harness
    _cwd_effective = h._cwd_effective
    _model_ok = h._model_ok
    _opencode_exe = h._opencode_exe
    _opencode_parse_json_output = h._opencode_parse_json_output
    _opencode_safe_env = h._opencode_safe_env
    os = h.os
    import subprocess
    try:
        exe = _opencode_exe()
        if not exe:
            return {"ok": False, "engine": "opencode", "err": "opencode CLI is not installed"}
        if not _model_ok(model):
            return {"ok": False, "err": "ARG_INJECTION_BLOCK: nedozvoljen model"}
        _cmd = [exe, "run", "--format", "json"]
        if model:
            _cmd += ["--model", str(model)]
        if agent:
            _cmd += ["--agent", str(agent)]
        if session:
            _cmd += ["--session", str(session)]
        if fork:
            _cmd += ["--fork"]
        if worktree:
            _cmd += ["--worktree"] + ([] if worktree is True else [str(worktree)])
        if archived:
            _cmd += ["--archived"]
        _cwd = _cwd_effective() if callable(_cwd_effective) else os.path.expanduser("~")
        _r = subprocess.run(_cmd, input=str(prompt), cwd=_cwd, capture_output=True, text=True,
                            timeout=max(5, min(600, int(timeout or 300))), start_new_session=True, env=_opencode_safe_env())
        _raw = (_r.stdout or "").strip()
        _parsed = _opencode_parse_json_output(_raw)
        _txt = _parsed.get("text") or _raw
        return {"ok": _r.returncode == 0 and bool(_txt), "engine": "opencode",
                "out": _txt[-8000:], "say": _txt[:4000],
                "session_id": _parsed.get("session_id") or "",
                "cost": _parsed.get("cost"), "tokens": _parsed.get("tokens"),
                "rc": _r.returncode, "err": (_r.stderr or "")[:400]}
    except subprocess.TimeoutExpired:
        return {"ok": False, "err": "opencode timeout after %ss" % int(timeout or 300)}
    except Exception as e:
        return {"ok": False, "err": "opencode: %s" % str(e)[:200]}


