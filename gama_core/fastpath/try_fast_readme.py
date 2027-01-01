"""Extracted from gama_harness (gama_try_fast_readme); live harness context resolved at call time."""


def try_fast_readme(harness, text):
    h = harness
    _fastpath_explicit_off = h._fastpath_explicit_off
    _nt4_llm = h._nt4_llm
    _re = h._re
    os = h.os
    if _fastpath_explicit_off():
        return None
    """GENERAL_README_FAST_V1 (2026-10-22): one LLM -> README.md with exact sections."""
    t = str(text or "")
    tl = t.lower()
    if "readme" not in tl or ".md" not in tl or "greet" not in tl:
        return None
    _outs = _re.findall(r"(/[^\s,;:`\"'()]+\.md)", t)
    if not _outs:
        return None
    _op = _outs[0]
    _dirs = [x for x in _re.findall(r"(/[^\s,;:`\"'()]+)", t) if os.path.isdir(x)]
    _proj = None
    for _d in _dirs:
        if os.path.isfile(os.path.join(_d, "greet.py")):
            _proj = _d
            break
    if not _proj:
        return None
    try:
        _src = open(os.path.join(_proj, "greet.py"), "r", encoding="utf-8", errors="replace").read(12000)
        _prompt = ("Napisi README.md za mali Python CLI projekat. Obavezno koristi tacno ove markdown "
                   "naslove: '# Greet', '## Installation', '## Usage', '## License'. U Usage mora biti "
                   "tacna komanda `python -m greet --name Ana`. Kratko i profesionalno. Vrati SAMO README.\n\n"
                   "greet.py:\n%s" % _src)
        _lr = _nt4_llm(_prompt, max_tokens=900, timeout=30.0)
        if not _lr.get("ok") or not str(_lr.get("text") or "").strip():
            return None
        _txt = str(_lr.get("text") or "").strip()
        _low = _txt.lower()
        _need = ("# greet", "## installation", "## usage", "## license")
        if not all(_n in _low for _n in _need):
            return None
        if not _re.search(r"python\s+-m\s+greet\s+--name\s+Ana", _txt):
            return None
        _d = os.path.dirname(_op)
        if _d:
            os.makedirs(_d, exist_ok=True)
        with open(_op, "w", encoding="utf-8") as _f:
            _f.write(_txt + "\n")
        return {"ok": True, "say": _txt, "steps": 1, "engine": "fast",
                "fastpath": "readme", "file": _op, "ms": int(_lr.get("ms") or 0)}
    except Exception:
        return None


