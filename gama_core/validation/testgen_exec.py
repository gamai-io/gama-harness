"""Extracted from gama_harness (_testgen_exec) into gama_core.validation.testgen_exec; live harness context resolved at call time."""


def _testgen_exec(harness, rp, outp, timeout):
    h = harness
    _nt_run = h._nt_run
    _testgen_sandbox_run = h._testgen_sandbox_run
    os = h.os
    sys = h.sys
    _on = str(os.environ.get("GAMA_TESTGEN_SANDBOX", "1")).strip().lower() not in ("0", "false", "no", "off")
    if _on:
        _s = _testgen_sandbox_run(rp, outp, timeout)
        if _s.get("run") is not None:
            return _s["run"], True, None
        _reason = _s.get("fallback_reason") or "sandbox nedostupan"
    else:
        _reason = "GAMA_TESTGEN_SANDBOX=0"
    _run = _nt_run([sys.executable, "-m", "pytest", "-q", "--noconftest", "-p", "no:cacheprovider",
                    "--", os.path.basename(outp)],
                   os.path.dirname(outp) or None, max(20, min(120, int(timeout or 120))), env_clean=True)
    return _run, False, _reason

