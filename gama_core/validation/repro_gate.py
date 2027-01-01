"""Extracted from gama_harness (gama_repro_gate); live harness context resolved at call time."""


def repro_gate(harness, out, text, sid=""):
    """REPRO_GATE_V1 (2026-12-03, measured on agent X): the agent's repro must fail on base and pass after.

    Why: 51% of SWE failures are "partial fixes". Measured: this mechanism detects 4/5 of those
    (80%) at a cost of ~0.3-2 s and $0.0005, with 0 false alarms (all gold repros pass).
    Returns (reason, hint) or None. Does not use F2P/P2P/test_patch — it is blind.
    """
    h = harness
    _REPRO_SEEN = h._REPRO_SEEN
    _intent_allows = h._intent_allows
    _last_write_idx = h._last_write_idx
    _re = h._re
    _repo_from_text = h._repo_from_text
    _repo_py = h._repo_py
    log = h.log
    os = h.os
    shutil = h.shutil
    subprocess = h.subprocess
    time = h.time
    try:
        # REPRO_GATE_ON_V1 (2026-12-06): was off; measured catches 4/5 partial fixes.
        if str(os.environ.get("GAMA_REPRO_GATE", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if not _intent_allows("repro", text=text, sid=sid):
            return None
        if not isinstance(out, dict):
            return None
        # REPRO_BUGFIX_ONLY_V1 (21.12.2026): repro gate is for bug-fix (fix/fails/bug/issue).
        if not _re.search(r"(?i)(poprav\w*|isprav\w*|fix\w*|bug\w*|gre[sš]k\w*|error\w*|pada\w*|padne\b|ne radi|ne prolazi|regresij\w*|repro\w*|issue\b|debug\w*|fail\w*)", str(text or "")):
            return None
        try:
            import gama_evidence as _GEr
            _br = _GEr.get(sid)
            if _br and _GEr.has_edits(_br) and _GEr.green_test(_br):
                log("REPRO_GATE_SKIP_V1: bundle ima izmjenu + zelen test sid=%s" % str(sid or "")[:30])
                return None
        except Exception:
            pass
        _repo = _repo_from_text(str(text or "")) or os.environ.get("GAMA_PROJECT_DIR") or ""
        if not _repo or not os.path.isdir(_repo):
            return None
        _traj = out.get("trajectory") or []
        _cur = None
        for _t in _traj:
            if not isinstance(_t, dict):
                continue
            _a = _t.get("args") or {}
            _p = str(_a.get("path") or _a.get("file") or "")
            _c = str(_a.get("cmd") or _a.get("command") or "")
            for _cand in ([_p] if _p else []) + _re.findall(r"(\S*repro\S*\.py)", _c):
                if _cand and os.path.isfile(_cand if os.path.isabs(_cand) else os.path.join(_repo, _cand)):
                    _cur = _cand if os.path.isabs(_cand) else os.path.join(_repo, _cand)
        if not _cur:
            _w = _last_write_idx(_traj)
            if _w < 0:
                return None
            _code_w = False
            try:
                for _tw in _traj:
                    if not (isinstance(_tw, dict) and _tw.get("ok")):
                        continue
                    if str(_tw.get("tool") or "") not in ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "write_file", "file_put"):
                        continue
                    _pw = str((_tw.get("args") or {}).get("path") or (_tw.get("args") or {}).get("file") or "").lower()
                    if _pw.endswith((".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".c", ".h", ".cpp", ".cs", ".rb", ".php", ".sh", ".sql")):
                        _code_w = True
                        break
            except Exception:
                _code_w = True
            if not _code_w:
                return None
            _k = str(sid or "") + "|repro|nema"
            if _REPRO_SEEN.get(_k, 0) >= 1:
                return None
            _REPRO_SEEN[_k] = 1
            return ("nemas repro skriptu",
                    "Napisi minimalni `repro.py` (<=30 linija) koji na TRENUTNOM kodu pada zbog simptoma "
                    "iz issue-a (koristi samo javni API). Pokreni ga; ako pada — popravi kod dok ne prodje, "
                    "pa provjeri da na cistom (base) kodu ISTI repro pada. To je dokaz da si pogodio uzrok.")
        _py = _repo_py(_repo)
        _rel = os.path.relpath(_cur, _repo)
        _envr = dict(os.environ)
        _envr["PYTHONDONTWRITEBYTECODE"] = "1"   # inace stale .pyc (isti mtime) daje pogresan ishod
        _envr.pop("PYTEST_ADDOPTS", None)
        try:
            # REPRO_PYCACHE_FAST_V1 (21.12.2026): glob(**/__pycache__, recursive=True) is
            for _pc in {os.path.join(_repo, "__pycache__"), os.path.join(os.path.dirname(_cur), "__pycache__")}:
                if os.path.isdir(_pc):
                    shutil.rmtree(_pc, ignore_errors=True)
        except Exception:
            pass
        _t0 = time.time()
        _rc_work, _out_work, _ = 0, "", ""
        try:
            _work_script = _cur if (os.path.isabs(str(_rel)) or str(_rel).startswith("..")) else _rel
            _pr = subprocess.run([_py, _work_script], cwd=_repo, capture_output=True, text=True, timeout=60, env=_envr)
            _rc_work, _out_work = _pr.returncode, ((_pr.stdout or "") + (_pr.stderr or ""))[-600:]
        except Exception as _e:
            return None
        # REPRO_TRUE_BASE_V1 (P2): base = stvarni pre-edit snapshot iz evidence bundla (ne git archive
        try:
            import gama_evidence as _GEb
            _base = _GEb.ensure_base(sid, _repo) or _GEb.base_dir(sid)
            if not _base or not os.path.isdir(_base):
                log("REPRO_GATE_SKIP_V1: nema pravog base snapshot-a sid=%s" % str(sid or "")[:30])
                return None
            _bmeth = ((_GEb.get(sid) or {}).get("base") or {}).get("method")
            log("REPRO_GATE_BASE_V1: method=%s base=%s" % (_bmeth, _base))
        except Exception:
            return None
        _rel_base = _rel
        try:
            if os.path.isabs(str(_rel)) or str(_rel).startswith(".."):
                _rel_base = os.path.basename(str(_rel))
        except Exception:
            _rel_base = _rel
        try:
            _dst_repro = os.path.join(_base, _rel_base)
            os.makedirs(os.path.dirname(_dst_repro) or _base, exist_ok=True)
            # u base kopiji citati base fajlove (ne izmijenjeni work repo).
            _rsrc = ""
            try:
                with open(_cur, encoding="utf-8", errors="replace") as _rf:
                    _rsrc = _rf.read()
                if _repo and _repo in _rsrc:
                    _rsrc = _rsrc.replace(_repo, _base)
                    log("REPRO_GATE_ABS_REPLACED_V1: %s -> %s" % (_repo, _base))
            except Exception:
                _rsrc = ""
            if _rsrc:
                with open(_dst_repro, "w", encoding="utf-8") as _rf2:
                    _rf2.write(_rsrc)
            else:
                shutil.copyfile(_cur, _dst_repro)
            _pr2 = subprocess.run([_py, os.path.join(_base, _rel_base)], cwd=_base, capture_output=True,
                                  text=True, timeout=60, env=_envr)
            _rc_base, _out_base = _pr2.returncode, ((_pr2.stdout or "") + (_pr2.stderr or ""))[-400:]
        except Exception:
            return None
        _kr = str(sid or "") + "|repro|" + ("pada" if _rc_work != 0 else ("base_ok" if _rc_base == 0 else "ok"))
        if _REPRO_SEEN.get(_kr, 0) >= 1:
            return None
        _REPRO_SEEN[_kr] = 1
        if _rc_work != 0:
            log("REPRO_GATE_V1: repro PADA i poslije izmjene (rc=%d)" % _rc_work)
            return ("repro pada i poslije tvoje izmjene",
                    "Tvoj repro i dalje pada:\n%s\nPopravi UZROK (ne dodaj try/except), pa ponovi." % _out_work)
        if _rc_base == 0:
            log("REPRO_GATE_V1: repro prolazi i na base kodu -> nije reprodukovao bug")
            return ("repro ne reprodukuje bug",
                    "Tvoj repro prolazi i na netaknutom (base) kodu — ne dokazuje bug. Napravi repro koji "
                    "na base kodu pada zbog simptoma iz issue-a, pa ga pokreni na svojoj popravci.")
        log("REPRO_GATE_V1: OK (base rc=%d, work rc=0, %.1fs)" % (_rc_base, time.time() - _t0))
        return None
    except Exception:
        return None


