#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_swe_regress.py — baseline-diff regresijski gate za SWE popravke.

Standalone: samo stdlib, bez importa iz gama_harness.
API:
    snapshot(repo, tests, py=None, timeout=120, env_extra=None, runs=1) -> dict
    diff(before, after) -> list          # novi padovi + "MISSING: <nodeid>"
    quick_baseline(repo, changed_files, py=None, budget_s=120, runs=2) -> dict
    select_tests(repo, changed_files, cap=20) -> list[str]

Semantika:
  * snapshot["ok"] == True  -> pytest je stvarno pokrenut i rezultat je upotrebljiv.
  * snapshot["ok"] == False -> gate NISTA ne smije tvrditi (err objasnjava zasto).
  * runs >= 2 -> test koji mijenja ishod izmedju pokretanja ide u "flaky" i
    iskljucuje se iz "failing" (i iz zelenih skupova).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

__all__ = ["snapshot", "diff", "quick_baseline", "select_tests"]

_TAIL_CHARS = 4000
_SKIP_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", ".venv", "venv", ".tox", ".nox",
    ".eggs", "build", "dist", "node_modules", ".mypy_cache", ".pytest_cache",
    ".ruff_cache", "site-packages", ".idea", ".vscode",
}
_FAIL_RE = re.compile(r"^(FAILED|ERROR)\s+(\S+)")


def _find_py(repo, py=None):
    """py arg -> .gama_py u repou -> .venv/venv -> python3."""
    cand = None
    if py:
        cand = py
    else:
        gp = os.path.join(repo, ".gama_py")
        if os.path.isfile(gp):
            try:
                with open(gp, "r", encoding="utf-8", errors="replace") as fh:
                    cand = fh.read().strip()
            except OSError:
                cand = None
        if not cand:
            for name in (".venv", "venv"):
                for sub in (os.path.join("bin", "python"), os.path.join("Scripts", "python.exe")):
                    p = os.path.join(repo, name, sub)
                    if os.path.isfile(p):
                        cand = p
                        break
                if cand:
                    break
        if not cand:
            cand = shutil.which("python3") or "python3"
    if os.path.sep in cand or cand.startswith("."):
        if not os.path.isfile(cand) and shutil.which(cand) is None:
            return None
    return cand


def _env(repo, env_extra=None):
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    paths = [repo]
    src = os.path.join(repo, "src")
    if os.path.isdir(src):
        paths.append(src)
    env["PYTHONPATH"] = os.pathsep.join(paths)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    if env_extra:
        env.update({str(k): str(v) for k, v in env_extra.items()})
    return env


def _parse_failing(out):
    seen, res = set(), []
    for raw in out.splitlines():
        line = raw.strip()
        m = _FAIL_RE.match(line)
        if not m:
            continue
        nodeid = m.group(2).split(" - ")[0].strip()
        if nodeid and nodeid not in seen:
            seen.add(nodeid)
            res.append(nodeid)
    return res


def _run_pytest(py, repo, tests, timeout, env):
    """Jedno pokretanje; vraca (rc, out, err). Timeout -> killpg, rc=-9."""
    cmd = [py, "-m", "pytest", "-q", "--tb=no", "-rf",
           "-p", "no:cacheprovider", *tests]
    try:
        proc = subprocess.Popen(
            cmd, cwd=repo, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, errors="replace",
            start_new_session=True,
        )
    except (OSError, ValueError) as exc:
        return None, "", "ne mogu da pokrenem pytest: %s" % exc
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out or "", ""
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), 9)
        except OSError:
            try:
                proc.kill()
            except OSError:
                pass
        try:
            out, _ = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            out = ""
        return -9, out or "", "timeout"


