"""Extracted from gama_harness (gama_failstreak_fallback); live harness context resolved at call time."""


def failstreak_fallback(harness, text, traj=None, sid=None):
    """FAILSTREAK_BEST_EFFORT_V1 (2026-11-15): when 5 tools fail, give the best answer from
    what DID succeed + memory, or clearly say what failed. Never a silent 'I give up'."""
    h = harness
    _brain_recall = h._brain_recall
    _has_dsml = h._has_dsml
    _re = h._re
    llm_chat = h.llm_chat
    try:
        _ok_bits, _bad_bits = [], []
        for t in (traj or [])[-12:]:
            _n = str(t.get("tool") or t.get("name") or "")
            if t.get("ok"):
                _rt = t.get("result") if isinstance(t.get("result"), dict) else {}
                _r = str(t.get("out_tail") or _rt.get("out") or _rt.get("content") or _rt.get("text")
                         or _rt.get("say") or t.get("out") or t.get("say") or "")
                _r = _r[:500].replace("\n", " ")
                if _r:
                    _ok_bits.append("- %s: %s" % (_n, _r))
            else:
                _bad_bits.append("- %s: %s" % (_n, str(t.get("err") or "")[:120]))
        _mem = ""
        try:
            _mem = _brain_recall(str(text), k=3)
        except Exception:
            _mem = ""
        _parts = _ok_bits[-4:]
        if _mem:
            _parts.append("MEMORIJA:\n" + _mem)
        if _bad_bits:
            _parts.append("PALO:\n" + "\n".join(_bad_bits[-5:]))
        _ctx = "\n".join(_parts)
        # FAILSTREAK_ACTION_GUARD_V1 (2026-11-27): for an ACTION ("make a PDF...") the model must not
        # answer "I can't ... the data contains" — that is a false refusal. Action goes to
        if _re.match(r"(?i)^\s*(napravi|napisi|napi\u0161i|sastavi|pripremi|posalji|po\u0161alji|zakazi|zaka\u017ei|"
                     r"popravi|pokreni|obrisi|obri\u0161i|prebaci|kopiraj|premesti|instaliraj|deploy|kreiraj|"
                     r"upisi|upi\u0161i|dodaj|izbrisi)\b", str(text or "")):
            _miss = "; ".join(x.replace("- ", "") for x in _bad_bits[-3:]) or "no tool succeeded"
            return {"ok": False, "verified": False,
                    "say": ("I did not finish the task. Failed: %s.\n\nSay `continue` for another attempt or "
                            "simplify the request." % _miss),
                    "steps": len(traj or []), "trajectory": traj or [], "failstreak": True,
                    "engine": "failstreak_action"}
        _r = llm_chat([{"role": "system", "content": "Odgovori kratko na bosanskom, koristeci SAMO date podatke. Ako podaci nisu dovoljni, reci tacno sta nedostaje. Bez izmisljanja."},
                       {"role": "user", "content": "PITANJE: %s\n\nPODACI:\n%s" % (str(text)[:800], _ctx[:2500])}], timeout=40)
        _s = str(((_r or {}).get("message") or {}).get("content") or "").strip()
        if _s and not _has_dsml(_s):
            return {"ok": False, "say": _s, "steps": len(traj or []), "trajectory": traj or [],
                    "engine": "failstreak_best_effort", "verified": False, "partial": True}
    except Exception:
        pass
    try:
        _bad = ", ".join(sorted({str(t.get("tool") or t.get("name") or "?") for t in (traj or [])[-5:] if not t.get("ok")})) or "nepoznato"
    except Exception:
        _bad = "nepoznato"
    return {"ok": False, "say": "Nisam dosao do odgovora — palo je: %s. Reci drugaciji pristup ili pojasni cilj." % _bad,
            "steps": len(traj or []), "trajectory": traj or [], "failstreak": True}


