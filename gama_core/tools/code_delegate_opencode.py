"""Extracted from gama_harness (_code_delegate_opencode) into gama_core.tools.code_delegate_opencode; live harness context resolved at call time."""


def _code_delegate_opencode(harness, text, proj, timeout=None):
    """CODE_DELEGATE_OC_V1 (2026-12-03): for repo-issue tasks delegate code to the opencode CLI.

    Measured: opencode 7/17 (41 %) vs our 3-4/17 on the same tasks. Instead of losing months
    reaching its prompt, we use it as the ENGINE for code, while keeping our guardrails:
    verify via FTV, evidence, diff review and "never lie".
    """
    h = harness
    log = h.log
    os = h.os
    shutil = h.shutil
    subprocess = h.subprocess
    time = h.time
    try:
        return None
        if not proj or not os.path.isdir(proj):
            return None
        _oc = shutil.which("opencode")
        if not _oc:
            return None
        _tmo = float(timeout or os.environ.get("GAMA_OC_CODE_TIMEOUT", "900") or 900)
        _m = str(os.environ.get("GAMA_OC_CODE_MODEL", "deepseek/deepseek-flash") or "deepseek/deepseek-flash")
        _prompt = ("Fix the issue described below in this repository. Do not modify test files. "
                   "Run the relevant tests to confirm.\n\nISSUE:\n" + str(text or "")[:6000])
        _t0 = time.time()
        _p = subprocess.run([_oc, "run", "--auto", "-m", _m, _prompt], cwd=proj,
                            capture_output=True, text=True, timeout=_tmo)
        _sec = round(time.time() - _t0, 1)
        log("CODE_DELEGATE_OC_V1: rc=%d %.0fs" % (_p.returncode, _sec))
        return {"ok": _p.returncode == 0, "say": (str(_p.stdout or "") + str(_p.stderr or ""))[-3000:],
                "engine": "opencode", "delegated": True, "sec": _sec, "trajectory": [],
                "steps": 1, "verification": "ftv"}
    except subprocess.TimeoutExpired:
        log("CODE_DELEGATE_OC_V1: timeout", "warn")
        return {"ok": False, "say": "opencode delegacija: timeout", "engine": "opencode", "delegated": True}
    except Exception as _e:
        log("CODE_DELEGATE_OC_V1 greska: %s" % str(_e)[:120], "warn")
        return None

