"""Extracted from gama_harness (gama_phase_tick); live harness context resolved at call time."""


def phase_tick(harness, sid, traj, text=""):
    """PHASE_LOOP_V1 (2026-12-03, spec_loop): PLAN → LOCATE → EDIT → VERIFY → REPAIR.

    Returns (phase, hint_for_prompt) or (phase, ""), and remembers the phase per sid.
    The phase is computed from the trajectory (no LLM, ~0 ms):
      - PLAN:   no changes and no reading of target code
      - LOCATE: has reads/grep, no changes
      - EDIT:   has changes, test after the last change not run
      - VERIFY: test run after the last change and green
      - REPAIR: test after the last change red
    """
    h = harness
    _PHASE_STATE = h._PHASE_STATE
    _last_write_idx = h._last_write_idx
    _re = h._re
    _repo_loop_state = h._repo_loop_state
    time = h.time
    try:
        _sid = str(sid or "")
        _traj = traj or []
        _w = _last_write_idx(_traj)
        _ti, _rc, _tail = _repo_loop_state(_traj)
        _low = (_tail or "").lower()
        _reads = sum(1 for _t in _traj if isinstance(_t, dict)
                     and str(_t.get("tool")) in ("fs_read", "fs_grep", "fs_glob", "read_range"))
        if _w < 0:
            _ph = "PLAN" if _reads == 0 else "LOCATE"
        elif _ti < 0 or _ti < _w:
            _ph = "EDIT"
        elif _rc not in (0, None) or _re.search(r"\b(\d+ failed|failed|error|traceback)\b", _low):
            _ph = "REPAIR"
        else:
            _ph = "VERIFY"
        _prev = _PHASE_STATE.get(_sid, {}).get("phase")
        _PHASE_STATE[_sid] = {"phase": _ph, "ts": time.time()}
        if _ph == _prev:
            return _ph, ""
        _hints = {
            "PLAN": ("FAZA: PLAN. Ne mijenjaj kod. 1) U 2 linije: ocekivano vs stvarno ponasanje. "
                     "2) Napisi 2 moguca korijena sa `fajl:linija` i kako ces ih provjeriti. 3) Tek onda citaj."),
            "LOCATE": ("FAZA: LOCATE. Citaj ciljni fajl i NJEGOVE TESTOVE (grep ime funkcije -> fs_read oko pogotka). "
                       "Kada znas tacnu funkciju i liniju, predji na izmjenu."),
            "EDIT": ("FAZA: EDIT. Minimalna izmjena u funkciji koju si nasao (ne u frame-u gdje pukne). "
                     "Ne diraj testove. Odmah poslije izmjene pokreni VIDLJIVE testove modula."),
            "VERIFY": ("FAZA: VERIFY. Testovi su zeleni — provjeri da ponasanje iz issue-a stvarno radi "
                       "(npr. mali repro), pa zavrsi sa tacnim fajlom:linija i rc=0."),
            "REPAIR": ("FAZA: REPAIR. Test je crven. Ne ponavljaj istu izmjenu: procitaj assert, nadji odakle "
                       "dolazi pogresna vrijednost, promijeni pristup ako je potrebno."),
        }
        return _ph, _hints.get(_ph, "")
    except Exception:
        return "", ""


