"""Extracted from gama_harness (_recall_question_v2) into gama_core.memory.recall_question_v2; live harness context resolved at call time."""


def _recall_question_v2(harness, text, sid="", facts=None):
    """RECALL_ROUTE_V2: a natural question about a remembered field goes to session recall.

    Before: only exact phrases ("what is the budget"); "what is the budget NOW" went to the agent loop and
    ended with "I don't have that data" even though the fact exists.
    """
    h = harness
    _RECALL_FIELDS = h._RECALL_FIELDS
    _folda = h._folda
    _is_memory_write_intent = h._is_memory_write_intent
    _re = h._re
    _recall_strip = h._recall_strip
    _sid_fact_get = h._sid_fact_get
    try:
        if _is_memory_write_intent(text):
            return False
        if _re.search(r"(?i)(\bkoliko\s+(dana|sati|sedmica|mjeseci|godina)\b|\bizra[cč]unaj\b|"
                      r"\bprera[cč]unaj\b|\bod\s+\d{1,2}[./]\d|\bdo\s+\d{1,2}[./]\d)", str(text)):
            return False
        q = _recall_strip(text)
        if not q or len(q) > 220:
            return False
        ql = _folda(q.lower())
        if _re.search(r"(?i)(/|\.py\b|\.js\b|fajl|repo|popravi|napravi|pokreni|posalji|instaliraj|"
                      r"analiziraj|refaktor|sql|baz[aeiu]|tabela|select\s|upit|test|deploy|commit)", ql):
            return False
        if facts is None:
            facts = _sid_fact_get(sid) or []
        if not facts:
            return False
        _q_word = bool(_re.search(r"(?i)\b(koji|koja|koje|koliki|kolika|koliko|kako\s+se\s+zove|"
                                  r"ko\s+je|koji\s+su|kada|kad|gdje|gde|sta|šta)\b", ql))
        _field = any(w in ql for w in _RECALL_FIELDS)
        if _q_word and _field:
            return True
        # eksplicitne sesijske fraze
        if _re.search(r"(?i)(sje[cć]anj\w*\s+ove\s+sesije|sta\s+si\s+zapamtio|šta\s+si\s+zapamtio|"
                      r"podsjeti\s+me|u\s+ovoj\s+sesiji)", ql):
            return True
        return False
    except Exception:
        return False

