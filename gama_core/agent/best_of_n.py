"""Extracted from gama_harness (gama_best_of_n); live harness context resolved at call time."""


def bon_n(harness, ):
    h = harness
    os = h.os
    try:
        n = int(os.environ.get("GAMA_BON", "1") or 1)
    except Exception:
        n = 1
    return max(1, min(3, n))


def bon_max_cost(harness, ):
    h = harness
    os = h.os
    try:
        return max(0.0, float(os.environ.get("GAMA_BON_MAX_COST", "0.25") or 0.25))
    except Exception:
        return 0.25


def bon_is_coding(harness, text):
    h = harness
    _re = h._re
    t = str(text or "")
    if not t:
        return False
    if _re.search(r"(?i)\b(pytest|fail_to_pass|pass_to_pass|unittest|npm\s+test|go\s+test|"
                  r"cargo\s+test|make\s+test|test_\w+\.py)\b", t):
        return True
    if _re.search(r"(?i)\b(def|class|function|funkcij\w*|metod\w*|refactor|bug|fix|implement|"
                  r"popravi|ispravi)\b", t) and _re.search(r"\.(?:py|js|ts|tsx|jsx|go|rs|java|c|cpp|h|sh|rb|php)\b|/[\w./-]+", t):
        return True
    return bool(_re.search(r"(?i)(?:/[\w./-]+|\b[\w./-]+)\.(?:py|js|ts|tsx|jsx|go|rs|java|sh|rb|php)\b", t))


def bon_copy_workdir(harness, src, idx, max_bytes=150 * 1024 * 1024):
    h = harness
    _BON_SKIP_DIRS = h._BON_SKIP_DIRS
    os = h.os
    shutil = h.shutil
    time = h.time
    base = os.path.join("/tmp", "gama_bon_%d_%d" % (int(time.time()), os.getpid()))
    dst = os.path.join(base, "v%d" % int(idx))
    os.makedirs(dst, exist_ok=True)
    copied = [0]
    def _ignore(_d, names):
        out = [n for n in names if n in _BON_SKIP_DIRS or n.endswith((".pyc", ".pyo"))]
        try:
            for n in names:
                if n in out:
                    continue
                p = os.path.join(_d, n)
                if os.path.isfile(p):
                    try:
                        sz = os.path.getsize(p)
                    except Exception:
                        sz = 0
                    if sz > 10 * 1024 * 1024 or (copied[0] + sz) > max_bytes:
                        out.append(n)
                    else:
                        copied[0] += sz
        except Exception:
            pass
        return out
    try:
        shutil.copytree(src, dst, ignore=_ignore, dirs_exist_ok=True)
    except Exception:
        try:
            os.makedirs(dst, exist_ok=True)
        except Exception:
            pass
    return dst


def bon_cleanup(harness, dst):
    h = harness
    os = h.os
    shutil = h.shutil
    try:
        shutil.rmtree(os.path.dirname(dst), ignore_errors=True)
    except Exception:
        pass


def bon_tree_sig(harness, root):
    h = harness
    _BON_SKIP_DIRS = h._BON_SKIP_DIRS
    hashlib = h.hashlib
    os = h.os
    sig = {}
    try:
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d not in _BON_SKIP_DIRS]
            for f in fn:
                if f.endswith((".pyc", ".pyo")):
                    continue
                p = os.path.join(dp, f)
                try:
                    st = os.stat(p)
                    with open(p, "rb") as fh:
                        h = hashlib.sha256(fh.read(200000)).hexdigest()[:16]
                    sig[os.path.relpath(p, root)] = (int(st.st_size), h)
                except Exception:
                    pass
    except Exception:
        pass
    return sig


def bon_diff(harness, base_sig, root):
    h = harness
    _bon_tree_sig = h._bon_tree_sig
    cur = _bon_tree_sig(root)
    added = changed = removed = delta = 0
    for k, v in cur.items():
        b = base_sig.get(k)
        if b is None:
            added += 1
            delta += int(v[0])
        elif b != v:
            changed += 1
            delta += abs(int(v[0]) - int(b[0]))
    for k in base_sig:
        if k not in cur:
            removed += 1
    return {"changed": changed + added + removed, "added": added,
            "removed": removed, "delta_bytes": delta}