def _collect_ids(py, repo, tests, timeout, env):
    """Node-id-evi koje pytest kolektuje (za MISSING detekciju)."""
    cmd = [py, "-m", "pytest", "--collect-only", "-q",
           "-p", "no:cacheprovider", *tests]
    try:
        proc = subprocess.run(
            cmd, cwd=repo, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, errors="replace",
            timeout=max(5, min(timeout, 60)),
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    ids = []
    for raw in (proc.stdout or "").splitlines():
        line = raw.strip()
        if "::" in line and not line.startswith(("ERROR", "FAILED", "=", "_")):
            ids.append(line.split(" - ")[0])
    return ids


def _summarize(rc, out, err, runs):
    """Zajednicka validacija jednog pokretanja."""
    low = out.lower()
    if err:
        return {"ok": False, "err": err}
    if rc in (4, 5):
        if "file or directory not found" in low:
            return {"ok": False, "err": "pytest: fajl ili direktorij nije nadjen"}
        if rc == 5:
            return {"ok": False, "err": "pytest rc=5: nema kolektovanih testova"}
        return {"ok": False, "err": "pytest rc=%d: greska u pozivu (usage error)" % rc}
    if "file or directory not found" in low:
        return {"ok": False, "err": "pytest: fajl ili direktorij nije nadjen"}
    if "no tests ran" in low:
        return {"ok": False, "err": "pytest: nema testova pokrenutih (no tests ran)"}
    if rc == 3:
        return {"ok": False, "err": "pytest rc=3: interni prekid"}
    if rc is not None and rc < 0:
        return {"ok": False, "err": "pytest prekinut signalom (rc=%d)" % rc}
    if rc not in (0, 1, 2):
        return {"ok": False, "err": "pytest rc=%s: neocekivan izlaz" % rc}
    return {"ok": True, "err": ""}


def snapshot(repo, tests, py=None, timeout=120, env_extra=None, runs=1):
    """Pokreni `tests` u `repo` i vrati mjerenje.

    dict: tests (kolektovani node-id-evi), failing, flaky, rc, sec, tail, ok, err
    """
    t0 = time.time()
    base = {
        "tests": [], "failing": [], "flaky": [], "rc": None,
        "sec": 0.0, "tail": "", "ok": False, "err": "",
    }
    if isinstance(tests, str):
        tests = [tests]
    tests = [str(t) for t in (tests or [])]
    if not tests:
        base["err"] = "nema testova"
        base["sec"] = round(time.time() - t0, 2)
        return base
    repo = os.path.abspath(repo)
    if not os.path.isdir(repo):
        base["err"] = "repo ne postoji: %s" % repo
        base["sec"] = round(time.time() - t0, 2)
        return base

    py = _find_py(repo, py)
    if not py:
        base["err"] = "python interpreter nije nadjen"
        base["sec"] = round(time.time() - t0, 2)
        return base

    try:
        runs = max(1, int(runs))
    except (TypeError, ValueError):
        runs = 1
    env = _env(repo, env_extra)
    per_timeout = float(timeout) / runs

    fail_sets, rc_list, tails, errs, outs = [], [], [], [], []
    for _ in range(runs):
        rc, out, err = _run_pytest(py, repo, tests, per_timeout, env)
        outs.append(out)
        rc_list.append(rc)
        tails.append(out[-_TAIL_CHARS:])
        errs.append(err)
        fail_sets.append(set(_parse_failing(out)))

    # validacija svakog pokretanja
    oks, err_msg = True, ""
    for i in range(runs):
        s = _summarize(rc_list[i], outs[i], errs[i], runs)
        if not s["ok"]:
            oks = False
            err_msg = s["err"]
            break

    failing = sorted(set.intersection(*fail_sets)) if len(fail_sets) > 1 else sorted(fail_sets[0])
    flaky = []
    if len(fail_sets) > 1:
        flaky = sorted(set().union(*fail_sets) - set.intersection(*fail_sets))

    collected = _collect_ids(py, repo, tests, timeout, env)
    rcs = [r for r in rc_list if isinstance(r, int)]
    rc_final = -9 if -9 in rcs else (max(rcs) if rcs else None)

    base.update({
        "tests": collected,
        "targets": tests,
        "failing": failing,
        "flaky": flaky,
        "rc": rc_final,
        "sec": round(time.time() - t0, 2),
        "tail": tails[-1] if tails else "",
        "ok": bool(oks),
        "err": err_msg,
        "py": py,
        "runs": runs,
    })
    return base


def diff(before, after):
    """Novi padovi: failing(after) - failing(before), + nestali testovi.

    Test koji je bio u before["tests"] a nema ga u after["tests"] (import/
    collection error) vraca se kao "MISSING: <nodeid>".
    """
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("diff trazi dva snapshot dict-a")
    if not after.get("ok"):
        raise ValueError("after snapshot nije validan: %s" % (after.get("err") or "?"))
    if not before.get("ok"):
        raise ValueError("before snapshot nije validan: %s" % (before.get("err") or "?"))

    before_fail = set(before.get("failing") or [])
    before_flaky = set(before.get("flaky") or [])
    after_fail = set(after.get("failing") or []) - set(after.get("flaky") or [])
    new = sorted(t for t in after_fail if t not in before_fail and t not in before_flaky)

    after_tests = set(after.get("tests") or [])
    missing = sorted(
        "MISSING: " + t for t in set(before.get("tests") or [])
        if "::" in t and t not in after_tests
    )
    return new + missing


def _module_name(repo, relpath):
    rel = relpath.replace(os.sep, "/")
    if not rel.endswith(".py"):
        return None
    rel = rel[:-3]
    for root in ("src/", "lib/", "./"):
        if rel.startswith(root):
            rel = rel[len(root):]
            break
    parts = [p for p in rel.split("/") if p]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) or None


