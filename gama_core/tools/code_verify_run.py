"""Extracted from gama_harness (_code_verify_run) into gama_core.tools.code_verify_run; live harness context resolved at call time."""


def _code_verify_run(harness, proj, cmd, timeout=180):
    """CODE_VERIFY_RUN_V1: run the test in the project, return rc + output tail (for the model)."""
    h = harness
    _deps_install = h._deps_install
    _re = h._re
    os = h.os
    subprocess = h.subprocess
    time = h.time
    _t0 = time.time()
    try:
        _env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONDONTWRITEBYTECODE="1")
        _r = subprocess.run(cmd, cwd=proj, capture_output=True, text=True, timeout=int(timeout),
                            env=_env, errors="replace")
        _out = ((_r.stdout or "") + ("\n" + _r.stderr if _r.stderr else "")).strip()
        # NBEST escalated into a 136 s agent run unnecessarily.
        if _r.returncode == 5 or _re.search(r"(?i)no tests ran", _out):
            return {"ok": None, "rc": 5, "cmd": cmd, "out": _out[-1500:], "ms": int((time.time() - _t0) * 1000),
                    "skipped": "no_tests_collected"}
        if _r.returncode != 0 and _re.search(r"ModuleNotFoundError|ImportError|No module named", _out):
            try:
                _di = _deps_install(proj)
                if _di.get("ok"):
                    _r2 = subprocess.run(cmd, cwd=proj, capture_output=True, text=True, timeout=int(timeout),
                                         env=_env, errors="replace")
                    _out2 = ((_r2.stdout or "") + ("\n" + _r2.stderr if _r2.stderr else "")).strip()
                    return {"ok": _r2.returncode == 0, "rc": _r2.returncode, "cmd": " ".join(cmd),
                            "out": _out2[-4000:], "ms": int((time.time() - _t0) * 1000), "cwd": proj,
                            "deps_installed": True, "deps_ms": _di.get("ms")}
            except Exception:
                pass
        return {"ok": _r.returncode == 0, "rc": _r.returncode, "cmd": " ".join(cmd),
                "out": _out[-4000:], "ms": int((time.time() - _t0) * 1000), "cwd": proj}
    except Exception as e:
        return {"ok": False, "rc": -1, "cmd": " ".join(cmd), "out": "verify greska: " + str(e)[:300],
                "ms": int((time.time() - _t0) * 1000), "cwd": proj}

