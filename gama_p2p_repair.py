# -*- coding: utf-8 -*-
"""P2P_REPAIR_V1 (2026-12-05, evidence 7490): F2P green but P2P red -> patch touches TOO MUCH.

Measured: the agent fixed the bug (F2P 2/2) but the change broke existing tests (P2P False).
The right fix is a MINIMAL change that satisfies F2P and touches nothing else.

This module fixes the error "roll back CAREFULLY:
  1. save diff before the change (baseline)
  2. if P2P fails -> `git stash` (or: revert files from the diff)
  3. give the model exactly WHICH tests it broke + the diff that broke them
  4. ask for a MORE MINIMAL diff

API:
    snapshot(repo) -> {"ref": str, "diff": str}      # state before/after
    changed_files(diff) -> [path]
    revert(repo, diff) -> {"ok": bool, "reverted": [...]}   # revert files from the diff
    repair_hint(f2p_ok, p2p_fail, diff) -> str       # prompt for the model
"""
import os
import re
import subprocess


def _sh(cmd, cwd, timeout=120):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def snapshot(repo):
    """Current diff (code only, no test files)."""
    try:
        d = _sh(["git", "diff", "HEAD", "--", "*.py"], repo).stdout or ""
    except Exception:
        d = ""
    return {"diff": d, "repo": repo}


def changed_files(diff):
    """Files in the diff (no test files)."""
    out = []
    for ln in str(diff or "").splitlines():
        if ln.startswith("+++ b/"):
            f = ln[6:].strip()
            if not f.endswith(".py"):
                continue
            if re.search(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$", f):
                continue
            if f not in out:
                out.append(f)
    return out


def revert(repo, files=None):
    """Revert files to the HEAD version (only the listed ones; no test files)."""
    files = [f for f in (files or []) if f and f.endswith(".py")]
    done, errs = [], []
    for f in files:
        try:
            r = _sh(["git", "checkout", "--", f], repo)
            if r.returncode == 0:
                done.append(f)
            else:
                errs.append("%s: %s" % (f, (r.stderr or "")[:80]))
        except Exception as e:
            errs.append("%s: %s" % (f, str(e)[:80]))
    return {"ok": bool(done) and not errs, "reverted": done, "errors": errs}


def repair_hint(f2p_ok, p2p_fail, diff, max_diff=3000):
    """Prompt that tells the model EXACTLY what it broke and asks for a more minimal diff."""
    d = str(diff or "")
    if len(d) > max_diff:
        d = d[:max_diff // 2] + "\n...\n" + d[-max_diff // 2:]
    parts = []
    if f2p_ok:
        parts.append("Bug iz issue-a JE popravljen (ciljni test prolazi). To je dobro.")
    if p2p_fail:
        parts.append("ALI tvoja izmjena je SLOMILA %d test(ova) koji su prije bili zeleni:"
                     % len(p2p_fail))
        parts.append("\n".join("- " + str(x)[:120] for x in list(p2p_fail)[:6]))
    parts.append("TVOJ TRENUTNI DIFF (koji lomi):\n" + d)
    parts.append(
        "ZADATAK: napravi MINIMALNIJI diff koji:\n"
        "  1) zadrzava F2P zelen (bug ostaje popravljen),\n"
        "  2) ne dira ponasanje koje ti testovi provjeravaju,\n"
        "  3) mijenja SAMO nuzne linije (nema refaktora, nema brisanja zastite, nema preimenovanja).\n"
        "Vrati FILE/OLD/NEW blokove. OLD mora biti TACNO iz trenutnog fajla.")
    return "\n\n".join(parts)
