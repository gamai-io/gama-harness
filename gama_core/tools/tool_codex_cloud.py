"""Extracted from gama_harness (gama_tool_codex_cloud); live harness context resolved at call time."""


def tool_codex_cloud(harness, args):
    """CODEX_CLOUD_V1 (22.12.2026): Codex Cloud tasks via `codex cloud` CLI (experimental).
    Read actions: list/status/diff. Mutating: exec/apply (require confirm=true)."""
    h = harness
    json = h.json
    os = h.os
    shutil = h.shutil
    import subprocess, time as _t
    _a = args if isinstance(args, dict) else {}
    _act = str(_a.get("action") or "list").strip().lower()
    if _act not in ("list", "status", "diff", "exec", "apply"):
        return {"ok": False, "err": "codex_cloud: action must be list|status|diff|exec|apply"}
    if not shutil.which("codex"):
        return {"ok": False, "err": "codex CLI is not installed"}
    _argv = ["codex", "cloud", _act]
    if _act == "list":
        try:
            _lim = int(_a.get("limit") or 10)
            _lim = max(1, min(20, _lim))
        except Exception:
            _lim = 10
        _argv += ["--limit", str(_lim), "--json"]
        if _a.get("env"):
            _argv += ["--env", str(_a["env"])]
    elif _act in ("status", "diff", "apply"):
        _tid = str(_a.get("task_id") or _a.get("id") or "").strip()
        if not _tid:
            return {"ok": False, "err": "codex_cloud: task_id je obavezan za %s" % _act}
        if _act == "apply":
            if not bool(_a.get("confirm")):
                return {"ok": False, "err": "codex_cloud apply is mutating; send confirm=true (only again when the user explicitly requests it)",
                        "dry_run": True, "would_run": " ".join(_argv + [_tid])}
        if _a.get("attempt"):
            try:
                _argv += ["--attempt", str(max(1, int(_a["attempt"])))]
            except Exception:
                pass
        _argv.append(_tid)
    elif _act == "exec":
        if not bool(_a.get("confirm")):
            return {"ok": False, "err": "codex_cloud exec is mutating; send confirm=true only on an explicit user command",
                    "dry_run": True}
        _env = str(_a.get("env") or "").strip()
        _q = str(_a.get("query") or _a.get("prompt") or _a.get("task") or "").strip()
        if not _env:
            return {"ok": False, "err": "codex_cloud exec: env (ENV_ID) je obavezan"}
        if not _q:
            return {"ok": False, "err": "codex_cloud exec: query je obavezan"}
        _argv += ["--env", _env]
        if _a.get("branch"):
            _argv += ["--branch", str(_a["branch"])]
        if _a.get("attempts"):
            try:
                _argv += ["--attempts", str(max(1, min(5, int(_a["attempts"]))))]
            except Exception:
                pass
        _argv.append(_q)
    try:
        _t0 = _t.time()
        _r = subprocess.run(_argv, capture_output=True, text=True, timeout=min(120, int(os.environ.get("GAMA_CODEX_CLOUD_TMO", "90") or 90)))
        _ms = int((_t.time() - _t0) * 1000)
        _out = (_r.stdout or "").strip()
        _err = (_r.stderr or "").strip()
        _ok = (_r.returncode == 0)
        res = {"ok": _ok, "engine": "codex_cloud", "action": _act, "rc": _r.returncode,
               "ms": _ms, "out": _out[:8000], "err": _err[:500]}
        if _act == "list" and _ok and _out:
            try:
                res["tasks"] = json.loads(_out)
            except Exception:
                pass
        if not _ok and not res.get("err"):
            res["err"] = _out[:300]
        return res
    except subprocess.TimeoutExpired:
        return {"ok": False, "engine": "codex_cloud", "action": _act, "err": "codex_cloud timeout"}
    except Exception as _e:
        return {"ok": False, "engine": "codex_cloud", "action": _act, "err": "codex_cloud: %s" % str(_e)[:180]}


