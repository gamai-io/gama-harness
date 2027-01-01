"""Extracted from gama_harness (gama_clean_answer_meta); live harness context resolved at call time."""


def clean_answer_meta(harness, say):
    """META_NOISE_STRIP_V1 (21.12.2026): strip leading internal meta paragraphs that the harness
    inserts (The task was..., Nothing to..., Plan fulfilled..., PERSIST_GUARD...) so the
    final answer is clean like opencode; and the trailing '⚠️ Numbers...' verifier line."""
    h = harness
    _META_REPLY_PARA_RE = h._META_REPLY_PARA_RE
    _re = h._re
    json = h.json
    try:
        _s = str(say or "")
        if not _s.strip():
            return say
        try:
            _st0 = _s.lstrip()
            if _st0.startswith("{"):
                _obj0, _end0 = json.JSONDecoder().raw_decode(_st0)
                if isinstance(_obj0, dict) and any(k in _obj0 for k in ("user_request", "status", "summary", "answer", "say")):
                    for _k0 in ("answer", "say", "summary"):
                        _cand0 = _obj0.get(_k0)
                        if isinstance(_cand0, str) and _cand0.strip():
                            _s = _cand0.strip()
                            break
        except Exception:
            pass
        _parts = _re.split(r"(\n\s*\n+)", _s)
        while len(_parts) >= 3:
            _first = _parts[0].strip()
            if _META_REPLY_PARA_RE.match(_first) or _first.lower().startswith("self-review:"):
                _rest = "".join(_parts[2:]).strip()
                if _rest:
                    _parts = _parts[2:]
                    while _parts and not _parts[0].strip():
                        _parts = _parts[1:]
                    continue
            break
        _out = "".join(_parts).strip()
        # skini interne verifier/proof linije i duplirane pasuse
        _lines = _out.splitlines()
        _clean = []
        _seen_recent = []
        for _ln in _lines:
            _ls = _ln.strip()
            _ls_n = _ls.replace("**", "").strip()
            if _ls.startswith("⚠️ Brojevi u odgovoru nisu svi provjereni") or _ls.startswith("⚠️ _Brojevi") or "Brojevi u odgovoru nisu svi provjereni" in _ls[:60]:
                continue
            if _ls_n.startswith("Nije potvrdjeno (dokaz): code task without any edit"):
                continue
            if _ls.startswith("⚠️ Dokaz:") or _ls_n.startswith("Dokaz (runtime):"):
                continue
            if _ls_n.lower().startswith("self-review:"):
                continue
            # se smiju ponavljati u vise sekcija (npr. Claude/Codex/Antigravity odgovori);
            if _ls and len(_ls) >= 24 and _ls in _seen_recent[-6:]:
                continue
            if _ls and len(_ls) >= 24:
                _seen_recent.append(_ls)
            _clean.append(_ln)
        _out = "\n".join(_clean).strip()
        _out = "\n".join(_l for _l in _out.splitlines()
                         if not _re.match(r"(?i)^\s*(?:[-*]\s*)?provjera\s*:", _l)).strip()
        _out = _re.sub(r"(?i)^\s*ura(?:đ|dj)eno\s*\(provjereno\)\s*:\s*\n+", "", _out).strip()
        # WRAP_META_STRIP_V1 (22.12.2026): skini AgentStop wrapper uvod i engleske CoT
        # commands ("1. Check ...", "2. Run ...") from max-steps synthesis.
        _out = _re.sub(r"(?i)^\s*\*\*Gotovo\s*[—-]\s*provjereno u nastavku \([^)]*\)\.?\*\*\s*\n*", "", _out).strip()
        _out = "\n".join(_l for _l in _out.splitlines()
                         if not _re.match(r"(?i)^\s*\d+\.\s+(?:check|run|ensure|verify|read|write|test|open|fix|add|update|create|review|inspect|confirm|look)\b", _l)).strip()
        _out = "\n".join(_l for _l in _out.splitlines()
                         if not _re.match(r"(?i)^\s*\((?:fs_read|fs_write|fs_edit|test_run|run|shell|grep|fs_glob|fs_grep)\b[^)]*\)\s*$", _l)
                         and not _re.match(r"(?i)^\s*(?:OK,?\s*)?(?:let me\b|I need to\b|I'll\b|I will\b)", _l)).strip()
        # NOISE_PAREN_STRIP_V1 (21.12.2026): strip trailing "(No code changes — ...)" and similar
        _out = _re.sub(r"(?is)\s*\((?:bez|nema)\s+izmjena\s+koda[^)]*\)\s*$", "", _out).strip()
        # EVIDENCE_FOOTER_STRIP_V1: strip localized runtime proof footer lines
        try:
            _out = "\n".join(_l for _l in _out.splitlines()
                             if not _re.search(r"(?i)\*\*[^*]*(?:dokaz|proof|prova|prueba|preuve|nachweis|bewijs|dow[oó]d|kan[ıi]t)\s*\(runtime\)[^*]*\*\*", _l)).strip()
        except Exception:
            pass
        # skini prazne pasuse na kraju
        while _out.endswith("\n\n"):
            _out = _out[:-2].rstrip()
        return _out or _s
    except Exception:
        return say


