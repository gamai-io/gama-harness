# -*- coding: utf-8 -*-
"""ROOT_CAUSE_GATE_V1 (2026-12-04, iz DEFINITION_OF_DONE.md K4).

Dokaz da je izmjena POGODILA KORIJEN, a ne simptom:
  (a) **red-green**: izmjena mora promijeniti ishod testa. Ako test prolazi i PRIJE i POSLIJE
      izmjene, izmjena ne rjesava nista (ili je test vec bio zelen).
  (b) **coverage**: test mora izvrsiti IZMIJENJENE linije. IBM 2511.16858: medijana 1,0 vs <0,8
      odvaja prave od lazih patcheva.

NIKAD se ne koristi kao "test-refine" loop (literatura: refine pogorsava 25,5% -> 21,8%).

API:
    changed_lines(diff_text) -> {"file.py": set({1,2,3})}   # dodane linije u NOVOM fajlu
    coverage_for(repo, py, test_node, files, timeout=180) -> {"ok":bool, "covered":{file:set}, "err":str}
    grade(repo, py, test_node, diff_text, changed, before_failed, timeout=180) -> dict
        {"ok": bool, "why": str, "coverage_ratio": float, "uncovered_changed": [...]}
"""
import json
import os
import re
import subprocess


def changed_lines(diff_text):
    """Mapa fajl -> skup NOVIH linija koje je patch dodao (ili '-' oznacio kao dirane)."""
    out = {}
    cur = ""
    newno = 0
    for ln in str(diff_text or "").splitlines():
        if ln.startswith("+++ b/"):
            cur = ln[6:].strip()
            out.setdefault(cur, set())
            continue
        m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", ln)
        if m:
            newno = int(m.group(1))
            continue
        if not cur or not ln:
            continue
        if ln.startswith("+") and not ln.startswith("+++"):
            out[cur].add(newno)
            newno += 1
        elif ln.startswith("-") and not ln.startswith("---"):
            # obrisana linija: mjesto gdje se nešto promijenilo (novi fajl ima liniju newno)
            out[cur].add(newno)
        elif not ln.startswith("-"):
            newno += 1
    return {k: v for k, v in out.items() if v}


def coverage_for(repo, py, test_node, files, timeout=180):
    """Pokreni test sa coverage nad `files`; vrati izvrsene linije po fajlu."""
    try:
        import coverage  # noqa: F401
    except Exception:
        return {"ok": False, "err": "coverage nije instaliran", "covered": {}}
    covdir = os.path.join(repo, ".gama_cov")
    try:
        os.makedirs(covdir, exist_ok=True)
    except OSError:
        pass
    env = dict(os.environ)
    env["COVERAGE_FILE"] = os.path.join(covdir, "data")
    # PYTHONPATH: src/ layout (pytest repo) ili repo root — inace import koda puca pod coverage
    _pp = [repo]
    for _sd in ("src", "lib"):
        if os.path.isdir(os.path.join(repo, _sd)):
            _pp.insert(0, os.path.join(repo, _sd))
    env["PYTHONPATH"] = os.pathsep.join(_pp + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [py, "-m", "coverage", "run", "--branch", "--source=%s" % (os.path.join(repo, "src") if os.path.isdir(os.path.join(repo, "src")) else repo),
           "--omit=*/test_*,*/tests/*,*.gama_cov/*", "-m", "pytest", "-q", "--tb=no",
           "-p", "no:cacheprovider", test_node]
    try:
        subprocess.run(cmd, cwd=repo, capture_output=True, text=True, timeout=timeout, env=env)
        jpath = os.path.join(covdir, "json")
        subprocess.run([py, "-m", "coverage", "json", "-o", jpath, "--pretty-print"],
                       cwd=repo, capture_output=True, text=True, timeout=120, env=env)
        data = json.load(open(jpath, encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "err": str(e)[:150], "covered": {}}
    covered = {}
    root = os.path.abspath(repo)
    for fname, fd in (data.get("files") or {}).items():
        try:
            rel = os.path.relpath(os.path.abspath(fname), root).replace("\\", "/")
        except Exception:
            rel = fname
        rel = rel.replace("\\", "/").lstrip("./")
        if rel not in files:
            # COVERAGE_KEY_FALLBACK: coverage pise npr. "src/x.py", a diff daje "x.py" (i obrnuto)
            _alt = [k for k in files if k.endswith(rel) or rel.endswith("/" + k) or os.path.basename(k) == os.path.basename(rel)]
            if not _alt:
                continue
            rel = _alt[0]
        s = set(fd.get("executed_lines") or [])
        covered[rel] = s
    return {"ok": True, "covered": covered, "err": ""}


def grade(repo, py, test_node, diff_text, before_failed=True, timeout=180):
    """(a) red-green + (b) coverage izmijenjenih linija."""
    chg = changed_lines(diff_text)
    res = {"ok": True, "why": "", "coverage_ratio": None, "uncovered_changed": []}
    if not chg:
        res.update(ok=False, why="diff ne mijenja ni jednu izvornu liniju")
        return res
    if not before_failed:
        res.update(ok=False, why="test je prolazio i PRIJE izmjene (izmjena ne rjesava issue)")
        return res
    src = {f: v for f, v in chg.items() if not f.endswith("__init__.py")}
    if not src:
        src = chg
    cov = coverage_for(repo, py, test_node, set(src), timeout=timeout)
    if not cov.get("ok"):
        res["coverage_ratio"] = None
        res["why"] = "coverage nedostupan (%s) — samo red-green dokaz" % (cov.get("err") or "")[:60]
        return res
    tot = 0
    hit = 0
    unc = []
    for f, lines in src.items():
        ex = cov["covered"].get(f)
        if ex is None:
            continue
        for ln_no in lines:
            tot += 1
            if ln_no in ex:
                hit += 1
            else:
                unc.append("%s:%d" % (f, ln_no))
    if tot:
        res["coverage_ratio"] = round(hit / float(tot), 3)
        res["uncovered_changed"] = unc[:8]
        if res["coverage_ratio"] < 0.8:
            res["ok"] = False
            res["why"] = ("test ne izvrsava %d/%d izmijenjenih linija (pokrivenost %.2f) — "
                          "izmjena ne dira putanju koju issue opisuje"
                          % (len(unc), tot, res["coverage_ratio"]))
    return res
