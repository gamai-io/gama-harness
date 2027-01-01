"""Extracted from gama_harness (_cascade_note) into gama_core.integrations.cascade_note; live harness context resolved at call time."""


def _cascade_note(harness, text, out):
    """VERIFY_CASCADE_V1: oznaci nepotvrdjene tvrdnje (ne blokira). Default OFF."""
    h = harness
    _cascade_mod = h._cascade_mod
    json = h.json
    os = h.os
    try:
        if str(os.environ.get("GAMA_VERIFY_CASCADE", "0")).strip().lower() not in ("1", "true", "on", "yes"):
            return
        if not isinstance(out, dict) or not out.get("ok"):
            return
        vc = _cascade_mod()
        if vc is None:
            return
        say = str(out.get("say") or "")
        if len(say) < 120:
            return
        ev = []
        for t in (out.get("trajectory") or [])[-8:]:
            try:
                blob = json.dumps(t, ensure_ascii=False, default=str)
            except Exception:
                blob = str(t)
            if blob:
                ev.append({"text": blob[:600], "source": "tool"})
        claims = vc.split_claims(say)[:8]
        if not claims:
            return
        res = vc.verify_claims(claims, evidence=ev)
        _cnt = res.get("counts") or {}
        _n = int(_cnt.get("claims") or len(claims))
        _sup = int(_cnt.get("supported") or 0)
        _ref = int(_cnt.get("refuted") or 0)
        _unk = int(_cnt.get("unknown") or 0)
        out["verify_cascade"] = {"claims": _n, "supported": _sup, "refuted": _ref,
                                 "unknown": _unk, "decision": res.get("decision")}
        if _ref > 0:
            out["say"] = say.rstrip() + "\n\n_Provjera: %d/%d tvrdnji u suprotnosti sa dokazima iz alata (ne blokira)._\n" % (_ref, _n)
    except Exception:
        pass

