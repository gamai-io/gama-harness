"""Extracted from gama_harness (_say_align_ok) into gama_core.validation.say_align_ok; live harness context resolved at call time."""


def _say_align_ok(harness, say, ok, note=""):
    """SAY_ALIGN_V1 (2026-12-13, proof mess-1: ok=True with the sentence 'I didn't finish — the last
    change did NOT pass' because the model wrote that BEFORE the repair passed). When the proof
    says it passed, the answer must not start with a claim that it didn't; a correction is added,
    the original text remains (nothing is hidden)."""
    h = harness
    re = h.re
    try:
        if not ok or not say:
            return say
        _head = str(say)[:300]
        if re.search(r"(?i)(nisam\s+zavr|nije\s+(zavr|gotov|pro[sš]lo|uspjelo)|ne\s+mogu\s+da\s+zavr)",
                     _head):
            _pre = "**Ispravka poslije provjere:** %s\n\n" % (note or "test/provjera poslije izmjene je prosla")
            return (_pre + str(say))[:6000]
    except Exception:
        pass
    return say

