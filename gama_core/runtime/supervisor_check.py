"""Extracted from gama_harness (_supervisor_check) into gama_core.runtime.supervisor_check; live harness context resolved at call time."""


def _supervisor_check(harness, sid, text, out, traj):
    """SUPERVISOR_V1: ONE cheap review BEFORE final. Returns dict fragments for `out` or None.

    done -> None (let through); continue -> {"_sup_next": "...", "_sup_reason": "..."} so the caller
    continues (max 2); blocked -> {"ok": False, "sup_blocked": True, ...}; fail-open -> None.
    """
    h = harness
    _supervisor_call = h._supervisor_call
    _supervisor_parse = h._supervisor_parse
    _supervisor_summary = h._supervisor_summary
    log = h.log
    os = h.os
    try:
        _tr = traj if traj else (out or {}).get("trajectory") or []
        if not isinstance(out, dict) or out.get("stopped") or out.get("delegated"):
            return None
        _issue, _changed, _tlast = _supervisor_summary(text, out)
        _prompt = ("ISSUE:\n%s\n\nIZMIJENJENO:\n%s\n\nZADNJI TEST:\n%s\n\n"
                   "Verdikt: done ako je issue zaista rijesen sa dokazom, continue ako se jos MOZE raditi sada, "
                   "blocked ako treba covjek/okruzenje. Vrati JSON." % (_issue, _changed, _tlast[:600]))
        _raw = _supervisor_call(_prompt, timeout=float(os.environ.get("GAMA_SUPERVISOR_S", "20") or 20))
        _d, _err = _supervisor_parse(_raw)
        if not _d:
            log("SUPERVISOR_V1 fail-open: %s sid=%s" % (_err, str(sid or "")[:30]), "warn")
            return {"_sup_verdict": "error", "_sup_err": _err}
        _v = str(_d.get("verdict")).lower()
        _reason = " ".join(str(_d.get("reason") or "").split())[:300]
        _next = " ".join(str(_d.get("next") or "").split())[:400]
        log("SUPERVISOR_V1 verdict=%s sid=%s %s" % (_v, str(sid or "")[:30], _reason[:120]))
        if _v == "done":
            return {"_sup_verdict": "done", "_sup_reason": _reason}
        if _v == "continue":
            return {"_sup_verdict": "continue", "_sup_reason": _reason, "_sup_next": _next or "Nastavi i dovrsi zadatak."}
        return {"_sup_verdict": "blocked", "ok": False, "sup_blocked": True,
                "_sup_reason": _reason,
                "say": ("Zadatak nije dovršen (supervisor): " + (_reason or "blokirano") + "\n"
                        + ("Sljedeće: " + _next + "\n\n" if _next else "\n")
                        + str((out or {}).get("say") or ""))[:4000]}
    except Exception as _e:
        log("SUPERVISOR_V1 skip: %s" % str(_e)[:140], "warn")
        return None

