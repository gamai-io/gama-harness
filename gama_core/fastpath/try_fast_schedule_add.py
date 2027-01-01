"""Extracted from gama_harness (gama_try_fast_schedule_add); live harness context resolved at call time."""


def try_fast_schedule_add(harness, text):
    """SCHEDULE_ADD_FP_V1 (2026-10-21, T2_sys M08): 'schedule <time> <task>' -> REAL schedule add.
    Never a false 'Scheduled' without a write to _schedule.json."""
    h = harness
    _folda = h._folda
    _nt3_schedule = h._nt3_schedule
    _re = h._re
    log = h.log
    os = h.os
    re = h.re
    time = h.time
    try:
        # SCHEDULE_FP_DIRECT_V1: grounded (nas scheduler), ne zavisi od agent_first
        t = text if isinstance(text, str) else str(text)
        tf = _folda(t.lower())
        if not _re.search(r"\b(zakazi|zakazati|zakazite|schedule|podsjeti|podsjetite|remind|reminder)\b", tf):
            return None
        if _re.search(r"\b(lista|listu|prikazi|pokazi|pregled|koji|koje|ima li)\b", tf):
            return None
        now = time.time()
        day_off = None
        if re.search(r"\bprekosutra\b", tf):
            day_off = 2
        elif re.search(r"\bsutra\b", tf):
            day_off = 1
        elif re.search(r"\b(danas|danasnji)\b", tf):
            day_off = 0
        hh = mm = None
        m = re.search(r"\b(\d{1,2})[:.](\d{2})\b", tf)
        if m:
            hh = int(m.group(1)); mm = int(m.group(2))
        else:
            m = re.search(r"\b(?:u|at|oko)\s*(\d{1,2})(?:\s*(?:h|sati|casa))?\b(?!\s*(?:kom|dana|%))", tf)
            if m:
                hh = int(m.group(1)); mm = 0
        _rel = re.search(r"\bza\s+(\d+)\s*(min|minut\w*|h|sat\w*|dan\w*|dana)\b", tf)
        if _rel:
            _n = max(1, int(_rel.group(1)))
            _u = _rel.group(2)
            if _u.startswith("min"):
                at_ts = now + _n * 60
            elif _u.startswith("h") or _u.startswith("sat"):
                at_ts = now + _n * 3600
            else:
                at_ts = now + _n * 86400
        else:
            at_ts = None
        if day_off is None and hh is None and not _rel and not re.search(r"\bsvak\w+\s+(dan|sat)\b", tf):
            return None
        every = 86400
        _recur = False
        if re.search(r"\bsvak\w+\s+sat\b|\bsvakih?\s+(\d+)\s*(?:h|sat)", tf):
            every = 3600
            _recur = True
        elif re.search(r"\bsvak\w+\s+dan\b|\bdnevno\b|\bevery\b", tf):
            every = 86400
            _recur = True
        if day_off is None:
            day_off = 0
        base = time.localtime(now)
        if hh is None:
            hh, mm = 9, 0
        if at_ts is None:
            try:
                at_ts = time.mktime((base.tm_year, base.tm_mon, base.tm_mday + day_off,
                                     hh, mm, 0, 0, 0, -1))
            except Exception:
                return None
        if at_ts < now + 20:
            at_ts += 86400 if (hh is None) else 86400
        at_iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(at_ts))
        task = t
        for pat in (r"(?is)^\s*(molim\s+te\s+)?(zaka[\u017e\u017az]i|zakazati|zakazite|schedule|podsjeti(?:\s+me)?|podsjetite|remind(?:\s+me)?)\s*", ):
            task = re.sub(pat, "", task)
        task = re.sub(r"(?i)\b(prekosutra|sutra|danas|svak\w+\s+(?:dan|sat))\b", " ", task)
        task = re.sub(r"(?i)\bza\s+\d+\s*(?:min|minut\w*|h|sat\w*|dan\w*|dana)\b", " ", task)
        task = re.sub(r"\b\d{1,2}[:.]\d{2}\b", " ", task)
        task = re.sub(r"(?i)\b(?:u|at|oko)\s*\d{1,2}(?:\s*(?:h|sati|casa))?\b", " ", task)
        task = re.sub(r"(?i)\bza\b\s*$", " ", task)
        task = re.sub(r"(?i)^\s*(?:u|at|oko)\s+", "", task)
        task = re.sub(r"\s{2,}", " ", task).strip(" ,.;:-")
        if not task:
            return {"ok": False, "say": "Nisam zakazao: nedostaje zadatak. Npr: \"zakazi sutra 09:00 2+2\".",
                    "err": "no task", "steps": 0, "fastpath": "schedule_add", "trajectory": []}
        name = "auto-%s-%s" % (time.strftime("%Y%m%d-%H%M", time.localtime(at_ts)),
                               os.urandom(2).hex())
        _add = {"action": "add", "name": name, "text": task[:2000], "at": at_iso}
        if _recur:
            _add["every_s"] = every
        r = _nt3_schedule(_add)
        ok = bool(isinstance(r, dict) and r.get("ok"))
        if not ok:
            return {"ok": False, "say": "Nisam zakazao: %s" % str((r or {}).get("err"))[:200],
                    "err": str((r or {}).get("err"))[:200], "steps": 0, "fastpath": "schedule_add", "trajectory": []}
        job = (r.get("job") or {})
        _jid = str((r or {}).get("id") or (r or {}).get("name") or name)
        log("SCHEDULE_ADD_FP_V1: name=%s at=%s once=%s dedup=%s task=%s"
            % (_jid, at_iso, (not _recur), bool((r or {}).get("dedup")), task[:60]))
        _next_s = int((r or {}).get("next_in_s") or 0)
        if (r or {}).get("dedup"):
            _say = ("Već zakazano (**%s**) — isti zadatak i termin unutar 60s, nisam dodao duplikat."
                    % _jid)
        elif _recur:
            _say = ("Zakazano (**%s**): \"%s\" — prvo izvršenje **%s**, pa ponavljanje svakih %ss."
                    % (_jid, task[:200], at_iso.replace("T", " "), every))
        else:
            _say = ("Zakazano jednokratno (**%s**): \"%s\" — izvršava se **%s** (za ~%ss) i više se ne ponavlja."
                    % (_jid, task[:200], at_iso.replace("T", " "), max(0, _next_s)))
        return {"ok": True, "steps": 1, "fastpath": "schedule_add",
                "say": _say, "job": job, "job_id": _jid, "once": (not _recur),
                "dedup": bool((r or {}).get("dedup")),
                "trajectory": [{"tool": "schedule", "args": _add, "ok": True}]}
    except Exception as _e:
        log("SCHEDULE_ADD_FP_V1 greska: %s" % str(_e)[:150])
        return None


