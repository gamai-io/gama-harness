"""Extracted from gama_harness (_lean_direct_qa) into gama_core.text.lean_direct_qa; live harness context resolved at call time."""


def _lean_direct_qa(harness, text):
    """LEAN_DIRECT_QA_V1: simple knowledge/prose questions must not get tool schemas."""
    h = harness
    _re = h._re
    os = h.os
    try:
        if str(os.environ.get("GAMA_LEAN_DIRECT_QA", "1") or "1").strip().lower() in ("0", "false", "off", "no"):
            return False
        _t = str(text or "").strip()
        if not _t or len(_t) > 900:
            return False
        _l = _t.lower()
        if "bez alata" in _l or "without tools" in _l or "ne koristi alat" in _l:
            return True
        # LEAN_DIRECT_QA_INTENT_V1: continuation/prodding follow-ups and research/code tasks keep tools.
        try:
            import gama_turnplan as _TPlq
            _plq = _TPlq.classify(_t)
            if str(_plq.get("kind") or "") in ("research", "action", "code_fix", "code_read"):
                return False
            if str(_plq.get("artifact") or "") in ("code", "app"):
                return False
        except Exception:
            pass
        if _re.match(r"(?i)^\s*(?:nastavi|nastavak|continue|sto\s+si\s+stao|opet\s+nisi|nesto\s+nije\s+ok|"
                     r"zasto\s+(?:ja\s+)?ne\s+vidim|zasto\s+ne\s+radis|sto\s+ne\s+radis)\b", _t):
            return False
        if "```" in _t or "/" in _t or "\\" in _t:
            return False
        if _re.search(r"\.(py|js|ts|json|html|css|sh|md|txt|docx|xlsx|pdf)\b", _l):
            return False
        _action = (r"\b(fajl|file|folder|direktorij|repo|kod|code|skript|script|python|bash|shell|komand|command|terminal|"
                   r"git|commit|test|testiraj|pokreni|run|install|pip|npm|build|kompajl|debug|fix|popravi|napravi|kreiraj|"
                   r"upisi|upiši|sačuvaj|sacuvaj|obrisi|obriši|premjesti|kopiraj|web|http|url|internet|pretraži|pretrazi|"
                   r"google|sql|baza|tabela|upit|dokument|pdf|docx|xlsx|excel|word|subagent|agent|alat|tool|funkcij|function|"
                   r"klas|class|program|api|server|aplikacij)\b")
        if _re.search(_action, _l):
            return False
        return bool(_re.match(r"(?i)^(ko|šta|sta|kako|zašto|zasto|kada|gdje|gde|da li|jel|objasni|reci|napiši|napisi|prevedi|definiši|definisi|uporedi|izračunaj|izracunaj|koliko je|što|sto|who|what|how|why|when|where|explain|write|tell|translate|calculate)\b", _t))
    except Exception:
        return False

