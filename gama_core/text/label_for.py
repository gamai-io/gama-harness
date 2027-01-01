"""Extracted from gama_harness (_label_for) into gama_core.text.label_for; live harness context resolved at call time."""


def _label_for(harness, col, text):
    """Return the label the user uses for the column (naziv vs kupac; promet vs neto) so the JSON has their names."""
    h = harness
    t = str(text or "").lower()
    if col == "kupac":
        for w in ("naziv", "kupac", "kupca", "firma", "kompanija", "ime"):
            if w in t:
                return w
        return "kupac"
    if col == "neto":
        for w in ("promet", "neto", "iznos", "ukupno", "vrijednost"):
            if w in t:
                return w
        return "neto"
    return col

