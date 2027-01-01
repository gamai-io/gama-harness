"""Extracted from gama_harness (_general_biz_action) into gama_core.business.general_biz_action; live harness context resolved at call time."""


def _general_biz_action(harness, text):
    """GENERAL_BIZ_GUARD_V2 (2026-10-22): block ONLY explicit business actions/reading the internal DB.
    A reasoning prompt that merely mentions 'kupac/kupcu/cijena' passes (R6)."""
    h = harness
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(text or "").lower())
    except Exception:
        return False
    act = r"\b(napravi|napraviti|izradi|izraditi|sastavi|sastaviti|generisi|kreiraj|pripremi|posalji|posralji|izdaj|upisi|unesi|ubaci)\b"
    if _re.search(r"\b(ponud|faktur|predracun|otpremn|kalkulacij)\w*", t) and _re.search(act, t):
        return True
    if _re.search(r"\b(kupc\w*|customers)\b", t) and _re.search(
            r"\b(nadji|trazi|pretrazi|upisi|unesi|dodaj|izbrisi|obrisi|azuriraj|promijeni|ubaci|koliko|ima|broj|ukupno)\b", t):
        return True
    if _re.search(r"\b(appdb|mp202[0-9]|customers|sifmat)\b", t) and _re.search(
            r"\b(sql|select|insert|update|delete|drop|tabel\w*|baz\w*|upit|upisi|izbrisi|obrisi)\b", t):
        return True
    if _re.search(r"\bsql\b", t) and _re.search(r"\b(select|insert|update|delete|drop|create|alter|truncate)\b", t):
        return True
    if _re.search(r"\b(zalih\w*|lager\w*)\b", t) or (
            _re.search(r"\b(cijen\w*)\b", t) and _re.search(r"\b(sifra|sifru|sifmat|artikal|artikl|konto)\b", t)):
        if _re.search(r"\b(provjeri|azuriraj|promijeni|postavi|koliko|koja je|koji je|ima li|upisi|izbrisi|obrisi|nadji|trazi)\b", t):
            return True
    return False

