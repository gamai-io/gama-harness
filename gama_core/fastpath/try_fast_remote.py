"""Extracted from gama_harness (try_fast_remote) into gama_core.fastpath.try_fast_remote; live harness context resolved at call time."""


def try_fast_remote(harness, text):
    h = harness
    _fastcheck = h._fastcheck
    _fastpath_off = h._fastpath_off
    _re = h._re
    _typo_fix = h._typo_fix
    fleet_status = h.fleet_status
    log = h.log
    if _fastpath_off():
        return None
    try:
        t = _fastcheck(_typo_fix(text) or "").lower()
        if (("koliko" in t and ("ma\u0161in" in t or "masin" in t or "cvor" in t or "\u010dvor" in t or "node" in t))
                or ("flot" in t and ("koliko" in t or "broj" in t or "sve" in t or "status" in t
                                     or "koje" in t or "koji" in t or "popis" in t or "lista" in t))
                or (("koje" in t or "koji" in t) and ("masin" in t or "ma\u0161in" in t or "cvor" in t or "\u010dvor" in t))
                or _re.match(r"^\s*(gama\s+(who|nodes|fleet|remote)|who)\s*[.!?]*\s*$", t)):
            _fs = fleet_status() or {}
            res = _fs.get("cvorovi") or _fs.get("results") or {}
            ok = [k for k, v in res.items() if isinstance(v, dict) and v.get("ok")]
            act = _fs.get("active") or [k for k, v in res.items() if isinstance(v, dict) and not v.get("offline")]
            show = ok if len(ok) >= 5 else act
            if show:
                return {"ok": True, "say": "**GAMA remote \u2014 %d/%d \u010dvorova online:** %s" % (len(ok), len(act), ", ".join(show)),
                        "steps": 1, "fastpath": "remote", "trajectory": [{"tool": "fleet_status", "ok": True}]}
    except Exception as e:
        log("try_fast_remote greska: %s" % str(e)[:120])
    return None

