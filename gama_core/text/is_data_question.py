"""Extracted from gama_harness (_is_data_question) into gama_core.text.is_data_question; live harness context resolved at call time."""


def _is_data_question(harness, text):
    """DATA_TOOLSET_V1: pitanje o podacima iz baze (kupci/fakture/artikli/dug), ne GUI zadatak."""
    h = harness
    _re = h._re
    try:
        t = str(text or "")
        if _re.search(r"(?i)\b(hc|workstation|windows|ekran|klikni|screenshot|skrinsjot|fleet|remote|masin\w*)\b", t):
            return False
        if not _re.search(r"(?i)\b(baza|bazi|bazu|appdb|appdb2|appdb3|appdb4|sql|kupac\w*|kupc\w*|"
                          r"faktur\w*|ra[c\u010d]un(?:i|a|om|u)?\b|artikl\w*|artikal\w*|dug\w*|saldo|konto|kalk|customers|mat)\b", t):
            return False
        return bool(_re.search(r"(?i)(koliko|broj|prika[z\u017e]i|izlistaj|nabroji|poka[z\u017e]i|ima\s+li|"
                               r"najvi[s\u0161]e|najve[c\u0107c]\w*|najmanj\w*|dug|saldo|top\s+\d+)", t))
    except Exception:
        return False

