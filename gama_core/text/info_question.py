"""Extracted from gama_harness (_info_question) into gama_core.text.info_question; live harness context resolved at call time."""


def _info_question(harness, text):
    r"""INFO_Q_V1 (2026-11-28): a short question FOR INFORMATION (no request for a change)."""
    h = harness
    _re = h._re
    try:
        t = str(text or "")
        if not (4 <= len(t) <= 260):
            return False
        if _re.search(r"(?i)(napravi|napisi|napi\u0161i|kreiraj|popravi|refaktor\w*|implementiraj|dodaj\s|"
                      r"obri\u0161i|obrisi|instaliraj|posalji|po\u0161alji|testove|poboljsaj|"
                      r"preimenuj|premjesti|optimizuj|deploy|objavi|"
                      r"git\s+commit|git\s+push|\bcommit(aj|uj|ovati|iraj)\b|\bpush(aj|uj)\b)", t):
            return False
        return bool(_re.search(r"(?i)(koji|koja|koje|koliko|gdje|gde|kada|kad\b|\u0161ta|sta\b|ima li|"
                               r"postoji li|objasni|procitaj|pro\u010ditaj|prikazi|poka\u017ei|pokazi|"
                               r"saberi|sumiraj|izracunaj|prebroj|izbroj)", t))
    except Exception:
        return False

