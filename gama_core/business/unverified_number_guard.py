"""Extracted from gama_harness (gama_unverified_number_guard); live harness context resolved at call time."""


def unverified_number_guard(harness, say, tools, text=None, sources=None, engine=""):
    """UNVERIFIED_NUMBER_V1: warning for numbers in a business answer that didn't come from a tool.

    Does not change the text. Returns a list of suspicious numbers (empty = ok)."""
    h = harness
    _BIZ_NUM_TOOLS = h._BIZ_NUM_TOOLS
    _NUM_GUARD_RE = h._NUM_GUARD_RE
    _num_variants = h._num_variants
    _profile = h._profile
    _re = h._re
    json = h.json
    try:
        if _profile() != "business":
            return []
        _eng = str(engine or "").lower()
        if "math" in _eng:
            return []
        _s = str(say or "")
        if not _s or not _NUM_GUARD_RE.search(_s):
            return []
        _tools = [t for t in (tools or []) if isinstance(t, dict)]
        if not _tools:
            return []
        _names = set()
        for _t in _tools:
            _tn = str(_t.get("tool") or _t.get("name") or "").strip().lower()
            if _tn:
                _names.add(_tn)
                if ":" in _tn:
                    _names.add(_tn.split(":", 1)[0])
        if not (_names & _BIZ_NUM_TOOLS):
            return []
        _blob_parts = [str(text or "")]
        try:
            _blob_parts.append(json.dumps(_tools, ensure_ascii=False, default=str))
        except Exception:
            _blob_parts.append(str(_tools))
        for _src in (sources or []):
            try:
                _blob_parts.append(_src if isinstance(_src, str) else json.dumps(_src, ensure_ascii=False, default=str))
            except Exception:
                _blob_parts.append(str(_src))
        _ev_tokens = set()
        for _m in _NUM_GUARD_RE.finditer(" \n ".join(_blob_parts)):
            _ev_tokens |= _num_variants(_m.group(0))
        _bad = []
        for _line in _s.split("\n"):
            if "=" in _line:
                continue
            for _m in _NUM_GUARD_RE.finditer(_line):
                _tok = _m.group(0)
                _digits = _re.sub(r"\D", "", _tok)
                _significant = len(_digits) >= 3 or ("." in _tok or "," in _tok)
                if not _significant:
                    continue
                if _digits.isdigit() and len(_digits) == 4 and 1900 <= int(_digits) <= 2100:
                    continue
                try:
                    if any(v in _ev_tokens for v in _num_variants(_tok)):
                        continue
                except Exception:
                    continue
                _bad.append(_tok)
        _seen = set()
        _out = []
        for _b in _bad:
            if _b not in _seen:
                _seen.add(_b)
                _out.append(_b)
            if len(_out) >= 20:
                break
        return _out
    except Exception:
        return []


