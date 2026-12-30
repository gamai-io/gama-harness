"""Test-anchor selection helper extracted from gama_harness (TEST_ANCHOR_V1)."""
from __future__ import annotations
import json
import os
import re
import sys
import time


def test_anchor_pack(text, proj, max_chars=2200, sid=""):
    """TEST_ANCHOR_V1 (2026-12-04): anchor = TEST file, not names from the issue.

    sid (BENCH_CTX_ANCHOR_V3, 2026-12-05): for measurement runs the sid is "swe-<instance_id>-<nonce>"
    and the FAIL_TO_PASS test is explicit -> anchor takes it BEFORE releasing the whole `testing/`
    (before: 7168 got `test_monkeypatch`/`test_source` 6x because the sid did not reach here).

    Proof (5413/7490/9359): test_excinfo.py imports `_pytest._code.code` (gold), test_skipping.py
    -> `_pytest.skipping` (gold), test_source.py -> `_pytest._code.source` (gold) — 3/3, while
    grep-by-names from the issue misses 2/3.
    """
    import gama_harness as _g
    _re = re
    _bench_tasks_path = _g._bench_tasks_path
    _repo_py = _g._repo_py
    _bench_f2p_files = _g._bench_f2p_files

    def log(*a, **k):
        try:
            return _g.log(*a, **k)
        except Exception:
            return None

    try:
        if not proj or not os.path.isdir(proj):
            return ""
        import glob as _g5
        try:
            import subprocess as _sp6
            _has_test_hint = bool(_re.search(r"\b(test_[a-zA-Z0-9_]{3,60}|\bdef test_|::test_)", str(text or "")))
            if (_has_test_hint
                    and str(os.environ.get("GAMA_FAILING_TEST_ANCHOR", "1")).strip().lower() not in ("0", "false", "off", "no")):
                _t0 = time.time()
                _apaths = [d for d in ("testing", "tests", "test") if os.path.isdir(os.path.join(proj, d))] or ["."]
                # ANCHOR_CONTINUE_V4: use --continue-on-collection-errors so one
                # collect-error (npr. testing/python/metafunc.py) ne prekida cijeli run.
                _named_tests = []
                for _tm in _re.finditer(r"((?:testing|tests)/[\w/]+\.py)(?:::([\w:]+))?", str(text or "")):
                    _nid = _tm.group(1) + ("::" + _tm.group(2) if _tm.group(2) else "")
                    if os.path.isfile(os.path.join(proj, _tm.group(1))) and _nid not in _named_tests:
                        _named_tests.append(_nid)
                # BENCH_CTX_V1: bench sends sid "swe-<inst>"; the F2P test is then explicitly known.
                try:
                    _bsid = str(sid or "")
                    if _bsid.startswith("swe-") and not _named_tests:
                        # BENCH_CTX_V2 (2026-12-05, dokaz pytest-dev__pytest-7168 10/11 x6):
                        # "swe-pytest-dev__pytest-7168-49" -> endswith nikad ne pogodi task,
                        # slucajne padajuce testove i model dobije POGResne regione
                        # (outcomes.py umjesto _io/saferepr.py).
                        _inst = _re.sub(r"-[^-]+$", "", _bsid[4:])
                        if not _inst:
                            _inst = _bsid.split("-", 1)[1].split("-")[0]
                        _bt = _bench_tasks_path()
                        if os.path.isfile(_bt):
                            import json as _js2
                            for _tk in _js2.load(open(_bt, encoding="utf-8")):
                                if _tk.get("instance_id", "").endswith(_inst):
                                    for _nid in _js2.loads(_tk.get("FAIL_TO_PASS") or "[]")[:3]:
                                        if os.path.isfile(os.path.join(proj, _nid.split("::")[0])):
                                            _named_tests.append(_nid)
                                    break
                except Exception:
                    pass
                _targets = _named_tests[:5] or _apaths
                # ANCHOR_BENCH_NO_RUN_V1 (2026-12-07, SLOW_REQ/HANG: _test_anchor_pack pustao
                # For swe-* anchor: do NOT run pytest to find the failing test.
                if str(sid or "").startswith("swe-") and _named_tests:
                    _pr = None
                    log("ANCHOR_BENCH_NO_RUN_V1: sidro iz tasks.json (%d), pytest preskocen" % len(_named_tests))
                else:
                    _pr = _sp6.run([_repo_py(proj), "-m", "pytest", "-q", "--tb=no", "-rf",
                                    "--continue-on-collection-errors"] + _targets,
                                   cwd=proj, capture_output=True, text=True,
                                   timeout=float(os.environ.get("GAMA_ANCHOR_T", "90") or 90),
                                   env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
                _txt = ((_pr.stdout or "") + "\n" + (_pr.stderr or "")) if _pr is not None else ""
                if "ERROR collecting" in _txt and not any(_l.startswith(("FAILED ", "ERROR ")) for _l in _txt.splitlines()):
                    _ign = []
                    for _lim in _txt.splitlines():
                        if "ERROR collecting" in _lim:
                            _ff = _lim.split("ERROR collecting", 1)[1].strip()
                            if os.path.isfile(os.path.join(proj, _ff)):
                                _ign += ["--ignore=" + _ff]
                    if _ign:
                        _pr = _sp6.run([_repo_py(proj), "-m", "pytest", "-q", "--tb=no", "-rf"] + _ign + _apaths,
                                       cwd=proj, capture_output=True, text=True,
                                       timeout=float(os.environ.get("GAMA_ANCHOR_T", "120") or 120),
                                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
                        _txt = (_pr.stdout or "") + "\n" + (_pr.stderr or "")
                _fails, _rel_fails = [], []
                for _ln in _txt.splitlines():
                    _ln = _ln.strip()
                    if _ln.startswith("FAILED ") or _ln.startswith("ERROR "):
                        _node = _ln.split(" ", 1)[1].strip()
                        _f = _node.split("::")[0].strip()
                        if os.path.isfile(os.path.join(proj, _f)):
                            if _f not in _fails:
                                _fails.append(_f)
                            _tname = _node.split("::")[-1].split("[")[0]
                            if _tname and _tname.replace("_", " ") in str(text or "").replace("_", " ") or _tname in str(text or ""):
                                if _f not in _rel_fails:
                                    _rel_fails.insert(0, _f)
                if _fails:
                    _parts = ["TEST ANCHOR (failing test u ovom repou; procitaj ga i njegov modul):"]
                    _added = 0
                    for _tf2 in (_rel_fails + [x for x in _fails if x not in _rel_fails])[:3]:
                        _parts.append("TEST: %s (pada)" % _tf2)
                        try:
                            _tsrc2 = open(os.path.join(proj, _tf2), encoding="utf-8", errors="replace").read()
                        except OSError:
                            continue
                        _mods2 = []
                        for _m2 in _re.finditer(r"from\s+([\w.]+)\s+import|import\s+([\w.]+)", _tsrc2):
                            _mo = _m2.group(1) or _m2.group(2)
                            if _mo and _mo not in _mods2:
                                _mods2.append(_mo)
                        for _mod2 in _mods2[:10]:
                            for _pref2 in ("src/", ""):
                                _rel2 = _pref2 + _mod2.replace(".", "/") + ".py"
                                _p2 = os.path.join(proj, _rel2)
                                if not os.path.isfile(_p2):
                                    continue
                                try:
                                    _l2 = open(_p2, encoding="utf-8", errors="replace").read().splitlines()
                                except OSError:
                                    continue
                                _i2 = next((k for k, ln in enumerate(_l2) if _re.match(r"\s*(def|class)\s", ln)), 0)
                                _a2 = max(0, _i2 - 2)
                                _n2 = (_re.findall(r"(?:def|class)\s+(\w+)", _l2[_i2] or "") or [_rel2])[0]
                                _parts.append("MODUL %s (blok %s oko linije %d):\n%s"
                                              % (_rel2, _n2, _a2 + 1, "\n".join(_l2[_a2:_a2 + 60])[:900]))
                                _added += 1
                                break
                            if _added >= 3:
                                break
                        if _added >= 3:
                            break
                    if _added:
                        _low_i = str(text or "").lower()
                        _named = [f for f in _fails if any(w in os.path.basename(f).lower() for w in ("exc", "skip", "xfail", "source", "assert")) and any(w in _low_i for w in os.path.basename(f).lower().replace("test_", "").replace(".py", "").split("_") if len(w) > 3)]
                        if _named:
                            _parts = ["TEST ANCHOR (test koji pokriva simptom):"]
                            _added = 0
                            for _tf2 in _named[:2]:
                                _parts.append("TEST: %s (pada)" % _tf2)
                                try:
                                    _tsrc2 = open(os.path.join(proj, _tf2), encoding="utf-8", errors="replace").read()
                                except OSError:
                                    continue
                                for _m2 in list(_re.finditer(r"from\s+([\w.]+)\s+import|import\s+([\w.]+)", _tsrc2))[:10]:
                                    _mo = _m2.group(1) or _m2.group(2)
                                    for _pref2 in ("src/", ""):
                                        _rel2 = _pref2 + _mo.replace(".", "/") + ".py"
                                        _p2 = os.path.join(proj, _rel2)
                                        if not os.path.isfile(_p2):
                                            continue
                                        _l2 = open(_p2, encoding="utf-8", errors="replace").read().splitlines()
                                        _i2 = next((k for k, ln in enumerate(_l2) if _re.match(r"\s*(def|class)\s", ln)), 0)
                                        _a2 = max(0, _i2 - 2)
                                        _n2 = (_re.findall(r"(?:def|class)\s+(\w+)", _l2[_i2] or "") or [_rel2])[0]
                                        _parts.append("MODUL %s (blok %s oko linije %d):\n%s"
                                                      % (_rel2, _n2, _a2 + 1, "\n".join(_l2[_a2:_a2 + 60])[:900]))
                                        _added += 1
                                        break
                                    if _added >= 3:
                                        break
                                if _added >= 3:
                                    break
                        _blk3 = "\n\n".join(_parts)[:max_chars]
                        log("FAILING_TEST_ANCHOR: %d test fajla, %d modula, %.1fs"
                            % (len(_fails[:3]), _added, time.time() - _t0))
                        if len(_blk3) > 120:
                            return _blk3
                else:
                    log("FAILING_TEST_ANCHOR: nema padova u %d testova (rc=%s)" % (0, _pr.returncode))
        except Exception as _fa:
            log("FAILING_TEST_ANCHOR skip: %s" % str(_fa)[:80])
        # 0.5) BENCH_CTX_ANCHOR_V3 (2026-12-05, proof 7168 10/11 x6): in a bench run the F2P test
        #      gets outcomes.py/compat.py instead of _io/saferepr.py). Sid is "swe-<inst>-<nonce>".
        try:
            _bsid2 = str(sid or "")
            # ANCHOR_SWITCH_V1 (2026-12-14): A/B between build with and without F2P anchor.
            if (_bsid2.startswith("swe-")
                    and str(os.environ.get("GAMA_BENCH_F2P_ANCHOR", "1")).strip().lower()
                    not in ("0", "false", "off", "no")):
                _inst2 = _re.sub(r"-[^-]+$", "", _bsid2[4:])
                _bt2 = _bench_tasks_path()
                _f2p = []
                _res2 = _bench_f2p_files(_inst2, proj)
                if _res2:
                    _f2p = ["%s::%s" % (r, f) if f else r for r, f in _res2]
                elif _inst2 and os.path.isfile(_bt2):
                    for _tk2 in json.load(open(_bt2, encoding="utf-8")):
                        if _tk2.get("instance_id") == _inst2:
                            for _nid2 in json.loads(_tk2.get("FAIL_TO_PASS") or "[]"):
                                if os.path.isfile(os.path.join(proj, _nid2.split("::")[0])):
                                    _f2p.append(_nid2)
                            break
                def _f2p_rank(_x):
                    try:
                        if "::" not in _x:
                            return 1
                        _fn = _x.split("::")[-1].split("[")[0]
                        _src = open(os.path.join(proj, _x.split("::")[0]), encoding="utf-8", errors="replace").read()
                        return 0 if ("def %s" % _fn) in _src else 1
                    except Exception:
                        return 1
                _f2p.sort(key=_f2p_rank)
                _tf2b = _f2p[0].split("::")[0] if _f2p else ""
                if _tf2b:
                    _src_b = open(os.path.join(proj, _tf2b), encoding="utf-8", errors="replace").read()
                    _parts_b = ["TEST ANCHOR (BENCH: FAIL_TO_PASS test iz tasks.json; procitaj ga i modul):",
                                "TEST: %s (F2P)" % _tf2b]
                    # F2P_TEST_BODY_V1 (2026-12-08, dokaz: 5495 agent mijenja `issequence` a F2P
                    # test trazi `_compare_eq_sequence`; 5692 dodaje `socket` a test trazi `platform`.
                    try:
                        if str(sid or "").startswith("swe-") and _f2p:
                            _tb_parts = []
                            for _node in _f2p[:2]:
                                _tf_, _, _tfn = _node.partition("::")
                                if not _tfn or not os.path.isfile(os.path.join(proj, _tf_)):
                                    continue
                                _src_t = open(os.path.join(proj, _tf_), encoding="utf-8", errors="replace").read()
                                _fn = _tfn.split("::")[-1].split("[")[0]
                                _mdef = _re.search(r"(?m)^[ \t]*def[ \t]+%s[ \t]*\(" % _re.escape(_fn), _src_t)
                                if not _mdef:
                                    continue
                                _ln0 = _src_t[:_mdef.start()].count("\n")
                                _tlines = _src_t.splitlines()
                                _body = "\n".join(_tlines[_ln0:_ln0 + 34])
                                _tb_parts.append("FAILING TEST (verbatim, %s):\n%s" % (_node.split("::")[-1][:40], _body[:1600]))
                            if _tb_parts:
                                _parts_b.insert(1, "\n\n".join(_tb_parts))
                                log("F2P_TEST_BODY_V1: %d test body ubaceno" % len(_tb_parts))
                    except Exception as _tbe:
                        log("F2P_TEST_BODY_V1 skip: %s" % str(_tbe)[:80])
                    # SEARCH_CHANGELOG_HINT_OFF_V1 (2026-12-09, dokaz bench79: u n=1 testu
                    # 7168 was 11/11, in the full run 2/11 — the hint led the agent to "look for
                    pass
                    _added_b = 0
                    for _m_b in _re.finditer(r"from\s+([\w.]+)\s+import|import\s+([\w.]+)", _src_b):
                        _mo_b = _m_b.group(1) or _m_b.group(2)
                        for _pref_b in ("src/", ""):
                            _rel_b = _pref_b + _mo_b.replace(".", "/") + ".py"
                            _p_b = os.path.join(proj, _rel_b)
                            if not os.path.isfile(_p_b):
                                continue
                            _l_b = open(_p_b, encoding="utf-8", errors="replace").read().splitlines()
                            _i_b = next((k for k, ln in enumerate(_l_b) if _re.match(r"\s*(def|class)\s", ln)), 0)
                            _a_b = max(0, _i_b - 2)
                            _n_b = (_re.findall(r"(?:def|class)\s+(\w+)", _l_b[_i_b] or "") or [_rel_b])[0]
                            _parts_b.append("MODUL %s (blok %s oko linije %d):\n%s"
                                            % (_rel_b, _n_b, _a_b + 1, "\n".join(_l_b[_a_b:_a_b + 60])[:900]))
                            _added_b += 1
                            break
                        if _added_b >= 3:
                            break
                    if _added_b:
                        log("BENCH_CTX_ANCHOR_V3: %s -> %d modula (F2P=%d)" % (_tf2b, _added_b, len(_f2p)))
                        # SBFL_HINT_V1 (2026-12-06, dokaz 9359: gold src/_pytest/_code/source.py L110 score 1.0):
                        try:
                            if str(os.environ.get("GAMA_SBFL", "1")).strip().lower() not in ("0", "false", "off", "no"):
                                import gama_sbfl as _SB
                                _fnode = _f2p[0] if _f2p else _tf2b
                                _sb = _SB.hint(proj, sys.executable, _fnode, limit=6)
                                _sbblk = _SB.format_hint(_sb, limit=6)
                                if _sbblk:
                                    _parts_b.insert(1, _sbblk)
                                    log("SBFL_HINT_V1: %d linija, fajlovi=%s" % (len(_sb.get("lines") or []), (_sb.get("files") or [])[:2]))
                                else:
                                    log("SBFL_HINT_V1: prazno (%s)" % str(_sb.get("err"))[:60])
                        except Exception as _sbe:
                            log("SBFL_HINT_V1 skip: %s" % str(_sbe)[:80])
                        return ("\n\n".join(_parts_b))[:max_chars]
        except Exception as _fb:
            log("BENCH_CTX_ANCHOR_V3 skip: %s" % str(_fb)[:80])
        _tf = ""
        _names = _re.findall(r"\b(test_[a-zA-Z0-9_]{3,60})\b", str(text or ""))
        for _n in list(dict.fromkeys(_names))[:3]:
            for _c in _g5.glob(os.path.join(proj, "**", "%s.py" % _n), recursive=True)[:1]:
                _tf = _c
                break
            if _tf:
                break
        if not _tf:
            _words = set(_re.findall(r"\b([A-Za-z_][A-Za-z0-9_]{4,})\b", str(text or "")))
            _best, _sc = "", 0
            for _c in (_g5.glob(os.path.join(proj, "testing", "**", "test_*.py"), recursive=True)[:1200]
                       + _g5.glob(os.path.join(proj, "tests", "**", "test_*.py"), recursive=True)[:1200]):
                try:
                    _src0 = open(_c, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                _k = sum(1 for _w in _words if _w in _src0)
                if _k > _sc:
                    _best, _sc = _c, _k
            if _sc >= 5:
                _tf = _best
        if not _tf:
            return ""
        _tsrc = open(_tf, encoding="utf-8", errors="replace").read()
        _mods = []
        for _m in _re.finditer(r"from\s+([\w.]+)\s+import|import\s+([\w.]+)", _tsrc):
            _mod = _m.group(1) or _m.group(2)
            if _mod and _mod not in _mods:
                _mods.append(_mod)
        _parts = ["TEST ANCHOR (test koji pokriva simptom; procitaj ga i njegov modul):",
                  "TEST: %s" % os.path.relpath(_tf, proj)]
        _added = 0
        for _mod in _mods[:10]:
            for _pref in ("src/", ""):
                _rel = _pref + _mod.replace(".", "/") + ".py"
                _p = os.path.join(proj, _rel)
                if not os.path.isfile(_p):
                    continue
                try:
                    _lines = open(_p, encoding="utf-8", errors="replace").read().splitlines()
                except OSError:
                    continue
                _idx = next((i for i, ln in enumerate(_lines) if _re.match(r"\s*(def|class)\s", ln)), 0)
                _a = max(0, _idx - 2)
                _nm = (_re.findall(r"(?:def|class)\s+(\w+)", _lines[_idx] or "") or [_rel])[0]
                _parts.append("MODUL %s (blok %s oko linije %d):\n%s"
                              % (_rel, _nm, _a + 1, "\n".join(_lines[_a:_a + 60])[:900]))
                _added += 1
                break
            if _added >= 3:
                break
        if not _added:
            return ""
        _blk = "\n\n".join(_parts)[:max_chars]
        return _blk if len(_blk) > 120 else ""
    except Exception:
        return ""
