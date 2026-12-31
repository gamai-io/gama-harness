"""Extracted from gama_harness (gama_try_fast_file_io); live harness context resolved at call time."""


def try_fast_file_io(harness, text):
    """FILE_IO_FASTPATH_V1 (2026-11-27): simple file write/read without the agent loop.

    "write file /tmp/x.txt with text ZDRAVO" (canary 22.7 s) and
    "read /tmp/x.txt and tell me the content" (9.2 s) -> deterministic, with verification on disk.
    Does not touch complex tasks (multi-step, documents, PDF, databases).
    """
    h = harness
    _fs_ok = h._fs_ok
    _re = h._re
    _turn_allows = h._turn_allows
    exec_tool = h.exec_tool
    log = h.log
    os = h.os
    try:
        if not (_turn_allows("fs.read", text) or _turn_allows("fs.write", text)):
            return None
        t = str(text or "").strip()
        if not (8 <= len(t) <= 220):
            return None
        if _re.search(r"(?i)(pdf|docx|xlsx|word|excel|mail|mejl|email|posalji|po\u0161alji|sql|baza|"
                      r"ponud|kupc|cijen|zalih|i onda|zatim|pa onda|korak)", t):
            return None
        # A) WRITING
        _neg_hit = False
        _nm2 = _re.search(r"(?i)n(?:emoj|e)\s+(napravi\w*|napi[s\u0161]i|pisati|pisi|upisati|upisuj|"
                          r"kreiraj\w*|praviti|pravi|obri[s\u0161]i|brisati|bri[s\u0161]i|diraj|dirati)\s*"
                          r"([^.,;]{0,60})", t)
        if _nm2:
            _verb = _nm2.group(1).lower()
            _obj = _nm2.group(2).lower()
            _obj_wo_paths = _re.sub(r"/[^\s.,;]*", " ", _obj)  # ignore test/spec words inside absolute paths
            _obj_other = bool(_re.search(r"(?i)(test|spec|docstring|komentar|type hint|py\b|\.py|kod|funkcij)", _obj_wo_paths))
            _verb_target = bool(_re.search(r"(?i)(napravi|napi|kreiraj|pravi|upis|pisi)", _verb))
            _obj_is_target_file = bool(_re.search(r"(?i)(\.py\b|fajl|file|modul|skript|stats|csv|txt)", _obj))
            if _verb_target and _obj_is_target_file and not _obj_other:
                _neg_hit = True
            elif _verb_target and not _obj and not _obj_other:
                _neg_hit = True   # "don't make" without an object
        if _neg_hit:
            return {"ok": True, "engine": "file_io", "fastpath": "file_write_conflict", "steps": 1,
                    "verified": False,
                    "say": "The message contains both a request and a prohibition on writing (\"do not\"). I have not written anything — "
                           "reci tacno da li da napravim taj fajl i koji sadrzaj.", "trajectory": []}
        mw = _re.search(r"(?i)^\s*(?:napisi|napi\u0161i|napravi|upisi|upi\u0161i|kreiraj|spremi|"
                        r"sacuva[j]|sa\u010duva[j]|sa\u010duvaj)\s+(?:mi\s+)?(?:fajl|file|datoteku)\s+"
                        r"(\S+)\s*(?:sa|s)\s+(?:tekstom|sadr[z\u017e]ajem|tekst|sadr[z\u017e]aj)?\s*[:=]?\s+"
                        r"(.+?)\s*$", t)
        if mw:
            _p_raw = mw.group(1).strip("`\"'")
            _content = mw.group(2)
            _qm = _re.match(r"^\s*[\"'](.+?)[\"']\s*(?:[,.;:]|$)", _content)
            if _qm:
                _content = _qm.group(1)
            else:
                _content = _content.strip().strip("\"'")
            if not _content:
                return None
            if _re.search(r"(?i)(nemoj\s+(?:napraviti|pisati|upisati|kreirati)|ne\s+(?:pravi|pisi|upisuj))", t):
                return {"ok": True, "engine": "file_io", "fastpath": "file_write_conflict", "steps": 1,
                        "verified": False,
                        "say": "The message contains both a request and a prohibition on writing (\"do not\"). I have not written anything — "
                               "reci tacno da li da napravim `%s`." % _p_raw,
                        "trajectory": []}
            if not os.path.isabs(_p_raw):
                return None
            _p = _fs_ok(_p_raw, create=True)
            if not _p:
                return {"ok": False, "say": "Cannot write outside allowed folders: `%s`." % _p_raw,
                        "engine": "file_io", "fastpath": "file_write", "trajectory": []}
            try:
                _wr = exec_tool("fs_write", {"path": _p, "content": _content})
            except Exception as _we:
                _wr = {"ok": False, "err": str(_we)[:160]}
            if not isinstance(_wr, dict) or not _wr.get("ok"):
                _werr = (_wr.get("err") if isinstance(_wr, dict) else _wr)
                return {"ok": False, "engine": "file_io", "fastpath": "file_write", "steps": 1,
                        "say": "Write rejected: %s" % str(_werr or _wr)[:300],
                        "trajectory": [{"tool": "fs_write", "args": {"path": _p}, "ok": False}]}
            _size = os.path.getsize(_p) if os.path.isfile(_p) else 0
            with open(_p, encoding="utf-8", errors="replace") as _f:
                _back = _f.read()
            _ok = _back == _content
            log("FILE_IO_FASTPATH_V1 write %s (%d B) verified=%s" % (_p, _size, _ok))
            return {"ok": True, "engine": "file_io", "fastpath": "file_write", "steps": 1,
                    "verified": bool(_ok),
                    "say": ("Fajl napisan i provjeren čitanjem s diska.\n\n- **Putanja:** `%s`\n"
                            "- **Sadržaj:** `%s`\n- **Veličina:** %d B\n- **Poklapa se:** %s"
                            % (_p, _content[:200], _size, "da" if _ok else "NE")),
                    "trajectory": [{"tool": "fs_write", "args": {"path": _p}, "ok": True},
                                   {"tool": "fs_read", "args": {"path": _p}, "ok": True}]}
        mr = _re.search(r"(?i)^\s*(?:procitaj|pro\u010ditaj|pokazi|poka\u017ei|otvori|sadr[z\u017e]aj)\s+"
                        r"(?:mi\s+)?(?:fajl\w*\s+)?(\S+?)\s*"
                        r"(?:\s+(?:i\s+)?(?:reci|rekao|ka[z\u017e]i|poka[z\u017e]i|vrati|izlistaj)?\s*"
                        r"(?:sadr[z\u017e]aj|sadrzaj|\u0161ta pi\u0161e|sta pise|tekst|sve)?)?\s*$", t)
        if mr:
            _p_raw = mr.group(1).strip("`\"'.,:;")
            if not os.path.isabs(_p_raw) or not _re.search(r"[./]", _p_raw):
                return None
            _p = _fs_ok(_p_raw, create=False)
            if not _p or not os.path.isfile(_p):
                return {"ok": True, "engine": "file_io", "fastpath": "file_read", "steps": 1,
                        "say": "File `%s` does not exist (checked on disk)." % _p_raw,
                        "trajectory": [{"tool": "fs_read", "args": {"path": _p_raw}, "ok": True}]}
            _sz = os.path.getsize(_p)
            if _sz > 400 * 1024:
                return None
            with open(_p, "rb") as _f:
                _raw = _f.read()
            if b"\x00" in _raw[:2048]:
                return {"ok": True, "engine": "file_io", "fastpath": "file_read", "steps": 1,
                        "say": "`%s` is a binary file (%d B) — not showing content." % (_p_raw, _sz),
                        "trajectory": [{"tool": "fs_read", "args": {"path": _p_raw}, "ok": True}]}
            _txt = _raw.decode("utf-8", "replace")
            _lines = _txt.count("\n") + (0 if _txt.endswith("\n") or not _txt else 1)
            log("FILE_IO_FASTPATH_V1 read %s (%d B)" % (_p, _sz))
            return {"ok": True, "engine": "file_io", "fastpath": "file_read", "steps": 1, "verified": True,
                    "say": ("Sadržaj `%s` (%d B, %d lin):\n\n```\n%s\n```\n\n_Pročitano s diska._"
                            % (_p, _sz, _lines, _txt[:4000])),
                    "trajectory": [{"tool": "fs_read", "args": {"path": _p}, "ok": True}]}
    except Exception as _fio:
        log("FILE_IO_FASTPATH_V1 greska: %s" % str(_fio)[:120])
    return None


