"""Extracted from gama_harness (_run_output_tail) into gama_core.tools.run_output_tail; live harness context resolved at call time."""


def _run_output_tail(harness, text, out):
    """RUN_OUTPUT_TAIL_V1: 'napravi ... i pokreni' -> show the actual output if the model forgets."""
    h = harness
    _re = h._re
    log = h.log
    os = h.os
    try:
        if str(os.environ.get("GAMA_RUN_OUTPUT_TAIL", "1")).strip().lower() in ("0", "false", "off", "no"):
            return
        if not _re.search(r"(?i)\b(pokreni|pokreni|izvrsi|izvrši|run|execute|startuj)\b", str(text or "")):
            return
        if not isinstance(out, dict):
            return
        _tail = None
        for _t in (out.get("trajectory") or []):
            if isinstance(_t, dict) and _t.get("ok") is True and _t.get("out_tail"):
                _tail = str(_t.get("out_tail"))[:300]
        if not _tail:
            return
        _tl = [ln.strip() for ln in str(_tail).splitlines() if ln.strip()]
        _tl = [ln for ln in _tl if not ln.startswith("+ ") and not _re.match(r"^\d+\s+\d+:\d+\s+(?:python3?|node|bash|sh)\b", ln)]
        _tail = " | ".join(_tl)[:220]
        if not _tail or len(_tail) < 8 or _re.fullmatch(r"(?i)(?:rc\s*=\s*)?0", _tail.strip()):
            return
        _say = str(out.get("say") or "")
        if _tail in _say or "Output:" in _say:
            return
        out["say"] = (_say.rstrip() + "\n\nOutput: " + _tail).strip()
        log("RUN_OUTPUT_TAIL_V1: dodan izlaz (%d B)" % len(_tail))
    except Exception as _e:
        try:
            log("RUN_OUTPUT_TAIL_V1 skip: %s" % str(_e)[:120], "warn")
        except Exception:
            pass

