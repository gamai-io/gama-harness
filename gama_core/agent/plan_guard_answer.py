"""Extracted from gama_harness (_plan_guard_answer) into gama_core.agent.plan_guard_answer; live harness context resolved at call time."""


def _plan_guard_answer(harness, txt):
    """PLAN_GUARD_V2 (2026-10-22): deterministic plan; respects the EXPLICIT number of steps (N)."""
    _h = harness
    _PLAN_GENERIC_STEPS = _h._PLAN_GENERIC_STEPS
    _PLAN_IMPORT_STEPS = _h._PLAN_IMPORT_STEPS
    _PLAN_MIGRATION_STEPS = _h._PLAN_MIGRATION_STEPS
    _PLAN_TRAVEL_STEPS = _h._PLAN_TRAVEL_STEPS
    _folda = _h._folda
    _plan_guard_wanted = _h._plan_guard_wanted
    _plan_n_wanted = _h._plan_n_wanted
    try:
        if not _plan_guard_wanted(txt):
            return None
        _t = _folda(str(txt or "").lower())
        _goal = " ".join(str(txt or "").split())[:300]
        _n = _plan_n_wanted(txt) or 5
        if any(k in _t for k in ("migracij", "monolit", "mikroservis", "mikro servis")):
            _steps = list(_PLAN_MIGRATION_STEPS)
        elif (("uvoz" in _t or "uvoza" in _t or "dobavljac" in _t or "dobavlja" in _t)
                and ("rob" in _t or "appdb" in _t or "kalkulac" in _t or "faktur" in _t)):
            _steps = list(_PLAN_IMPORT_STEPS)
        elif any(k in _t for k in ("putovanj", "odmor", "izlet", "destinacij")):
            _steps = list(_PLAN_TRAVEL_STEPS)
        else:
            _steps = list(_PLAN_GENERIC_STEPS)
        while len(_steps) < _n:  # fill in with generic steps (without fake content)
            _steps.append(("Korak %d — nastavak izvrsavanja" % (len(_steps) + 1),
                           "Nastavi proces prema definisanom cilju, uz provjeru izlaza i dokaza za ovaj korak."))
        _steps = _steps[:_n]
        _low_steps = " ".join((h + " " + d) for h, d in _steps).lower()
        if "rollback" not in _low_steps:
            _steps[-1] = ("Rollback i provjera", "Definiši rollback (povrat na prethodno stanje) i provjeri da svaki korak ima izlaz/dokaz.")
        _lines = ["**Plan — %s**" % _goal, ""]
        for _i, (_h, _d) in enumerate(_steps, 1):
            _lines.append("%d. %s — %s" % (_i, _h, _d))
        _lines += ["", "**Provjera:** svaki korak ima izlaz/dokaz; plan se ne izvršava automatski bez odobrenja."]
        return {"ok": True, "say": "\n".join(_lines), "steps": len(_steps),
                "engine": "plan", "fastpath": "plan_guard",
                "trajectory": [{"tool": "plan", "args": {"goal": _goal, "n": _n}, "ok": True}]}
    except Exception:
        return None