def bon_test_cmd(harness, text):
    h = harness
    _re = h._re
    m = _re.search(r"(?m)(?:^|\s)((?:python3?\s+-m\s+pytest|pytest|npm\s+test|go\s+test|"
                   r"cargo\s+test|make\s+test)\b[^\n`\"']{0,200})", str(text or ""))
    if not m:
        return ""
    _c = m.group(1).strip()
    if _re.search(r"[;&|<>`$\n\r()\\]", _c):
        return ""
    return _c


def bon_run_tests(harness, root, cmd, timeout):
    h = harness
    _re = h._re
    subprocess = h.subprocess
    if not cmd:
        return None
    try:
        import shlex as _shx
        _c = str(cmd).strip()
        if _re.search(r"[;&|<>`$\n\r()\\]", _c):  # BON_CMD_INJECTION_GUARD_V1
            return {"rc": -1, "passed": 0, "failed": 1, "err": "unsafe test command rejected"}
        _argv = _shx.split(_c)
        if not _argv or _argv[0] not in ("python", "python3", "pytest", "npm", "go", "cargo", "make"):
            return {"rc": -1, "passed": 0, "failed": 1, "err": "unsupported test command"}
        p = subprocess.run(_argv, shell=False, cwd=root, capture_output=True, text=True,
                           timeout=max(5, int(timeout)))
        out = (p.stdout or "") + "\n" + (p.stderr or "")
        mp = _re.search(r"(\d+)\s+passed", out)
        mf = _re.search(r"(\d+)\s+failed", out)
        rc = p.returncode
        return {"rc": rc,
                "passed": int(mp.group(1)) if mp else (1 if rc == 0 else 0),
                "failed": int(mf.group(1)) if mf else (0 if rc == 0 else 1),
                "out_tail": " ".join(out.split())[-300:]}
    except Exception as e:
        return {"rc": -1, "passed": 0, "failed": 1, "err": str(e)[:160]}


def bon_score(harness, baseline_tests, tests, diff, ok):
    """Veca vrijednost = bolja varijanta: fail_to_pass, pass_to_pass, minimalan diff."""
    h = harness
    f2p = p2p = passed = 0
    test_ok = bool(ok)
    if baseline_tests and tests:
        f2p = max(0, int(baseline_tests.get("failed") or 0) - int(tests.get("failed") or 0))
        p2p = max(0, min(int(baseline_tests.get("passed") or 0), int(tests.get("passed") or 0)))
        passed = int(tests.get("passed") or 0)
        test_ok = int(tests.get("failed") or 0) == 0
    d = diff if isinstance(diff, dict) else {}
    return (f2p, p2p, passed, 1 if test_ok else 0,
            -int(d.get("changed") or 0), -int(d.get("delta_bytes") or 0), 1 if ok else 0)


