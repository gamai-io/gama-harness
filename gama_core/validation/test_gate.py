"""Extracted from gama_harness (_test_gate) into gama_core.validation.test_gate; live harness context resolved at call time."""


def _test_gate(harness, text, out):
    """TEST_GATE_V1: kodni zadatak -> trazi DOKAZ testa/compile-a u trajektoriji (ne pokrecemo mi test)."""
    h = harness
    _GATE_CODE_RE = h._GATE_CODE_RE
    _GATE_EXT_RE = h._GATE_EXT_RE
    _gate_fail = h._gate_fail
    _gate_mode = h._gate_mode
    _gate_test_evidence = h._gate_test_evidence
    _gate_traj_json = h._gate_traj_json
    log = h.log
    try:
        mode = _gate_mode("GAMA_TEST_GATE")
        if mode == "off" or not isinstance(out, dict) or not out.get("ok", True):
            return
        t = str(text or "")
        if not _GATE_CODE_RE.search(t):
            return
        traj = out.get("trajectory") or []
        tj = _gate_traj_json(out)
        ext_any = bool(_GATE_EXT_RE.search(t) or _GATE_EXT_RE.search(tj))
        if not ext_any:
            out["test_gate"] = "skipped"
            out["test_evidence"] = None
            return
        if _gate_test_evidence(out):
            out["test_gate"] = "pass"
            out["test_evidence"] = True
            return
        out["test_gate"] = "warn"
        out["test_evidence"] = False
        log("TEST_GATE_V1 warn: kodni zadatak bez dokaza (py_compile/pytest/node --check/bash -n), %d tool poziva" % len(traj), "warn")
        if mode == "enforce":
            out["ok"] = False
            _gate_fail(out, "test_failed")
            out["say"] = (str(out.get("say") or "") + "\n\n\u26a0\ufe0f Test gate: nema izvrsnog dokaza (py_compile/pytest/node --check/bash -n).").strip()
    except Exception as _e:
        log("TEST_GATE_V1 skip: %s" % str(_e)[:160], "warn")

