"""Extracted from gama_harness (gama_plan_verify); live harness context resolved at call time."""


def pv_dir(harness, ):
    """PV_DIR_V2 (2026-11-29): the folder must be WRITABLE; otherwise /tmp/gama_planverify_<uid>.
    Proof: on remote1/nodec test as `ubuntu` could not write to root-owned /opt/.../_planverify
    -> plan_verify was empty (3/6 instead of 9/9)."""
    h = harness
    PV_DIR = h.PV_DIR
    os = h.os
    try:
        os.makedirs(PV_DIR, exist_ok=True)
        if os.access(PV_DIR, os.W_OK):
            return PV_DIR
    except Exception:
        pass
    try:
        _p = os.path.join("/tmp", "gama_planverify_%d" % os.getuid())
        os.makedirs(_p, exist_ok=True)
        return _p
    except Exception:
        return "/tmp"


def pv_path(harness, sid):
    h = harness
    _pv_dir = h._pv_dir
    _re = h._re
    os = h.os
    return os.path.join(_pv_dir(), "%s.json" % _re.sub(r"[^\w.-]", "_", str(sid or "default"))[:80])


def pv_set_steps(harness, sid, steps):
    h = harness
    _pv_dir = h._pv_dir
    _pv_path = h._pv_path
    json = h.json
    os = h.os
    time = h.time
    try:
        _st = [str(x).strip()[:300] for x in (steps or []) if str(x).strip()][:20]
        if not _st:
            return False
        os.makedirs(_pv_dir(), exist_ok=True)
        _d = {"sid": str(sid or ""), "ts": time.time(), "steps": _st, "last": None}
        _p = _pv_path(sid)
        if os.path.isfile(_p):
            try:
                _old = json.load(open(_p, encoding="utf-8"))
                if _old.get("steps") == _st:
                    _d["last"] = _old.get("last")
            except Exception:
                pass
        tmp = _p + ".tmp"
        json.dump(_d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, _p)
        return True
    except Exception:
        return False


def pv_get(harness, sid):
    h = harness
    _pv_path = h._pv_path
    json = h.json
    os = h.os
    try:
        _p = _pv_path(sid)
        return json.load(open(_p, encoding="utf-8")) if os.path.isfile(_p) else {}
    except Exception:
        return {}


def pv_check(harness, step, traj):
    """Deterministicki dokaz za JEDAN korak plana. Vraca (ok, dokaz)."""
    h = harness
    _re = h._re
    os = h.os
    re = h.re
    try:
        _s = str(step or "")
        _sl = _s.lower()
        _tf = [t for t in (traj or []) if isinstance(t, dict)]
        _okt = [t for t in _tf if t.get("ok")]
        _cmds = []
        for _t in _tf:
            _a = _t.get("args") or _t.get("arg") or {}
            if isinstance(_a, dict):
                _c = str(_a.get("cmd") or _a.get("command") or "")
                if _c:
                    _cmds.append((_c, bool(_t.get("ok")),
                                  str((_t.get("out") or _t.get("out_tail") or ""))[:4000]))
        _paths = _re.findall(r"(/[\w./@+-]+\.[A-Za-z0-9]{1,8})", _s)
        if _paths:
            _miss = [q for q in _paths if not os.path.exists(q)]
            if not _miss:
                return True, "fajl(ovi) postoje: " + ", ".join(os.path.basename(q) for q in _paths[:3])
            if _re.search(r"(?i)(napravi|kreiraj|napisi|napi[sš]i|upisi|upi[sš]i|izvezi|export|sacuvaj)", _sl):
                return False, "nedostaje: " + ", ".join(os.path.basename(q) for q in _miss[:3])
        # (b) korak trazi test/verifikaciju
        if _re.search(r"(?i)(test|pytest|provjer|verifik|kompajl|compile|lint)", _sl):
            # folder does not exist. REAL evidence is required ("N passed", "no syntax") without error.
            _bad_re = r"(?i)(no such file|not found|traceback|error:|failed|no tests ran|usage:|cannot)"
            for _c, _ok, _o in _cmds:
                _ol = _o.lower()
                _is_t = bool(_re.search(r"(?i)(pytest|py_compile|unittest|npm test|go test|compile|lint)", _c))
                if not (_ok and _is_t):
                    continue
                if _re.search(_bad_re, _o):
                    continue
                if re.search(r"(?i)(\d+\s+passed|no syntax|compiled|compile ok|ok$)", _o) or (
                        "pytest" in _c.lower() and "passed" in _ol):
                    return True, "provjera prosla: " + _c[:70]
            return False, "nema uspjesne provjere (test/compile)"
        if _okt:
            _names = [str(t.get("tool") or "") for t in _okt]
            if _re.search(r"(?i)(procit|procita|analiz|pregled|mapiraj|izlistaj|grep|pretraz)", _sl):
                if any(_n in ("fs_read", "fs_grep", "fs_glob", "repo_map", "run", "shell") for _n in _names):
                    return True, "izvrseno citanje/pretraga (%d alata ok)" % len(_okt)
            return True, "izvrseno %d alata (npr. %s)" % (len(_okt), ", ".join(_names[:3]))
        return False, "nema nijednog uspjesnog alata"
    except Exception as e:
        return False, "greska provjere: %s" % str(e)[:80]


def pv_auto_steps(harness, text, sid):
    """PLAN_AUTO_V1: if the request has 2+ imperative steps, register them as a plan for verification.
    Does not invent a plan for ordinary chat — requires at least 2 distinct verbs/steps."""
    h = harness
    _PV_VERBS = h._PV_VERBS
    _pv_set_steps = h._pv_set_steps
    _re = h._re
    try:
        t = " ".join(str(text or "").split())
        if not (12 <= len(t) <= 1500):
            return 0
        _parts = [x.strip(" -\t") for x in _re.split(r"(?:\bi\s+onda\b|\bzatim\b|\bpa\b|\bnakon\s+toga\b|"
                                                      r"\bprvo\b|;|\n|(?<=[.!?])\s+)", t, flags=_re.I)]
        _steps = []
        for _p in _parts:
            _pl = _p.lower()
            if len(_p) >= 8 and any(_v in _pl for _v in _PV_VERBS):
                _steps.append(_p[:200])
        # dedupe po tekstu
        _steps = list(dict.fromkeys(_steps))[:8]
        if len(_steps) < 2:
            return 0
        _pv_set_steps(sid, _steps)
        return len(_steps)
    except Exception:
        return 0


def pv_run(harness, sid, out):
    """Check all plan steps against the trajectory; return dict or None if there is no plan."""
    h = harness
    _pv_check = h._pv_check
    _pv_get = h._pv_get
    _pv_path = h._pv_path
    json = h.json
    os = h.os
    time = h.time
    try:
        _d = _pv_get(sid)
        _steps = _d.get("steps") or []
        if not _steps:
            return None
        _traj = (out or {}).get("trajectory") or []
        _rows = []
        for _s in _steps:
            _ok, _ev = _pv_check(_s, _traj)
            _rows.append({"step": str(_s)[:160], "ok": bool(_ok), "evidence": _ev})
        _bad = [r for r in _rows if not r["ok"]]
        _res = {"ok": not _bad, "verified_steps": len(_rows) - len(_bad), "total": len(_rows),
                "unverified": len(_bad), "steps": _rows}
        try:
            _d["last"] = {"ts": time.time(), "result": _res}
            tmp = _pv_path(sid) + ".tmp"
            json.dump(_d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            os.replace(tmp, _pv_path(sid))
        except Exception:
            pass
        return _res
    except Exception:
        return None


