# -*- coding: utf-8 -*-
"""ZERO_METRIC_V1 (2026-12-05, from PLE hackathon: "#zero primary metric").

Evidence from PLE (`AGENT_BRIEF_v28.md:145-153`): 5/7 zeros at the competition **were not a wrong
solution**, but an **empty/unchanged delivery** (env timeout, stub, file not written).
The same pattern repeats for us: SWE-bench tasks 7168/7432/9359 had a patch of **0 bytes**.

Therefore the primary metric is `#zero`:
    zero  = no changed file has different content from HEAD
            OR the changed file is empty OR the change is whitespace only

That is not "agent incorrect" — that is **didn't even try**. If the report says `resolved`, it must
also say `zero`, otherwise we mix two kinds of failure.

API:
    check(repo) -> {"zero": bool, "changed": [...], "empty": [...], "whitespace_only": [...]}
"""
import os
import re
import subprocess

_TEST_RX = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$")


def _sh(cmd, cwd, timeout=90):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def check(repo, include_tests=False):
    """Is this a ZERO delivery (nothing actually changed)?"""
    res = {"zero": True, "changed": [], "empty": [], "whitespace_only": [], "err": ""}
    try:
        _p = _sh(["git", "diff", "--name-only", "HEAD"], repo)
        out = _p.stdout
        files = [f for f in (out or "").split() if f.endswith(".py")]
        _all_files = list(files)
        if not include_tests:
            files = [f for f in files if not _TEST_RX.search(f)]
        if not files:
            if _all_files:
                res["zero"] = False
                res["test_only"] = _all_files
                res["err"] = "samo test fajlovi izmijenjeni (nema izvornog koda)"
                return res
            res["err"] = "nema izmijenjenih .py fajlova"
            return res
        res["changed"] = files
        real = 0
        for f in files:
            p = os.path.join(repo, f)
            try:
                src = open(p, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            if not src.strip():
                res["empty"].append(f)
                continue
            try:
                _p2 = _sh(["git", "show", "HEAD:%s" % f], repo)
                head_src = _p2.stdout
                if _p2.returncode != 0:
                    real += 1
                    continue
                if "".join(head_src.split()) == "".join(src.split()):
                    res["whitespace_only"].append(f)
                    continue
                real += 1
            except Exception:
                real += 1
        res["zero"] = (real == 0)
    except Exception as e:
        res["err"] = str(e)[:120]
    return res


def summary(z):
    """Short string for the report (always next to `resolved`)."""
    if not z:
        return "zero=?"
    if z.get("zero"):
        return "ZERO (%s)" % (z.get("err") or ", ".join(z.get("empty") or z.get("whitespace_only") or []) or "nista izmijenjeno")[:60]
    return "changed=%d" % len(z.get("changed") or [])
