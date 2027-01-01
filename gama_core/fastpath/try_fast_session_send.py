"""Extracted from gama_harness (try_fast_session_send) into gama_core.fastpath.try_fast_session_send; live harness context resolved at call time."""


def try_fast_session_send(harness, text):
    """SESSION_SEND_FP_V1: 'send a message to session X: TEST' -> session_send (never wa_ask/number)."""
    h = harness
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    _nt4_session_send = h._nt4_session_send
    _re = h._re
    if _fastpath_off():
        return None
    t = str(text or "")
    _tf = _folda(t.lower())
    if not _re.search(r"\bsesij\w*|\bsession\b", _tf):
        return None
    if not _re.search(r"\b(posalji|poslaji|pošalji|posaljite|dodaj|ubaci|send|proslijedi)\b", _tf):
        return None
    sid = ""
    m = _re.search(r"sesij\w*\s*[:\-]?\s*[`'\"]?([A-Za-z0-9][A-Za-z0-9_.\-]{1,80})", t, _re.I)
    if m:
        sid = m.group(1).strip(".,:;`'\"")
    if not sid or _folda(sid.lower()) in ("posalji", "poruku", "sesiju", "tekstom", "tekst", "session"):
        return None
    msg = ""
    m3 = _re.search(r"(?:sa\s+tekstom|tekstom|tekst\s*[:\-])\s*(.+)$", t, _re.I)
    if m3:
        msg = m3.group(1).strip()
    if not msg:
        i = t.find(sid)
        msg = t[i + len(sid):].strip(" :.-–—") if i >= 0 else ""
        msg = _re.sub(r"^(?:tekst|tekstom|poruka|poruku)\s*[:\-]?\s*", "", msg, flags=_re.I)
    msg = msg.strip().strip('"').strip("'")
    msg = _re.sub(r"[.!?]+$", "", msg).strip()
    if not msg:
        return None
    r = _nt4_session_send({"sid": sid, "text": msg, "mode": "queue"})
    ok = bool(isinstance(r, dict) and r.get("ok"))
    say = ("Poslano u sesiju **%s** (mode queue): \"%s\"" % (sid, msg[:200])) if ok else \
          ("Nisam mogao poslati u sesiju %s: %s" % (sid, str((r or {}).get("err"))[:160]))
    return {"ok": ok, "say": say, "steps": 1, "fastpath": "session_send",
            "trajectory": [{"tool": "session_send", "args": {"sid": sid, "text": msg, "mode": "queue"}, "ok": ok}]}

