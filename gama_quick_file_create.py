"""Extracted from gama_harness (gama_quick_file_create); live harness context resolved at call time."""


def quick_file_create(harness, text):
    """QUICK_FILE_V1: deterministic create-file for BS + EN phrasing (0 LLM), strict boundaries."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _emit_diff_event = h._emit_diff_event
    _lang_of_text = h._lang_of_text
    _re = h._re
    _read_mark = h._read_mark
    os = h.os
    try:
        t = str(text or "").strip()
        if not (10 <= len(t) <= 400):
            return None
        if _re.search(r"(?i)(\.py\b|pytest|test_|funkcij|function|class|modul|module|refaktor|refactor|popravi|fix|"
                      r"pdf|docx|xlsx|word|excel|sql|baza|database|nemoj|don'?t|not\s+create|app\b|aplikacij)", t):
            return None
        m = _re.match(r"(?i)^\s*(?:(?:u\s+folderu|u\s+folder|in\s+(?:the\s+)?folder|in)\s+)?(/[\w./@+-]+?)\s+"
                      r"(?:napravi|napisi|napi[s\u0161]i|kreiraj|upisi|upi[s\u0161]i|create|make|write)\s+"
                      r"(?:mi\s+|me\s+)?(?:a\s+)?(?:fajl|file|datoteku|datoteka)\s+([\w.-]+\.[A-Za-z0-9]{1,6})\s+"
                      r"(?:sa|s|with)\s+(?:(?:tekstom|sadr[z\u017e]ajem|tekst|sadr[z\u017e]aj|content|text)\s*)?[:=]?\s*(.+?)\s*$", t)
        if not m:
            return None
        _dir, _name, _rest = m.group(1), m.group(2), m.group(3)
        if not os.path.isdir(_dir):
            return None
        _qm = _re.match(r"^\s*[\"'](.+?)[\"']\s*(?:[,.;:]|$)", _rest)
        if _qm:
            _content = _qm.group(1)
        else:
            _content = _re.split(r"(?i)\s+(?:i|and)\s+(?:poka[z\u017e]i|prika[z\u017e]i|procitaj|pro[c\u010d]itaj|"
                                 r"izlistaj|reci|show|display|print|list|tell)\b", _rest)[0].strip().strip("\"'")
        if not _content or len(_content) > 2000:
            return None
        _p = os.path.join(_dir, _name)
        os.makedirs(_dir, exist_ok=True)
        with open(_p, "w", encoding="utf-8") as f:
            f.write(_content)
        try:
            _back = open(_p, encoding="utf-8", errors="replace").read()
        except Exception:
            _back = ""
        if _back != _content:
            return None
        try:
            _read_mark(_CUR_SID_V.get() or "", _p)
            _emit_diff_event(_p, "", _content)
        except Exception:
            pass
        _sz = os.path.getsize(_p)
        _lg = _lang_of_text(t)
        if _lg == "en":
            _say = ("File created and verified: `%s` (%d B).\n\nContent:\n```\n%s\n```" % (_p, _sz, _content[:1500]))
        else:
            _say = ("Fajl je napravljen i verifikovan: `%s` (%d B).\n\nSadrzaj:\n```\n%s\n```"
                    % (_p, _sz, _content[:1500]))
        return {"ok": True, "engine": "file_io", "fastpath": "quick_file_create", "steps": 1,
                "verified": True, "path": _p, "file": _p, "say": _say,
                "trajectory": [{"tool": "fs_write", "args": {"path": _p, "content": _content}, "ok": True}]}
    except Exception:
        return None


