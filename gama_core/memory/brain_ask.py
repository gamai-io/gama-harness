"""Extracted from gama_harness (brain_ask) into gama_core.memory.brain_ask; live harness context resolved at call time."""


def brain_ask(harness, q, source="auto"):
    h = harness
    _re = h._re
    gw_llm = h.gw_llm
    motor_ask = h.motor_ask
    q = str(q or "").strip()
    if not q:
        return {"ok": False, "err": "no questions"}
    db = bool(_re.search(r"\b(kupc|artikl|cijen|zali|konto|sifr|matbroj|jib|sql|baza|koliko|faktur|ponud)\w*", q, _re.I)) \
        or bool(_re.search(r"\b\d{3,}\b", q))
    if source == "gateway" or (source == "auto" and not db):
        r = gw_llm(q)
        if r.get("ok") and r.get("answer"):
            return r
    return motor_ask(q)