def _walk_tests(repo):
    out = []
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        for fn in sorted(filenames):
            if not fn.endswith(".py"):
                continue
            if fn.startswith("test_") or fn.endswith("_test.py"):
                full = os.path.join(dirpath, fn)
                out.append(os.path.relpath(full, repo).replace(os.sep, "/"))
    return out


def select_tests(repo, changed_files, cap=20):
    """Izbor testova za izmijenjene fajlove: import-graph -> ime -> fallback."""
    repo = os.path.abspath(repo)
    changed = [c.replace(os.sep, "/") for c in (changed_files or [])]
    tests = _walk_tests(repo)
    tests_set = set(tests)
    picked, seen = [], set()

    # 1) import-graph
    for cf in changed:
        mod = _module_name(repo, cf)
        if not mod:
            continue
        pkg = mod.rsplit(".", 1)[0] if "." in mod else mod
        stem = mod.rsplit(".", 1)[-1]
        pats = [
            re.compile(r"^\s*import\s+%s(?:\.\w+)*\b" % re.escape(mod), re.M),
            re.compile(r"^\s*from\s+%s(?:\.\w+)*\s+import\b" % re.escape(mod), re.M),
            re.compile(r"^\s*from\s+%s\s+import\s+[^\n]*\b%s\b"
                       % (re.escape(pkg), re.escape(stem)), re.M),
        ]
        for tf in tests:
            if tf in seen:
                continue
            try:
                with open(os.path.join(repo, tf), "r", encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            if any(p.search(text) for p in pats):
                seen.add(tf)
                picked.append(tf)

    # 2) ime fajla
    for cf in changed:
        stem = os.path.splitext(os.path.basename(cf))[0]
        if stem in ("__init__", "conftest", "setup"):
            continue
        for tf in tests:
            if tf in seen:
                continue
            base = os.path.basename(tf)
            if base.startswith("test_") and stem in base:
                seen.add(tf)
                picked.append(tf)
        for full in glob.glob(os.path.join(repo, "**", "test_*%s*.py" % stem), recursive=True):
            rel = os.path.relpath(full, repo).replace(os.sep, "/")
            if rel in tests_set and rel not in seen:
                seen.add(rel)
                picked.append(rel)

    # 3) fallback: tests/ ili testing/
    if not picked:
        for d in ("tests", "testing"):
            root = os.path.join(repo, d)
            if not os.path.isdir(root):
                continue
            for tf in tests:
                if tf.startswith(d + "/") and tf not in seen:
                    seen.add(tf)
                    picked.append(tf)

    picked.sort()
    return picked[:max(1, int(cap))]


def quick_baseline(repo, changed_files, py=None, budget_s=120, runs=2):
    """Izaberi testove pa uzmi baseline snapshot u zadatom budzetu.

    Vraca snapshot dict + "selected" (lista izabranih testova).
    """
    try:
        runs = max(1, int(runs))
    except (TypeError, ValueError):
        runs = 1
    selected = select_tests(repo, changed_files)
    if not selected:
        return {
            "tests": [], "failing": [], "flaky": [], "rc": None,
            "sec": 0.0, "tail": "", "ok": False,
            "err": "nema testova", "selected": [], "runs": runs,
        }
    snap = snapshot(repo, selected, py=py, timeout=max(5.0, float(budget_s) / runs),
                    runs=runs)
    snap["selected"] = selected
    return snap


if __name__ == "__main__":  # pragma: no cover
    if len(sys.argv) < 3:
        print("upotreba: gama_swe_regress.py <repo> <test|changed_file> [...]")
        raise SystemExit(2)
    repo = sys.argv[1]
    args = sys.argv[2:]
    if any(a.endswith(".py") and not os.path.basename(a).startswith("test_")
           and "/test" not in a and "test_" not in os.path.basename(a) for a in args):
        snap = quick_baseline(repo, args, runs=2)
    else:
        snap = snapshot(repo, args, runs=2)
    print(json.dumps({k: v for k, v in snap.items() if k != "tail"},
                     ensure_ascii=False, indent=2))