def bon_run(harness, text, sid=None, max_steps=30, model=None):
    """BEST_OF_N_V1: opt-in (GAMA_BON>1). Return winning out or None (default behavior).

    BON_EXPERIMENTAL_V1 (2026-12-13, red team): variants work in a /tmp/gama_bon_* COPY, and
    winning diff is NEVER applied to src — so `ok=True` was false, and work was lost.
    Until fixed (apply diff to src + verification), require EXPLICIT GAMA_BON_APPLY=1.
    """
    h = harness
    _BON_TLS = h._BON_TLS
    _BUDGET_TLS = h._BUDGET_TLS
    _MISSING = h._MISSING
    _RUN_AGENT_CORE = h._RUN_AGENT_CORE
    _WT_TLS = h._WT_TLS
    _bon_cleanup = h._bon_cleanup
    _bon_copy_workdir = h._bon_copy_workdir
    _bon_diff = h._bon_diff
    _bon_is_coding = h._bon_is_coding
    _bon_max_cost = h._bon_max_cost
    _bon_n = h._bon_n
    _bon_run_tests = h._bon_run_tests
    _bon_score = h._bon_score
    _bon_test_cmd = h._bon_test_cmd
    _bon_tree_sig = h._bon_tree_sig
    _budget_begin = h._budget_begin
    _budget_state = h._budget_state
    _cwd_effective = h._cwd_effective
    log = h.log
    os = h.os
    time = h.time
    if str(os.environ.get("GAMA_BON_APPLY", "0")).strip().lower() not in ("1", "true", "on", "yes"):
        return None
    n = _bon_n()
    if n <= 1 or not _bon_is_coding(text):
        return None
    if getattr(_BON_TLS, "active", False):
        return None
    src = _cwd_effective()
    if not os.path.isdir(src):
        return None
    try:
        max_total = float(os.environ.get("GAMA_BON_MAX_SECONDS", "180") or 180)
    except Exception:
        max_total = 180.0
    max_total = max(10.0, min(180.0, max_total))
    cost_cap = _bon_max_cost()
    test_cmd = _bon_test_cmd(text)
    t0 = time.time()
    spent = 0.0
    variants = []
    baseline_tests = None
    _BON_TLS.active = True
    try:
        for i in range(n):
            if (time.time() - t0) >= max_total * 0.85 or spent >= cost_cap:
                break
            dst = _bon_copy_workdir(src, i)
            base_sig = _bon_tree_sig(dst)
            if test_cmd and baseline_tests is None:
                baseline_tests = _bon_run_tests(dst, test_cmd, max(10, int(max_total * 0.25)))
            _bu0 = _budget_state()
            _bp0 = getattr(_BUDGET_TLS, "precheck", _MISSING)
            _prev_wt = getattr(_WT_TLS, "dir", _MISSING)
            try:
                _budget_begin()
            except Exception:
                pass
            try:
                _BON_TLS.active = True
                _WT_TLS.dir = dst
                _vtxt = str(text) + "\n\n[RADNI FOLDER: %s — radi relativno u ovom folderu.]" % dst
                out = _RUN_AGENT_CORE(_vtxt, sid=(str(sid or "bon") + "-bon%d" % i),
                                      max_steps=max_steps, model=model)
            except Exception as _be:
                out = {"ok": False, "say": "bon%d error: %s" % (i, str(_be)[:160]),
                       "steps": 0, "trajectory": []}
            finally:
                try:
                    if _prev_wt is _MISSING:
                        try:
                            delattr(_WT_TLS, "dir")
                        except Exception:
                            pass
                    else:
                        _WT_TLS.dir = _prev_wt
                except Exception:
                    pass
                try:
                    _bu1 = _budget_state()
                    spent += max(0.0, float(_bu1[0] or 0) - float(_bu0[0] or 0))
                    _BUDGET_TLS.spent_usd, _BUDGET_TLS.tokens, _BUDGET_TLS.calls = _bu0
                    if _bp0 is _MISSING:
                        try:
                            delattr(_BUDGET_TLS, "precheck")
                        except Exception:
                            pass
                    else:
                        _BUDGET_TLS.precheck = _bp0
                except Exception:
                    pass
            tests = _bon_run_tests(dst, test_cmd, max(10, int(max_total * 0.25))) if test_cmd else None
            diff = _bon_diff(base_sig, dst)
            sc = _bon_score(baseline_tests, tests, diff, bool(out.get("ok")))
            variants.append({"i": i, "out": out, "score": sc, "diff": diff,
                             "tests": tests, "dir": dst})
    finally:
        _BON_TLS.active = False
    if not variants:
        return None
    win = max(variants, key=lambda v: v["score"])
    for v in variants:
        if v is not win:
            _bon_cleanup(v["dir"])
    _bon_cleanup(win["dir"])
    res = dict(win["out"]) if isinstance(win["out"], dict) else {"ok": False, "say": str(win["out"])}
    res["bon"] = {"n": len(variants), "chosen": int(win["i"]),
                  "scores": [{"i": v["i"], "score": list(v["score"]),
                              "diff": v["diff"],
                              "tests": (v["tests"] or {})} for v in variants],
                  "seconds": round(time.time() - t0, 1), "spent_usd": round(spent, 6)}
    log("BEST_OF_N_V1: n=%d chosen=%d scores=%s %.1fs" % (
        len(variants), win["i"], [v["score"] for v in variants], time.time() - t0))
    return res


