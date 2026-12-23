# -*- coding: utf-8 -*-
"""CLAIM_VERIFY_V1 (2026-12-04, LangChain "PreCompletionChecklist": same model 52.8% -> 66.5%).

Problem: the agent says "fixed" without having run a test AFTER its last change.
Our rule #0 (never lie) is thus violated systematically, not intentionally.

Mechanism (deterministic, 0 LLM calls):
  1. find the index of the last change (write/edit/apply) in the trajectory
  2. find the index of the last test-run call
  3. if no test was run AFTER the change -> the claim is unverified
  4. if it was, but it failed -> the claim is a false positive

API:
    verify_claim(traj, ok=None, say="") -> {"verified": bool, "reason": str, "last_edit": int, "last_test": int, "test_ok": bool}
"""
import re

_EDIT_TOOLS = ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file", "str_replace")
_TEST_TOOLS = ("test_run", "run", "shell", "bash", "gamashell", "exec", "pytest", "code_mode")
_TEST_RX = re.compile(r"(pytest|python3?\s+-m\s+pytest|python3?\s+\S*test\S*\.py|go\s+test|cargo\s+test|"
                      r"npm\s+(?:run\s+)?test|yarn\s+test|pnpm\s+test|bun\s+test|jest|vitest|"
                      r"node\s+--test|node\s+\S*test\S*\.(?:js|mjs|cjs)|(?:ba)?sh\s+\S*test\S*\.sh|"
                      r"tox|nox|unittest|phpunit|rspec|dotnet\s+test|mvn\s+test|gradle\s+test|make\s+test)", re.I)
_PASS_RX = re.compile(r"(\b\d+\s+passed\b|\bOK\b|\bPASSED\b|tests? passed|all tests pass|"
                      r"\b[A-Z0-9_]*TEST_OK\b|\bSMOKE_OK\b|(?:^|\s)rc\s*=\s*0\b)", re.I)
_FAIL_RX = re.compile(r"(\b\d+\s+failed\b|\b\d+\s+error|\bFAILED\b|INTERNALERROR|"
                      r"Traceback \(most recent call last\)|errors? during collection|"
                      r"(?:^|\s)rc\s*=\s*[1-9]\d*\b)", re.I)


def _text_of(t):
    try:
        r = t.get("result") or {}
        if isinstance(r, dict):
            return (str(r.get("out") or "") + "\n" + str(r.get("err") or "") + "\n" +
                    str(r.get("stdout") or "") + "\n" + str(r.get("say") or "") + "\n" +
                    str(r.get("detail") or ""))
        return str(r)
    except Exception:
        return ""


def verify_claim(traj, ok=None, say=""):
    """Return whether the claim 'fixed' is backed by a test after the last change."""
    tr = list(traj or [])
    last_edit = -1
    last_test = -1
    test_ok = None
    for i, t in enumerate(tr):
        if not isinstance(t, dict):
            continue
        tool = str(t.get("tool") or "")
        args = t.get("args") or {}
        if tool in _EDIT_TOOLS and (t.get("ok") is not False):
            last_edit = i
            continue
        if tool in _TEST_TOOLS:
            cmd = str(args.get("cmd") or args.get("command") or args.get("code") or "")
            if tool in ("test_run", "pytest") or _TEST_RX.search(cmd):
                txt = _text_of(t) + " " + cmd
                last_test = i
                _res = t.get("result") or {}
                _rc = _res.get("rc") if isinstance(_res, dict) else None
                # CLAIM_FAILS_FIRST: "1 failed, 2 passed" sadrzi i 'passed' — pad pobjedjuje
                if _FAIL_RX.search(txt):
                    test_ok = False
                elif _PASS_RX.search(txt):
                    test_ok = True
                elif _rc is not None:  # TOLERANT_PARSE_V1: strukturni signal (rc=0 -> zeleno)
                    try:
                        test_ok = (int(_rc) == 0)
                    except Exception:
                        pass
    if last_edit < 0:
        return {"verified": False, "reason": "no code changes in trajectory",
                "last_edit": -1, "last_test": last_test, "test_ok": test_ok}
    if last_test < last_edit:
        return {"verified": False,
                "reason": "test was NOT run after the last change (claim without evidence)",
                "last_edit": last_edit, "last_test": last_test, "test_ok": test_ok}
    if test_ok is False:
        return {"verified": False, "reason": "the last test after the change FAILED",
                "last_edit": last_edit, "last_test": last_test, "test_ok": False}
    if test_ok is None:
        return {"verified": False, "reason": "test ran but the result was not recognized (no 'passed'/'failed')",
                "last_edit": last_edit, "last_test": last_test, "test_ok": None}
    return {"verified": True, "reason": "test passed AFTER the last change",
            "last_edit": last_edit, "last_test": last_test, "test_ok": True}
