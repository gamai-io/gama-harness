"""Extracted from gama_harness (_testgen_sandbox_run) into gama_core.security.testgen_sandbox_run; live harness context resolved at call time."""


def _testgen_sandbox_run(harness, rp, outp, timeout):
    h = harness
    _sandbox_shell = h._sandbox_shell
    _testgen_sandbox_available = h._testgen_sandbox_available
    os = h.os
    shutil = h.shutil
    sys = h.sys
    if not _testgen_sandbox_available():
        return {"run": None, "sandbox": False, "fallback_reason": "bwrap/srt nije instaliran"}
    _work = None
    try:
        import tempfile as _tg_tempfile
        _base = str(os.environ.get("GAMA_TESTGEN_SANDBOX_DIR") or "/tmp")
        os.makedirs(_base, mode=0o755, exist_ok=True)
        _work = _tg_tempfile.mkdtemp(prefix="testgen_", dir=_base)
    except Exception as e:
        return {"run": None, "sandbox": False, "fallback_reason": "tempdir: %s" % str(e)[:160]}
    try:
        _tname = os.path.basename(outp)
        shutil.copy2(rp, os.path.join(_work, os.path.basename(rp)))
        shutil.copy2(outp, os.path.join(_work, _tname))
        _cpu = max(10, min(120, int(timeout or 120)))
        _cmd = ("export PYTHONDONTWRITEBYTECODE=1; ulimit -t %d 2>/dev/null; "
                "ulimit -f 262144 2>/dev/null; %s -m pytest -q --noconftest "
                "-p no:cacheprovider -- %s" % (_cpu, sys.executable, _tname))
        r = _sandbox_shell({"cmd": _cmd, "cwd": _work,
                            "timeout": max(20, min(300, int(timeout or 120))), "net": False})
        _err = str(r.get("err") or "")
        if not r.get("engine") and not r.get("blocked"):
            return {"run": None, "sandbox": False,
                    "fallback_reason": "sandbox nedostupan: %s" % (_err[:160] or "no engine")}
        if "nedostupan" in _err or "cwd is not allowed" in _err:
            return {"run": None, "sandbox": False, "fallback_reason": "sandbox: %s" % _err[:160]}
        _out = str(r.get("out") or "") + (("\n" + _err) if _err else "")
        return {"run": {"ok": bool(r.get("ok")), "rc": r.get("rc"), "out": _out[-4000:],
                        "engine": r.get("engine"), "ms": r.get("ms"), "blocked": r.get("blocked")},
                "sandbox": True, "fallback_reason": None}
    except Exception as e:
        return {"run": None, "sandbox": False, "fallback_reason": "sandbox: %s" % str(e)[:160]}
    finally:
        if _work:
            shutil.rmtree(_work, ignore_errors=True)

