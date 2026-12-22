# -*- coding: utf-8 -*-
"""ZERO_METRIC_V1 (2026-12-05, iz PLE hakaton: "#zero primarna metrika").

Dokaz iz PLE (`AGENT_BRIEF_v28.md:145-153`): 5/7 nula na takmičenju **nije bilo pogrešno
rješenje**, nego **prazna/nepromijenjena isporuka** (env timeout, stub, neupisan fajl).
Isti obrazac nam se ponavlja: SWE-bench zadaci 7168/7432/9359 imali su patch od **0 bajtova**.

Zato je primarna metrika `#zero`:
    zero  = nijedan izmijenjeni fajl nema različit sadržaj od HEAD-a
            ILI je izmijenjeni fajl prazan ILI je izmjena samo whitespace

To nije "agent netačan" — to je **nije ni pokušao**. Ako u izvještaju piše `resolved`, mora
pisati i `zero`, inače mješamo dvije vrste neuspjeha.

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
    """Da li je ovo ZERO isporuka (nije se ništa stvarno promijenilo)?"""
    res = {"zero": True, "changed": [], "empty": [], "whitespace_only": [], "err": ""}
    try:
        _p = _sh(["git", "diff", "--name-only", "HEAD"], repo)
        out = _p.stdout
        files = [f for f in (out or "").split() if f.endswith(".py")]
        _all_files = list(files)
        if not include_tests:
            files = [f for f in files if not _TEST_RX.search(f)]
        if not files:
            # ZERO_ALSO_TESTS_V1 (2026-12-06): test-only izmjena NIJE "nista uradjeno" — ali
            # nije ni popravka izvornog koda. Oznaci odvojeno, ne kao ZERO.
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
            # uporedi sa HEAD: razlika samo u whitespace-u nije izmjena
            try:
                _p2 = _sh(["git", "show", "HEAD:%s" % f], repo)
                head_src = _p2.stdout
                if _p2.returncode != 0:
                    real += 1      # nov fajl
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
    """Kratak string za izvještaj (uvijek pored `resolved`)."""
    if not z:
        return "zero=?"
    if z.get("zero"):
        return "ZERO (%s)" % (z.get("err") or ", ".join(z.get("empty") or z.get("whitespace_only") or []) or "nista izmijenjeno")[:60]
    return "changed=%d" % len(z.get("changed") or [])
