# -*- coding: utf-8 -*-
"""CLAIM_VERIFY_V1 (2026-12-04, LangChain "PreCompletionChecklist": isti model 52.8% -> 66.5%).

Problem: agent kaze "popravljeno" a da nije pokrenuo test POSLIJE svoje zadnje izmjene.
Nase pravilo #0 (nikad ne lazi) se time krsi sistemski, a ne namjerno.

Mehanizam (deterministicki, 0 LLM poziva):
  1. nadji index zadnje izmjene (write/edit/apply) u trajektoriji
  2. nadji index zadnjeg test-run poziva
  3. ako test nije pokrenut POSLIJE izmjene -> claim je nepotvrdjen
  4. ako jeste, ali je pao -> claim je lazno pozitivan

API:
    verify_claim(traj, ok=None, say="") -> {"verified": bool, "reason": str, "last_edit": int, "last_test": int, "test_ok": bool}
"""
import re

_EDIT_TOOLS = ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file", "str_replace")
_TEST_TOOLS = ("test_run", "run", "shell", "bash", "gamashell", "exec", "pytest", "code_mode")
# CLAIM_TEST_CMD_V2 (21.12.2026): prepoznaj i node/bash/python test skripte (prije je
# "node math.test.js" bio nevidjen -> lazni CLAIM_VERIFY "test nije pokrenut" -> NASTAVAK).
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
    """Vrati da li je tvrdnja 'ripeseno' pokrivena testom poslije zadnje izmjene."""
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
        return {"verified": False, "reason": "nema izmjene koda u trajektoriji",
                "last_edit": -1, "last_test": last_test, "test_ok": test_ok}
    if last_test < last_edit:
        return {"verified": False,
                "reason": "test NIJE pokrenut poslije zadnje izmjene (claim bez dokaza)",
                "last_edit": last_edit, "last_test": last_test, "test_ok": test_ok}
    if test_ok is False:
        return {"verified": False, "reason": "posljednji test poslije izmjene je PAO",
                "last_edit": last_edit, "last_test": last_test, "test_ok": False}
    if test_ok is None:
        return {"verified": False, "reason": "test je pokrenut ali ishod nije prepoznat (nema 'passed'/'failed')",
                "last_edit": last_edit, "last_test": last_test, "test_ok": None}
    return {"verified": True, "reason": "test zelen POSLIJE zadnje izmjene",
            "last_edit": last_edit, "last_test": last_test, "test_ok": True}
