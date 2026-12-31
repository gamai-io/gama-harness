"""Extracted from gama_harness (gama_session_recap_build); live harness context resolved at call time."""


def session_recap_build(harness, sid):
    """SESSION_RECAP_V1: deterministic summary of ALL key steps from the session (customer, items,
    quantity, price/PDV, PDF, Word, mail draft, SQL) — no LLM and not just the last 2 messages."""
    h = harness
    _ponuda_last_get = h._ponuda_last_get
    _re = h._re
    _sess_deque = h._sess_deque
    log = h.log
    os = h.os
    try:
        msgs = list(_sess_deque(sid))
        users = [str(m.get("content") or "") for m in msgs if m.get("role") == "user"]
        assts = [str(m.get("content") or "") for m in msgs if m.get("role") == "assistant"]
        if len(users) < 2:
            return None
        alltxt = "\n".join(users + assts)
        rec = _ponuda_last_get(sid) or {}
        cust = str(((rec.get("kupac") or {}).get("naziv")) or "").strip()
        if not cust:
            m = _re.search(r"(?:za\s+kupca|kupcu|kupca|kupac)\s+([A-Z\u010c\u0106\u017d\u0160\u0110][^\n,;.]{2,60})", alltxt)
            if m:
                cust = m.group(1).strip()
        items = [dict(x) for x in (rec.get("items") or []) if x.get("code")]
        if not items:
            seen = {}
            for m in _re.finditer(r"\b([A-Za-z]{1,6}\d{2,}[A-Za-z0-9]*)\b\s*[,;]?\s*(\d{1,3})\s*(?:kom(?:ada)?|kom\.?|kos|pcs)\b", alltxt, _re.I):
                seen[m.group(1).upper()] = int(m.group(2))
            for m in _re.finditer(r"(\d{1,3})\s*(?:kom(?:ada)?|kom\.?|kos|pcs)\s*(?:od\s*)?\b([A-Za-z]{1,6}\d{2,}[A-Za-z0-9]*)\b", alltxt, _re.I):
                seen.setdefault(m.group(2).upper(), int(m.group(1)))
            items = [{"code": k, "qty": v, "naziv": ""} for k, v in seen.items()]
        net = rec.get("net")
        pdv = rec.get("pdv")
        gross = rec.get("gross")
        if gross is None:
            m = _re.search(r"Ukupno sa PDV:\s*\**([0-9.,]+)", alltxt, _re.I)
            gross = m.group(1) if m else None
        if pdv is None:
            m = _re.search(r"PDV\s*17%:\s*\**([0-9.,]+)", alltxt, _re.I)
            pdv = m.group(1) if m else None
        if net is None:
            m = _re.search(r"Ukupno bez PDV:\s*\**([0-9.,]+)", alltxt, _re.I)
            net = m.group(1) if m else None
        pdf = str(rec.get("pdf") or "")
        if not pdf:
            m = _re.search(r"(?:FILE )?PDF:\s*([^\s\n\"']+\.pdf)", alltxt, _re.I)
            pdf = m.group(1) if m else ""
        word = ""
        for m in _re.finditer(r"([^\s\n\"'`]+\.docx)\b", alltxt, _re.I):
            word = m.group(1)
        mailed = bool(_re.search(r"(nacrt|draft|follow[\s-]?up)", " ".join(users), _re.I)
                      and _re.search(r"(mail|mejl|e-?mail)", " ".join(users), _re.I))
        sql = ""
        m = _re.search(r"Kupaca u appdb:\s*(\d+)", alltxt, _re.I)
        if m:
            sql = "%s kupaca u appdb (SQL COUNT)" % m.group(1)
        lines = ["**Rezime sesije (svi ključni koraci):**"]
        if cust:
            lines.append("- Kupac: **%s**" % cust)
        if items:
            lines.append("- Artikal/količina: " + ", ".join(
                "%s × %s" % (x.get("code"), x.get("qty") or 1) for x in items))
        if net is not None or pdv is not None or gross is not None:
            lines.append("- Cijena: neto **%s KM**, PDV 17%% **%s KM**, ukupno **%s KM**" % (
                net if net is not None else "?", pdv if pdv is not None else "?", gross if gross is not None else "?"))
        if pdf:
            lines.append("- Ponuda PDF: `%s`%s" % (pdf, " (postoji)" if os.path.isfile(pdf) else ""))
        if word:
            lines.append("- Word dokument: `%s`%s" % (word, " (postoji)" if os.path.isfile(word) else ""))
        if mailed:
            lines.append("- Mail nacrt: pripremljen, **nije poslan**")
        if sql:
            lines.append("- SQL/baza: %s" % sql)
        steps = []
        for u in users:
            u1 = _re.sub(r"\s+", " ", u).strip()
            if u1:
                steps.append(u1[:70] + ("…" if len(u1) > 70 else ""))
        if steps:
            lines.append("- Tok (%d koraka): " % len(steps) + " → ".join(steps))
        if len(lines) == 1:
            lines.append("- (u sesiji nema zapisanih poslovnih koraka)")
        return {"ok": True, "say": "\n".join(lines), "steps": 1, "engine": "recap",
                "fastpath": "session_recap", "session_steps": len(users),
                "trajectory": [{"tool": "session_recap", "args": {"sid": sid}, "ok": True}]}
    except Exception as _e:
        log("SESSION_RECAP_V1 greska: %s" % str(_e)[:140])
        return None


