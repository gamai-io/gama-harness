"""Extracted from gama_harness (_naturalize_motor) into gama_core.text.naturalize_motor; live harness context resolved at call time."""


def _naturalize_motor(harness, raw, q):
    """MOTOR_FORMAT_V1: convert a raw SQL/dump response into a natural Bosnian response.
    Lists = deterministic (no hallucination); single value = LLM with number validation."""
    h = harness
    _looks_raw_answer = h._looks_raw_answer
    _re = h._re
    llm_chat = h.llm_chat
    raw = str(raw or "").strip()
    if not _looks_raw_answer(raw):
        return raw
    lines = [x.strip() for x in raw.splitlines() if x.strip()]
    if len(lines) >= 3:
        return "Rezultat:\n" + "\n".join("- " + x for x in lines)
    if len(lines) == 2:
        _nums = set(_re.findall(r'\d[\d\.,]*', raw))
        try:
            ic = llm_chat([{"role": "system", "content": "Preformulisi dati rezultat u JEDNU kratku recenicu na bosanskom. NE dodaj nijedan novi broj; smijes koristiti samo brojeve iz ulaza."},
                           {"role": "user", "content": "Pitanje: %s\nRezultat: %s = %s" % (q, lines[0], lines[1])}], timeout=20)
            out = str((ic.get("message") or {}).get("content") or "").strip() if ic.get("ok") else ""
            if out and set(_re.findall(r'\d[\d\.,]*', out)).issubset(_nums):
                return out
        except Exception:
            pass
        return "%s: %s" % (lines[0].replace('_', ' '), lines[1])
    return "Rezultat: " + raw.replace('\t', ' | ')

