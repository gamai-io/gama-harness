"""Extracted from gama_harness (gama_opencode_cli); live harness context resolved at call time."""


def opencode_cli(harness, args):
    """OPENCODE_CLI_V1: run installed OpenCode CLI headlessly (version/models/help/run/run_batch)."""
    h = harness
    _cwd_effective = h._cwd_effective
    _opencode_parse_json_output = h._opencode_parse_json_output
    _opencode_safe_env = h._opencode_safe_env
    os = h.os
    shutil = h.shutil
    subprocess = h.subprocess
    time = h.time
    a = args if isinstance(args, dict) else {}
    act = str(a.get("action") or "run").strip().lower()
    exe = shutil.which("opencode") or "/usr/local/bin/opencode"
    if not exe or not os.path.isfile(exe):
        return {"ok": False, "err": "opencode CLI is not installed"}
    try:
        tmo = max(5, min(300, int(a.get("timeout") or (120 if act in ("run", "run_batch") else 30))))
    except Exception:
        tmo = 120

    def _run_one(_task):
        _ta = dict(a)
        if isinstance(_task, dict):
            _ta.update(_task)
        elif _task is not None:
            _ta["prompt"] = _task
        _act = str(_ta.get("action") or "run").strip().lower()
        if _act == "run_batch":
            _act = "run"
        if _act in ("version", "--version"):
            _cmd = [exe, "--version"]
        elif _act == "models":
            _cmd = [exe, "models"]
        elif _act in ("help", "--help"):
            _cmd = [exe, "--help"]
        else:
            _prompt = str(_ta.get("prompt") or _ta.get("text") or "").strip()
            if not _prompt:
                return {"ok": False, "err": "prompt is required for action=run"}
            _cmd = [exe, "run", "--format", "json"]
            if _ta.get("model"):
                _cmd += ["--model", str(_ta.get("model"))]
            if _ta.get("agent"):
                _cmd += ["--agent", str(_ta.get("agent"))]
            if _ta.get("continue"):
                _cmd += ["--continue"]
            if _ta.get("auto"):
                _cmd += ["--auto"]
            if _ta.get("worktree"):
                _wt = _ta.get("worktree")
                _cmd += ["--worktree"] + ([] if _wt is True else [str(_wt)])
            if _ta.get("archived"):
                _cmd += ["--archived"]
        _parsed = None
        _stdin = str(_ta.get("prompt") or _ta.get("text") or "") if _act == "run" else None
        try:
            _tmo = max(5, min(600, int(_ta.get("timeout") or tmo)))
            _r = subprocess.run(_cmd, input=_stdin, cwd=_cwd_effective(), capture_output=True, text=True, timeout=_tmo, env=_opencode_safe_env())
            _raw_out = str(_r.stdout or "")
            _out = _raw_out[-12000:]
            _err = str(_r.stderr or "")[-4000:]
            _say = _out
            if _act == "run":
                try:
                    _parsed = _opencode_parse_json_output(_raw_out)
                    _say = _parsed.get("text") or _out
                except Exception:
                    _parsed = None
            _res = {"ok": _r.returncode == 0, "action": _act, "rc": _r.returncode,
                    "stdout": _out, "stderr": _err, "say": (_say or _err or "")[:4000]}
            if _act == "run" and _parsed:
                _res["session_id"] = _parsed.get("session_id") or ""
                _res["cost"] = _parsed.get("cost")
                _res["tokens"] = _parsed.get("tokens")
            if _ta.get("prompt"):
                _res["prompt"] = str(_ta.get("prompt") or "")[:200]
            return _res
        except subprocess.TimeoutExpired:
            return {"ok": False, "err": "opencode CLI timeout after %ss" % int(_ta.get("timeout") or tmo),
                    "prompt": str(_ta.get("prompt") or "")[:200]}
        except Exception as _e:
            return {"ok": False, "err": "opencode CLI: %s" % str(_e)[:200],
                    "prompt": str(_ta.get("prompt") or "")[:200]}

    if act == "run_batch":
        _tasks = a.get("tasks")
        if not isinstance(_tasks, list) or not _tasks:
            return {"ok": False, "err": "tasks must be a non-empty list for action=run_batch"}
        _tasks = _tasks[:8]
        try:
            _mw = max(1, min(8, int(a.get("max_workers") or 4)))
        except Exception:
            _mw = 4
        if len(_tasks) == 1:
            _res = _run_one(_tasks[0])
            return {"ok": bool(_res.get("ok")), "action": "run_batch", "count": 1,
                    "parallel": False, "wall_ms": 0, "results": [_res]}
        import concurrent.futures as _cf
        _t0 = time.time()
        with _cf.ThreadPoolExecutor(max_workers=min(_mw, len(_tasks))) as _ex:
            _res = list(_ex.map(_run_one, _tasks))
        return {"ok": any(x.get("ok") for x in _res), "action": "run_batch", "count": len(_res),
                "parallel": len(_tasks) > 1, "wall_ms": int((time.time() - _t0) * 1000), "results": _res}
    return _run_one(None)


