"""Extracted from gama_harness (_escalate_evidence_fix) into gama_core.validation.escalate_evidence_fix; live harness context resolved at call time."""


def _escalate_evidence_fix(harness, out, text):
    """After opencode delegation, do NOT apply 'no evidence' fail if:
    (a) trajectory has a successful test_run/pytest (rc=0), OR
    (b) response does not claim file creation (no made|saved|generated + path).
    Control: without tests AND with file claim -> remains fail (don't loosen)."""
    h = harness
    _is_opencode_escalation = h._is_opencode_escalation
    _re = h._re
    _traj_test_ok = h._traj_test_ok
    log = h.log
    try:
        if not isinstance(out, dict) or out.get("ok"):
            return out
        if not _is_opencode_escalation(out):
            return out
        if out.get("review_gate") == "block" or out.get("review_findings"):
            return out
        _traj = out.get("trajectory") or []
        if any(isinstance(t, dict) and t.get("tool") and t.get("ok") is False for t in _traj):
            return out
        _say = str(out.get("say") or "")
        _tests = _traj_test_ok(out)
        if not _tests:
            # ESCALATE_EVIDENCE_REQUIRE_TESTS_V1: no test/build proof -> never mark verified
            return out
        out["ok"] = True
        out["verified"] = True
        _v = out.get("verify") if isinstance(out.get("verify"), dict) else {}
        _v.pop("reason", None)
        _v["verdict"] = "confirmed"
        _v["evidence"] = "tests"
        _v["escalate_fix"] = True
        out["verify"] = _v
        _lines = [ln for ln in _say.splitlines()
                  if not _re.search(r'(Dokaz:\s*(odgovor tvrdi|fajl\s*\()|SHA256 zapisu iz ove sesije|Test gate: nema izvrsnog dokaza)', ln, _re.I)]
        _say2 = "\n".join(_lines).strip()
        if _say2:
            out["say"] = _say2
        log("ESCALATE_EVIDENCE_FIX_V1: ok=true evidence=%s" % _v["evidence"])
    except Exception as _e:
        log("ESCALATE_EVIDENCE_FIX_V1 err=%s" % str(_e)[:160], "warn")
    return out

