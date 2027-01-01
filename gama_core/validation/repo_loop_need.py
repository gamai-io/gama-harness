"""Extracted from gama_harness (_repo_loop_need) into gama_core.validation.repo_loop_need; live harness context resolved at call time."""


def _repo_loop_need(harness, out, text):
    """REPO_LOOP_V1: return (reason, hint) when the task on the repo is NOT proven.

    Why: the SWE-bench sample showed that the agent often finishes its answer after a change without
    having run the tests (or ran them before the change, or they are red) — and then there is no proof.
    This continues the loop until the tests pass, with a hard deadline and a limited number of attempts.
    """
    h = harness
    _code_like = h._code_like
    _is_code_task = h._is_code_task
    _last_write_idx = h._last_write_idx
    _repo_changed_test_files = h._repo_changed_test_files
    _repo_loop_repo_dir = h._repo_loop_repo_dir
    _repo_loop_state = h._repo_loop_state
    os = h.os
    re = h.re
    try:
        # REPO_LOOP_OFF_BY_DEFAULT_V1 (2026-12-02): A/B na 17 SWE-bench zadataka — loop ON 7/17,
        if str(os.environ.get("GAMA_REPO_LOOP", "0")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if not isinstance(out, dict):
            return None
        if not (_is_code_task(str(text or "")) or _code_like(str(text or ""))):
            return None
        _traj = out.get("trajectory") or []
        _w = _last_write_idx(_traj)
        if _w < 0:
            return None
        _ti, _rc, _tail = _repo_loop_state(_traj)
        _low = _tail.lower()
        _is_repo = bool(_repo_loop_repo_dir(text, _traj))
        if _ti < 0:
            if not _is_repo:
                return None
            _tf = _repo_changed_test_files(_repo_loop_repo_dir(text, _traj))
            if _tf:
                return ("nisi pokrenuo testove poslije izmjene",
                        "Pokreni TACNO ove testove: `python -m pytest %s -q` (u korijenu repoa), "
                        "procitaj gresku i popravi dok ne prodju." % " ".join(_tf))
            return ("nisi pokrenuo testove poslije izmjene",
                    "Pokreni testove (npr. `python -m pytest -q` u korijenu repoa ili ciljni test fajl), "
                    "procitaj gresku i nastavi da popravljas.")
        if _ti < _w:
            return ("testovi su pokrenuti PRIJE zadnje izmjene",
                    "Pokreni testove PONOVO poslije zadnje izmjene i pokazi rezultat.")
        if _rc not in (0, None) or re.search(r"\b(\d+ failed|failed|error|traceback|no tests ran)\b", _low):
            return ("testovi padaju", ("Zadnji izlaz: %s" % _tail[-300:]).strip())
        return None
    except Exception:
        return None

