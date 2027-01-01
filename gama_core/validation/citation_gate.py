"""Extracted from gama_harness (gama_citation_gate); live harness context resolved at call time."""


def citation_gate(harness, say, traj, text=None):
    """CITATION_GATE_V2 (2026-12-15): check citations/sources against the tool trace.

    - Memory/brain/fs/sql sources are valid sources (not only web_fetch/web_search).
    - A URL in a citation must be in the web tool trace; block quotes (> ...) are not kept blindly.
    - If the citation is removed, the message does not claim a requested web source.
    """
    h = harness
    _CLAIM_CITE = h._CLAIM_CITE
    _re = h._re
    json = h.json
    log = h.log
    try:
        _say = str(say or "")
        _traj = [t for t in (traj or []) if isinstance(t, dict)]
        _has_cite = any(k in _say.lower() for k in _CLAIM_CITE)
        _qm = _re.search(r"(?i)\b(navedi|citiraj|doka[zž]i|izvor|source|provjeri)\b", str(text or ""))
        if not _has_cite and not _qm:
            return _say
        if not _traj:
            if _qm and not _has_cite:
                return (_say.rstrip() + "\n\n⚠️ _Nisam provjerio izvor: nijedan alat nije "
                        "koristen u ovom odgovoru._")
            return _say
        _web_tools = ("web_fetch", "web_search", "deep_research", "research", "browser", "fetch")
        _mem_tools = ("memory_search", "memory_read", "memory_service", "brain", "global_fact",
                      "sid_facts", "brain_local_fallback", "recall")
        _fs_tools = ("fs_read", "read_file", "grep", "fs_grep", "sql", "sql_schema", "run", "shell", "hc")
        _ok_tools = [t for t in _traj if t.get("ok") is not False and t.get("ok") is not False]
        _ok_names = {str(t.get("tool") or "") for t in _ok_tools}
        _has_web = any(n in _web_tools for n in _ok_names)
        _has_mem = any(n in _mem_tools for n in _ok_names)
        _has_other = any(n in _fs_tools for n in _ok_names) or bool(_ok_names)
        try:
            _qtoks = [w.lower() for w in _re.findall(r"[A-Za-z\u0100-\u017e]{4,}", str(text or ""))][:6]
        except Exception:
            _qtoks = []
        _cite_urls = [u.split("#")[0].rstrip(".,);") for u in _re.findall(r"https?://[^\s)\"'<>]+", _say)]
        _alldump = json.dumps(_traj, ensure_ascii=False).lower()
        _urls_ok = set()
        if _has_web:
            for t in _traj:
                if isinstance(t, dict) and str(t.get("tool")) in _web_tools and t.get("ok"):
                    for _u in _re.findall(r"https?://[^\s)\"'<>]+", json.dumps(t, ensure_ascii=False)):
                        _urls_ok.add(_u.split("#")[0].rstrip(".,);").lower())
        if _cite_urls and not (_has_web and all(
                (u.lower() in _urls_ok) or (u.lower() in _alldump) for u in _cite_urls)):
            _has_web = False
        if _has_web and not any(_ln.lstrip().startswith((">", "- >", ">>")) for _ln in _say.splitlines()):
            if not _cite_urls or all(u.lower() in _alldump for u in _cite_urls):
                return _say
        _lines = []
        _removed = 0
        for _ln in _say.splitlines():
            _ls = _ln.lstrip()
            _is_quote = _ls.startswith((">", "- >", ">>"))
            _is_src = bool(_re.search(r"(?i)\b(citat|izvor|source)\s*[:\-]", _ln))
            _urls_ln = [u.split("#")[0].rstrip(".,);").lower() for u in _re.findall(r"https?://[^\s)\"'<>]+", _ln)]
            if _urls_ln:
                _url_ok = all((u in _urls_ok) or (_has_web and u in _alldump) or
                              (_has_other and not u.startswith(("http://", "https://")) ) for u in _urls_ln)
                if _is_src or _is_quote:
                    if not _url_ok:
                        _removed += 1
                        continue
                elif not _url_ok and not _has_mem:
                    _ln = _re.sub(r"https?://[^\s)\"'<>]+", "[link nije provjeren]", _ln)
                    _lines.append(_ln)
                    continue
                _lines.append(_ln)
                continue
            if _is_quote or _is_src:
                if _has_web or _has_mem or _has_other:
                    _lines.append(_ln)
                else:
                    _removed += 1
                continue
            _lines.append(_ln)
        if _removed:
            _note = "\n\n⚠️ _Nisam potvrdio navedeni izvor iz alata (ne prikazujem neprovjeren citat)._"
            log("CITATION_GATE_V1: uklonjeno %d nepotvrdjenih citata" % _removed)
            return "\n".join(_lines).strip() + _note
        return _say
    except Exception:
        return say


