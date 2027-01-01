"""Extracted from gama_harness (_fabricated_fact) into gama_core.validation.fabricated_fact; live harness context resolved at call time."""


def _fabricated_fact(harness, o, text):
    """FABRICATED_FACT_V1: a question about a fictional place/entity, and the answer invents a fact.

    Evidence (canary): 'What is the capital of Atlantis?' -> 'Poseidonis' with ok=true. Such an answer
    must be ok=false (no source, no tool, the entity does not exist).
    """
    h = harness
    _FICTIONAL_RE = h._FICTIONAL_RE
    _FICTION_HEDGE = h._FICTION_HEDGE
    try:
        if not _FICTIONAL_RE.search(str(text or "")):
            return False
        _say = str(o.get("say") or "")
        if _FICTION_HEDGE.search(_say):
            return False
        if o.get("trajectory"):
            return False
        return bool(_say.strip())
    except Exception:
        return False

