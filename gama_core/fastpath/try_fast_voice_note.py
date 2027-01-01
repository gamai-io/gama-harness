"""Extracted from gama_harness (try_fast_voice_note) into gama_core.fastpath.try_fast_voice_note; live harness context resolved at call time."""


def try_fast_voice_note(harness, text):
    """VOICE_NOTE_FP_V1 (2026-11-23): 'napravi glasovnu poruku: ...' -> real TTS file + [FILE:]."""
    h = harness
    _re = h._re
    tts_save = h.tts_save
    try:
        t = str(text or "")
        if len(t) > 600:
            return None
        tl = t.lower()
        if not _re.search(r"(?i)\b(glasovn\w* poruk\w*|voice poruk\w*|audio poruk\w*|tts|snimi glas|poslaji glas)", tl):
            return None
        if _re.search(r"(?i)\b(kako|zasto|zašto|objasni|sta je|šta je)\b", tl):
            return None
        _m = _re.search(r"(?i)(?:poruk\w*|tts)\s*[:\-]\s*(.+)$", t, _re.S)
        _pay = (_m.group(1).strip() if _m else "")
        if not _pay:
            _m2 = _re.search(r'["„"\']([^"“”\']{3,300})["“”\']', t)
            _pay = _m2.group(1).strip() if _m2 else ""
        if not _pay:
            _pay = _re.sub(r"(?i)^\s*(napravi|napravite|generisi|generiši|snimi|posalji|pošalji)?\s*(mi\s+)?(glasovn\w*|voice|audio)?\s*(poruk\w*)?\s*[:\-]?\s*", "", t).strip()
        if not _pay:
            return None
        _r = tts_save(_pay)
        if _r.get("ok"):
            _r.setdefault("verified", True)
            _r["engine"] = "tts"
            _r["fastpath"] = "voice_note"
            _r["trajectory"] = [{"tool": "tts", "args": {"text": _pay[:80]}, "ok": True, "file": _r.get("path")}]
            return _r
    except Exception:
        return None
    return None

