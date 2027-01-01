"""Extracted from gama_harness (_prose_prefer) into gama_core.text.prose_prefer; live harness context resolved at call time."""


def _prose_prefer(harness, text):
    """PROSE_PREFER_V1 (2026-11-29): whether the task asks for a PROSE response (writing/explanation on demand).
    Does not apply to factual questions ("how much does it cost", "when is") — those go to tools or explain."""
    h = harness
    _re = h._re
    try:
        t = str(text or "")
        if _re.search(r"(?i)(koliko\s+(kosta|ko\u0161ta|je|ima)|kada\s+je|kad\s+je|gdje\s+je|gde\s+je|ko\s+je)", t):
            return False
        # PROSE_STEMS_V2: tolerantni KORIJENI (pokrivaju i tipfelere: "nmisi", "rzloga", "zsto").
        if _re.search(r"(?i)(napi|nms|nmis|sastav|preved|prepri|prepri\u010d|reformul|parafraz|skrat|"
                      r"pro[sš]ir|uredi\b|isprav|dopun|nastavi\s+tekst|ukrat|kratk|"
                      r"tro?\s+razlo|razlo|rzlo|dali\s+je\s+bolje|da\s+li\s+je\s+bolje|"
                      r"reci\s+mi|kazi\s+mi|objas|zasto|za\u0161to|zsto|zast|"
                      r"\b(?:write|explain|describe|summarize|summarise|translate|compose|draft|rewrite|paraphrase|"
                      r"tell\s+me|what\s+is|what's|why\b|how\s+(?:do|does|can|to)|"
                      r"give\s+me\s+(?:a|an|the)?\s*\w+\s+(?:words?|sentences?|tips|ideas|reasons))\b)", t):
            return True
    except Exception:
        pass
    return False

