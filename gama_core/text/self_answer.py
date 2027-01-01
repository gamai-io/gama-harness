"""Extracted from gama_harness (gama_self_answer); live harness context resolved at call time."""


def self_answer(harness, text):
    """SELF_ANSWER_V1 (2026-12-13): "what are our models" is answered from SELF.md (live source),
    without LLM and without wandering. Proof of the problem: the harness answered the same question with "I don't know"
    or spent 2 minutes, while an external agent answered from the HF API immediately."""
    h = harness
    WORKDIR = h.WORKDIR
    _re = h._re
    os = h.os
    subprocess = h.subprocess
    try:
        _t = str(text or "")
        # SELF_VERSION_NARROW_V1: ne smije se okidati na putanju/ime foldera ("/tmp/harness_build")
        if _re.search(r"(?i)(/tmp/|workspace/|/opt/|\bnapravi\b|\bkreiraj\b|\bupisi\b|\bfajl\b|\bkod\b|\bskript)", _t) and not _re.search(
                r"(?i)(koja\s+je\s+verzij\w*|verzij\w*\s+(harness|gama)|harness\s+verzij\w*)", _t):
            return None
        if _re.search(r"(?i)(verzij\w*|version|tag|build|izdanj\w*).{0,25}\b(harness|gama)\w*|"
                      r"\b(harness|gama)\w*.{0,25}(verzij\w*|version|tag|build)", _t):
            _vf = os.path.join(WORKDIR, "VERSION")
            _ver = ""
            try:
                if os.path.isfile(_vf):
                    _ver = open(_vf, encoding="utf-8", errors="replace").read().strip()
            except Exception:
                _ver = ""
            _tag = ""
            try:
                _tg = subprocess.run(["git", "-C", WORKDIR, "describe", "--tags", "--abbrev=0"],
                                     capture_output=True, text=True, timeout=10).stdout.strip()
                _tag = _tg
            except Exception:
                _tag = ""
            _head = ""
            try:
                _head = subprocess.run(["git", "-C", WORKDIR, "rev-parse", "--short", "HEAD"],
                                       capture_output=True, text=True, timeout=10).stdout.strip()
            except Exception:
                _head = ""
            if _ver or _tag:
                _say = ("## Harness verzija\n\n- **VERSION:** `%s`\n- **git tag:** `%s`\n- **HEAD:** `%s`"
                        % (_ver or "?", _tag or "?", _head or "?"))
                if _re.search(r"(?i)(model|modela|modeli|huggingface|hf|375m|0[.,]4|1[.,]2)", _t):
                    try:
                        _sp = os.path.join(WORKDIR, "SELF.md")
                        if os.path.isfile(_sp):
                            _st = open(_sp, encoding="utf-8", errors="replace").read()
                            _mm = _re.search(r"(?s)## Modeli.*?(?=\n## )", _st)
                            if _mm:
                                _say = _say + "\n\n" + _mm.group(0)[:3500]
                    except Exception:
                        pass
                return {"ok": True, "say": _say, "steps": 1, "engine": "self_knowledge",
                        "trajectory": [], "verified": True}
        if not _re.search(r"(?i)(nasi|na\u0161i|nase|na\u0161e|koji|koje|lista|spisak|popis).{0,25}(model|modela|modeli)|huggingface|hf\.co|bh-language|0[.,]4\s*b|1[.,]2\s*b|375m", _t):
            return None
        if not _re.search(r"(?i)(model|hugging|hf|bh-language|375m|0[.,]4|1[.,]2)", _t):
            return None
        _p = os.path.join(WORKDIR, "SELF.md")
        if not os.path.isfile(_p):
            return None
        _txt = open(_p, encoding="utf-8", errors="replace").read()
        _m = _re.search(r"(?s)## Modeli.*?(?=\n## )", _txt)
        _body = _m.group(0) if _m else _txt[:3000]
        if _re.search(r"(?i)0[.,]4|375m", _t) and not _re.search(r"(?i)1[.,]2", _t):
            _lines = [l for l in _body.splitlines() if "375m" in l.lower() or l.startswith("###")]
            _body = "\n".join(_lines)
        elif _re.search(r"(?i)1[.,]2", _t) and not _re.search(r"(?i)0[.,]4|375m", _t):
            _lines = [l for l in _body.splitlines() if ("1-2b" in l.lower() or "1.2b" in l.lower()) or l.startswith("###")]
            _body = "\n".join(_lines)
        return {"ok": True, "say": _body.strip()[:3500], "steps": 1, "engine": "self_knowledge",
                "verified": True, "proof": {"verified": True, "checks": ["SELF.md"],
                                            "edited": [], "cmd": "tools/build_self.py",
                                            "note": "zivi izvor: HF API + portovi"}}
    except Exception:
        return None


