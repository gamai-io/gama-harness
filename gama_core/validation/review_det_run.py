"""Extracted from gama_harness (gama_review_det_run); live harness context resolved at call time."""


def review_det_run(harness, text, timeout=60):
    h = harness
    _re = h._re
    _review_count_pytest = h._review_count_pytest
    _review_run_tool = h._review_run_tool
    _review_target = h._review_target
    os = h.os
    shutil = h.shutil
    sys = h.sys
    tgt = _review_target(text)
    traj = []
    lines = []
    _empty_tests = {"passed": 0, "failed": 0, "error": 0, "skipped": 0, "collected": 0}
    if not tgt:
        lines.append("- Cilj: nije provjereno (nema konkretnog fajla/foldera u zahtjevu)")
        lines.append("- py_compile: nije provjereno (nema cilja)")
        lines.append("- ruff: nije provjereno (nema cilja)")
        lines.append("- mypy: nije provjereno (nema cilja)")
        lines.append("- pytest: nije provjereno (nema cilja)")
        return {"target": None, "block": "DETERMINISTICKI NALAZI:\n" + "\n".join(lines),
                "tests": _empty_tests, "trajectory": traj, "degraded": True}
    cwd = tgt if os.path.isdir(tgt) else (os.path.dirname(tgt) or os.getcwd())
    lines.append("- Cilj: %s" % tgt)
    if os.path.isdir(tgt):
        ok, o, e, rc, to = _review_run_tool([sys.executable, "-m", "compileall", "-q", tgt], cwd, timeout=timeout)
        traj.append({"tool": "py_compile", "args": {"target": tgt, "mode": "compileall"}, "ok": ok})
        lines.append("- py_compile: %s" % ("OK" if ok else ("TIMEOUT" if to else "FAIL")))
        if not ok:
            lines.append("  " + "\n  ".join((e or o or "").strip().splitlines()[:12]))
    elif tgt.endswith((".py", ".pyw")):
        ok, o, e, rc, to = _review_run_tool([sys.executable, "-m", "py_compile", tgt], cwd, timeout=timeout)
        traj.append({"tool": "py_compile", "args": {"target": tgt}, "ok": ok})
        lines.append("- py_compile: %s" % ("OK" if ok else ("TIMEOUT" if to else "FAIL")))
        if not ok:
            lines.append("  " + "\n  ".join((e or o or "").strip().splitlines()[:12]))
    else:
        lines.append("- py_compile: nije provjereno (cilj nije .py/dir)")
    ruff = shutil.which("ruff")
    if not ruff:
        lines.append("- ruff: nije provjereno (nema ruff)")
        traj.append({"tool": "ruff", "args": {"target": tgt}, "ok": False, "not_run": True, "skipped": "not_installed"})
    else:
        ok, o, e, rc, to = _review_run_tool([ruff, "check", tgt, "--output-format", "concise", "--no-cache"], cwd, timeout=timeout)
        findings = [ln for ln in (o or e or "").splitlines() if _re.search(r":\d+:\d+:", ln)]
        traj.append({"tool": "ruff", "args": {"target": tgt}, "ok": (not to), "rc": rc,
                     "findings": len(findings)})
        lines.append("- ruff: %s" % ("TIMEOUT" if to else "%d nalaza" % len(findings)))
        if findings:
            lines.append("  " + "\n  ".join(findings[:20]))
    mypy = shutil.which("mypy")
    if not mypy:
        lines.append("- mypy: nije provjereno (nema mypy)")
        traj.append({"tool": "mypy", "args": {"target": tgt}, "ok": False, "not_run": True, "skipped": "not_installed"})
    elif not (os.path.isdir(tgt) or tgt.endswith((".py", ".pyw"))):
        lines.append("- mypy: nije provjereno (cilj nije .py/dir)")
    else:
        ok, o, e, rc, to = _review_run_tool([mypy, tgt, "--ignore-missing-imports", "--no-error-summary", "--no-color-output"], cwd, timeout=timeout)
        nerr = len(_re.findall(r"error:", (o or "") + (e or ""), _re.I))
        traj.append({"tool": "mypy", "args": {"target": tgt}, "ok": (not to), "rc": rc, "errors": nerr})
        lines.append("- mypy: %s" % ("TIMEOUT" if to else "%d gresaka" % nerr))
    testfiles = []
    if os.path.isfile(tgt):
        if _re.search(r"(^test_.*\.py$|.*_test\.py$)", os.path.basename(tgt)):
            testfiles = [tgt]
    elif os.path.isdir(tgt):
        try:
            for root, _dirs, files in os.walk(tgt):
                for fn in files:
                    if (fn.startswith("test_") and fn.endswith(".py")) or fn.endswith("_test.py"):
                        testfiles.append(os.path.join(root, fn))
                if len(testfiles) > 200:
                    break
        except Exception:
            pass
    if not testfiles:
        lines.append("- pytest: nije provjereno (nema pytest testova)")
        traj.append({"tool": "pytest", "args": {"target": tgt}, "ok": False, "not_run": True, "skipped": "no_tests"})
        tests = _empty_tests
    else:
        _pt = int(os.environ.get("GAMA_REVIEW_PYTEST_TIMEOUT", "60") or 60)
        ok, o, e, rc, to = _review_run_tool([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", tgt], cwd, timeout=_pt)
        tests = _review_count_pytest(o)
        traj.append({"tool": "pytest", "args": {"target": tgt}, "ok": (not to), "rc": rc, "tests": tests})
        if to:
            lines.append("- pytest: TIMEOUT (%ss)" % _pt)
        else:
            lines.append("- pytest: %d passed, %d failed, %d error, %d skipped (collected=%d) [iz pytest izlaza]"
                         % (tests["passed"], tests["failed"], tests["error"], tests["skipped"], tests["collected"]))
            if not ok:
                tail = (o or e or "").strip().splitlines()[-15:]
                if tail:
                    lines.append("  " + "\n  ".join(tail))
    return {"target": tgt, "block": "DETERMINISTICKI NALAZI:\n" + "\n".join(lines),
            "tests": tests, "trajectory": traj, "degraded": False}


