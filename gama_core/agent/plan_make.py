"""Extracted from gama_harness (gama_plan_make); live harness context resolved at call time."""


def plan_make(harness, sid, text):
    """PLAN_MODE_V1: deterministic plan artifact (goal, steps, files, risks, DoD)."""
    h = harness
    PLANS_DIR = h.PLANS_DIR
    _PLAN_BY_SID = h._PLAN_BY_SID
    _PLAN_BY_SID_LOCK = h._PLAN_BY_SID_LOCK
    _plan_path = h._plan_path
    _plans_prune = h._plans_prune
    _pv_set_steps = h._pv_set_steps
    _re = h._re
    log = h.log
    os = h.os
    time = h.time
    import datetime as _dt
    try:
        _plans_prune()
    except Exception:
        pass
    _pid = "plan-%s-%s" % (_dt.datetime.now().strftime("%Y%m%d-%H%M%S"), os.urandom(3).hex())
    _goal = " ".join(str(text or "").split())[:400] or "(bez teksta)"
    _steps = []
    _raw = [s.strip(" -\t") for s in _re.split(r"[\n;]+|(?<=[.!?])\s+", str(text or "")) if s.strip(" -\t")]
    for _s in _raw[:8]:
        if len(_s) < 6:
            continue
        _steps.append(_s[:220])
    if len(_steps) < 3:
        _steps = [
            "Procitati relevantne fajlove i potvrditi trenutno stanje (read-only).",
            "Definisati tacan opseg izmjene i fajlove koje treba dirati.",
            "Predloziti izmjene (diff/plan) bez izvrsavanja write alata.",
            "Verifikovati plan (testovi, komande, dokazi) i traziti odobrenje.",
        ]
    _files = sorted(set(_re.findall(r"(?:/[\w.@+-]+){2,}(?:\.[A-Za-z0-9]{1,8})?|\b[\w.-]+\.(?:py|js|ts|tsx|json|md|sh|ps1|html|css|yml|yaml|sql)\b", str(text or ""))))[:12]
    _lines = [
        "# Plan %s" % _pid, "",
        "- **Sesija:** `%s`" % str(sid),
        "- **Kreirano:** %s" % _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "- **Mod:** plan (bez pisanja i akcija)", "",
        "## Cilj", "", _goal, "",
        "## Koraci", "",
    ]
    try:
        _pv_set_steps(sid, _steps)
    except Exception:
        pass
    for _i, _s in enumerate(_steps, 1):
        _lines.append("%d. %s" % (_i, _s))
    _lines += ["", "## Fajlovi", ""]
    _lines += (["- `%s`" % _f for _f in _files] if _files else ["- (nije navedeno; utvrditi citanjem)"])
    _lines += ["", "## Rizici", "",
               "- Nejasni dijelovi zahtjeva mogu promijeniti obim.",
               "- Izmjene bez citanja stvarnog koda mogu biti pogresne.",
               "- Write alati su blokirani u plan modu (potrebno odobrenje za act).", "",
               "## Definition of Done", "",
               "- Svi navedeni koraci izvrseni i verifikovani dokazom.",
               "- Testovi/komande prolaze (ili je odstupanje objasnjeno).",
               "- Nema tajni u izlazu; promjene su minimalne i ciljane.", ""]
    try:
        os.makedirs(PLANS_DIR, exist_ok=True)
        _tmp = _plan_path(_pid) + ".tmp"
        with open(_tmp, "w", encoding="utf-8") as _f:
            _f.write("\n".join(_lines))
        os.replace(_tmp, _plan_path(_pid))
    except Exception as _e:
        log("PLAN_MODE_V1: upis plana pao: %s" % str(_e)[:140], "error")
        return {"ok": False, "err": "plan write: %s" % str(_e)[:140]}
    try:
        with _PLAN_BY_SID_LOCK:
            _PLAN_BY_SID[str(sid or "")[:120]] = {"plan_id": _pid, "path": _plan_path(_pid),
                                                   "ts": time.time()}
            if len(_PLAN_BY_SID) > 500:
                _old = sorted(_PLAN_BY_SID.items(), key=lambda kv: float((kv[1] or {}).get("ts") or 0))
                for _k, _v in _old[:max(0, len(_PLAN_BY_SID) - 500)]:
                    _PLAN_BY_SID.pop(_k, None)
    except Exception:
        pass
    return {"ok": True, "plan_id": _pid, "path": _plan_path(_pid)}


