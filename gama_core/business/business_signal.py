"""Extracted from gama_harness (_business_signal) into gama_core.business.business_signal; live harness context resolved at call time."""


def _business_signal(harness, text):
    """BIZ_SIGNAL_V1: only clear business context goes into the business prompt/fastpaths."""
    h = harness
    _re = h._re
    _typo_fix = h._typo_fix
    try:
        t = str(_typo_fix(text) or "").lower()
        if _re.search(r"(?i)(kako\s+se\s+pi[sš]e\s+(rije[cč]|rijec|pojam)|[sš]ta\s+zna[cč]i\s+(rije[cč]|rijec|pojam)|definicija\s+(rije[cč]i|rijec)|pravopis|zna[cč]enje\s+rije[cč]i)", t):
            return False
        return bool(_re.search(r"(?i)\b(kupc\w*|faktur\w*|ponud\w*|predracun\w*|pdv|porez\w*|artikl\w*|sifra|šifra|"
                               r"zalih\w*|lager\w*|promet|appdb|appdb2|konto|kontiranj\w*|sql|baza|bazu|"
                               r"dobavljac\w*|nabavk\w*|skladist\w*|skladišt\w*|cijen\w*|cjenovnik|rabat|marza|marža|"
                               r"ulaz robe|otpremnic\w*|kalkulacij\w*)\b", t))
    except Exception:
        return False

