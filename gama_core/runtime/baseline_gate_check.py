"""Extracted from gama_harness (gama_baseline_gate_check); live harness context resolved at call time."""


def baseline_gate_check(harness, out, text, sid=""):
    """Return (new_failures, hint) if the change introduced failures the baseline did not have."""
    h = harness
    _BASELINE_STATE = h._BASELINE_STATE
    _repo_py = h._repo_py
    log = h.log
    os = h.os
    try:
        if str(os.environ.get("GAMA_BASELINE_GATE", "0")).strip().lower() in ("0", "false", "off", "no"):
            return None
        _st = _BASELINE_STATE.get(str(sid or "")) or {}
        if not isinstance(out, dict) or not _st.get("ok"):
            return None
        _repo = _st.get("repo") or ""
        _tests = list(_st.get("tests") or [])
        _before = set(_st.get("failing") or [])
        _traj = out.get("trajectory") or []
        _changed = []
        for _t in _traj:
            if not isinstance(_t, dict) or not _t.get("ok"):
                continue
            if str(_t.get("tool")) in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch"):
                _a = _t.get("args") or {}
                _p = str(_a.get("path") or _a.get("file") or "")
                if _p.endswith(".py"):
                    _changed.append(_p)
        if not _changed:
            return None
        try:
            import gama_testsel as _ts
            _sel2 = _ts.select(_repo, _changed, cap=int(os.environ.get("GAMA_BASELINE_TESTS", "3") or 3))
            for _t2 in (_sel2.get("tests") or []):
                if _t2 not in _tests:
                    _tests.append(_t2)
        except Exception:
            pass
        import gama_swe_regress as _rg
        _after = _rg.snapshot(_repo, _tests, py=_repo_py(_repo), runs=1,
                              timeout=float(os.environ.get("GAMA_BASELINE_T", "120") or 120))
        if not _after.get("ok"):
            return None
        _new = [x for x in (_after.get("failing") or []) if x not in _before]
        if not _new:
            return None
        log("BASELINE_GATE_V1: %d NOVIH padova (prije %d, poslije %d)"
            % (len(_new), len(_before), len(_after.get("failing") or [])))
        _hint = ("Pokreni i popravi tacno ove testove (bili su zeleni prije tvoje izmjene):\n  "
                 + "\n  ".join(_new[:6])
                 + "\nKomanda: `python -m pytest <test> -q`. Ako je pad posljedica namjerne promjene "
                   "ponasanja, reci to eksplicitno; inace vrati staro ponasanje.")
        return _new, _hint
    except Exception:
        return None


