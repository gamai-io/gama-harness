"""Extracted from gama_harness (_maybe_sql_refusal_fix) into gama_core.validation.maybe_sql_refusal_fix; live harness context resolved at call time."""


def _maybe_sql_refusal_fix(harness, text, out):
    """When it's an SQL query and the model refuses ('I don't know'/'I have no database access') -> clearly 'I can't from the database'."""
    h = harness
    _chat_sql_data_signal = h._chat_sql_data_signal
    _re = h._re
    try:
        if not isinstance(out, dict) or not _chat_sql_data_signal(text):
            return out
        say = str(out.get("say") or "")
        if not _re.search(r"(?i)\b(ne\s+znam|nemam\s+pristup\s+bazi|ne\s+mogu\s+dati\s+pouzdan|nemam\s+izvr[sš]en\s+upit)\b", say):
            return out
        if out.get("evidence_sources"):
            return out
        out["say"] = "Ne mogu iz baze: SQL upit nije izvršen (baza nije odgovorila)."
        out["ok"] = False
        out["verified"] = False
        out["err"] = "sql_not_executed"
        return out
    except Exception:
        return out

