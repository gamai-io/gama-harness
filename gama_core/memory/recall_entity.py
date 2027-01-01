"""Extracted from gama_harness (_recall_entity) into gama_core.memory.recall_entity; live harness context resolved at call time."""


def _recall_entity(harness, text):
    """RECALL_ENTITY_V1: iz pitanja izvuci entitet ('sta znamo o Gemini Live' -> 'Gemini Live')."""
    h = harness
    _RECALL_STOP = h._RECALL_STOP
    _folda = h._folda
    re = h.re
    t = str(text or "")
    t = re.sub(r"(?i)\b(ako\s+nema.*|reci\s+iskreno.*|kratko.*)$", " ", t)
    t = re.sub(r"(?i)^\s*(molim\s+te\s+)?(podsjeti\s+me\s*(na)?|sje[c\u0107]a[s\u0161]\s+se|"
               r"[s\u0161]ta\s+(smo\s+)?(znamo|radili|je\s+odlu[c\u010deno]|je\s+zaklju[c\u010deno])|"
               r"iz\s+pro[s\u0161]lih\s+sesija|koje\s+(smo\s+)?odluke|koji\s+su\s+odluke|"
               r"zapisano\s+o|zabilje[s\u017e]eno\s+o|na[s\u0161]a\s+povijest)\s*", " ", t)
    t = re.sub(r"(?i)^\s*(o|oko|za|na|about)\s+", " ", t)
    t = t.strip(" ?.!:;,-\u2013\u2014")
    toks = [w for w in re.split(r"\s+", t) if w]
    toks = [w for w in toks if _folda(w.lower()) not in _RECALL_STOP]
    return " ".join(toks)[:120]

