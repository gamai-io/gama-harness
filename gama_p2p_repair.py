# -*- coding: utf-8 -*-
"""P2P_REPAIR_V1 (2026-12-05, dokaz 7490): F2P zelen ali P2P crven -> patch dira PREVISE.

Mjereno: agent je popravio bug (F2P 2/2) ali izmjena je prekrsila zatecene testove (P2P False).
Prava ispravka je MINIMALNA izmjena koja zadovoljava F2P i ne dira nista drugo.

Ovaj modul popravlja gresku "vrati unazad PAZI:
  1. sacuvaj diff prije izmjene (baseline)
  2. ako P2P padne -> `git stash`-uj (ili: revert files iz diffa)
  3. daj modelu tacno KOJE testove je slomio + diff koji je slomio
  4. trazi MINIMALNIJI diff

API:
    snapshot(repo) -> {"ref": str, "diff": str}      # stanje prije/polje
    changed_files(diff) -> [path]
    revert(repo, diff) -> {"ok": bool, "reverted": [...]}   # vrati fajlove iz diffa
    repair_hint(f2p_ok, p2p_fail, diff) -> str       # prompt za model
"""
import os
import re
import subprocess


def _sh(cmd, cwd, timeout=120):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def snapshot(repo):
    """Trenutni diff (samo kod, bez test fajlova)."""
    try:
        d = _sh(["git", "diff", "HEAD", "--", "*.py"], repo).stdout or ""
    except Exception:
        d = ""
    return {"diff": d, "repo": repo}


def changed_files(diff):
    """Fajlovi u diffu (bez test fajlova)."""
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
    """Vrati fajlove na HEAD verziju (samo navedene; bez test fajlova)."""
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
    """Prompt koji modelu kaze TACNO sto je slomio i trazi minimalniji diff."""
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
