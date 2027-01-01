"""Extracted from gama_harness (try_fast_shot) into gama_core.fastpath.try_fast_shot; live harness context resolved at call time."""


def try_fast_shot(harness, text):
    h = harness
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    _re = h._re
    if _fastpath_off():
        return None
    """Prepoznaj 'screenshot/skrinsjot <host>' (i padeze) -> vrati kanonski host."""
    try:
        t = _folda((text or "").lower())
        if not (any(k in t for k in ("skrinsjot", "skrinsot", "skrinsgot", "skrinshot", "skinrsot", "screenshot", "screen shot", "snimak ekrana", "sliku ekrana", "slika ekrana", "printscreen", "skrin", "ekran", "slikaj", "uslikaj", "snimak", "snimi"))
                or _re.search(r"sk[a-z]{1,}o?t\b", t)):
            return None
        aliases = [("disp","workstation"),("server","server"),("nodeb","nodeb"),("kuc","kuca"),
                   ("remote1","remote1"),("nodel3","nodel3"),("localnode","localnode"),("vast","vast"),
                   ("tablet","tablet"),("moto","moto"),("telefon","tablet")]
        for stem, canon in aliases:
            if stem in t:
                return canon
        return None
    except Exception:
        return None

