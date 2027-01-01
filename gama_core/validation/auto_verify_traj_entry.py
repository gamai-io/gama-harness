"""Extracted from gama_harness (_auto_verify_traj_entry) into gama_core.validation.auto_verify_traj_entry; live harness context resolved at call time."""


def _auto_verify_traj_entry(harness, proj, vr):
    """CODE_AUTO_VERIFY_EVIDENCE_V1: record a green harness auto-test as trajectory evidence.

    CODE_AUTO_VERIFY_V1 runs the project's test command after the last edit even when the model
    skipped a test run (or ran a command that collected zero tests). The result was only appended
    to `say`, not to `traj`, so gama_verifier/P1B and the final evidence gate still saw the old
    failed run and returned gate=test_failed despite the harness verifying final files green.
    """
    h = harness
    try:
        if not isinstance(vr, dict) or vr.get("ok") is not True or vr.get("rc") not in (0, None):
            return None
        _cmd = vr.get("cmd")
        if isinstance(_cmd, (list, tuple)):
            _cmd = " ".join(str(x) for x in _cmd)
        _cmd = str(_cmd or "").strip()
        if not _cmd:
            return None
        return {"tool": "test_run", "args": {"cmd": _cmd, "cwd": str(proj or "")},
                "ok": True, "rc": 0, "out": str(vr.get("out") or ""),
                "ms": vr.get("ms"), "auto_verified": True}
    except Exception:
        return None

