"""Extracted from gama_harness (_wordfreq_spec) into gama_core.text.wordfreq_spec; live harness context resolved at call time."""


def _wordfreq_spec(harness, text):
    """Prepoznaj tacnu specifikaciju word-frequency CLI-ja (za deterministicki fallback)."""
    h = harness
    _folda = h._folda
    try:
        t = _folda(str(text or "").lower())
        return bool("dijeli na rijeci" in t and "krace od 2" in t
                    and ("opadajuce po broju" in t or "opadajuce" in t)
                    and ("alfabetski" in t or "abeced" in t))
    except Exception:
        return False

