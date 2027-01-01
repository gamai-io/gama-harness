"""Extracted from gama_harness (gama_brain_local_tool_fallback); live harness context resolved at call time."""


def brain_local_tool_fallback(harness, q, k=5):
    """BRAIN_TOOL_LOCAL_FALLBACK_V1: if brain :8065 does not respond, memory_search must not
    fall into MCP fallback and hang 120s — return local memory (MemoryService + memory files)."""
    _h = harness
    _CUR_SID_V = _h._CUR_SID_V
    _GAMA_AGENTS_DIR = _h._GAMA_AGENTS_DIR
    _folda = _h._folda
    _mem_scope = _h._mem_scope
    _re = _h._re
    os = _h.os
    try:
        _q = str(q or "")
        _kk = max(1, int(k or 5))
        _out = []
        _hits = []
        _ownf, _uidf, _scpf = _mem_scope()
        _allow_pii_f = bool(_re.search(
            r"(?i)(email|e-?mail|mejl|telefon|tel\b|adresa|kontakt|kupac|klijent|ko je|kako se zove)", _q))
        try:
            import gama_memory_service as _MSl
            _sid = ""
            try:
                _sid = str(_CUR_SID_V.get() or "")
            except Exception:
                _sid = ""
            for h in _MSl.recall(_q, sid=_sid, k=_kk, allow_pii=_allow_pii_f):
                _v = str(h.get("value") or "").strip()
                if _v:
                    _out.append("- " + _v[:400])
                    _hits.append({"kind": h.get("type") or "fact", "ref": "memory:%s" % h.get("id"),
                                  "text": _v[:900], "score": h.get("score"), "status": "local_memory"})
        except Exception:
            pass
        if not _out:
            try:
                import subprocess as _spf, re as _re2
                _qf = _folda(_q.lower())
                _qt = [_folda(w.lower()) for w in _re2.findall(r"[A-Za-z0-9][A-Za-z0-9\-_.]{2,}", _qf)
                       if w.lower() not in ("koji", "koja", "koje", "kako", "zasto", "gdje", "gde", "kada", "kad", "sta",
                                            "the", "and", "je", "li", "se", "zadnje", "uradjeno", "uradeno", "vezano",
                                            "molim", "reci", "kazi", "pitanje", "odgovor", "radi", "rade")]
                _qt = list(dict.fromkeys(_qt))
                if _qt:
                    _anchor = max(_qt, key=len)
                    if len(_qt) >= 2:
                        _ql = sorted(_qt, key=len, reverse=True)
                        _pat = "(?is)%s.*%s|%s.*%s" % (_re2.escape(_ql[0]), _re2.escape(_ql[1]),
                                                       _re2.escape(_ql[1]), _re2.escape(_ql[0]))
                        _rg_extra = ["-e", _pat]
                    else:
                        _rg_extra = ["-F", "-e", _anchor]
                    _memroot = (_GAMA_AGENTS_DIR + "/memory") if _ownf else (_GAMA_AGENTS_DIR + "/memory/private/user/%s" % _uidf)
                    _globs = (["--glob", "*.md", "--glob", "!**/private/**", "--glob", "!**/sessions/**",
                               "--glob", "!**/transakcije/**"] if _ownf else ["--glob", "*.md"])
                    if not os.path.isdir(_memroot):
                        _memroot = ""
                    if _memroot:
                        _prg = _spf.run(["rg", "-l", "-i"] + _rg_extra + _globs + ["--max-filesize", "512K",
                                         "--no-messages", "-m", "1", _memroot],
                                        capture_output=True, text=True, timeout=2.0)
                        if _prg.returncode not in (0, 1) or not (_prg.stdout or "").strip():
                            # fallback: single longest token (rare word)
                            _prg = _spf.run(["rg", "-l", "-i", "-F"] + _globs + [
                                             "--max-filesize", "512K", "--no-messages", "-m", "1", _anchor, _memroot],
                                            capture_output=True, text=True, timeout=2.0)
                    else:
                        _prg = type("P", (), {"stdout": "", "returncode": 1})()
                    _files = [x.strip() for x in (_prg.stdout or "").splitlines() if x.strip()][:40]
                    _scored = []
                    for _fp in _files:
                        try:
                            with open(_fp, "r", encoding="utf-8", errors="replace") as _fh:
                                for _ln, _line in enumerate(_fh, 1):
                                    _ll = _folda(_line.lower())
                                    if not _ll.strip() or "sid:" in _ll:
                                        continue
                                    _ls = _line.lstrip()
                                    if _ls.startswith(("Q:", "A:", "---", "tags:", "|", "- |")):
                                        continue
                                    _hitn = sum(1 for _w in _qt if _w in _ll or (len(_w) >= 5 and _w[:5] in _ll))
                                    if _hitn >= max(1, min(len(_qt), 2)):
                                        _scored.append((_hitn, ("skladiste" in _fp.lower() or _anchor in _fp.lower()),
                                                        _fp, _ln, _line.strip()))
                        except OSError:
                            continue
                    _scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
                    _seen = set()
                    for _sc, _nm, _fp, _ln, _line in _scored:
                        _ref = "%s:%d" % (_fp, _ln)
                        if _ref in _seen:
                            continue
                        _seen.add(_ref)
                        _out.append("- " + _line[:400])
                        _hits.append({"kind": "memory", "ref": _ref, "text": _line[:900],
                                      "score": 1.0, "status": "local_memory"})
                        if len(_out) >= _kk:
                            break
            except Exception:
                pass
        _tx = "\n".join(_out[:_kk]) if _out else "Nema lokalnog pogotka (mozak :8065 trenutno ne odgovara)."
        return {"ok": True, "count": len(_out), "text": _tx, "say": _tx, "hits": _hits[:_kk],
                "via": "brain_local_fallback", "degraded": True,
                "verified": False, "note": "memory service timeout — answer from local memory"}
    except Exception as _fe:
        return {"ok": False, "err": "brain_local_fallback: %s" % str(_fe)[:120], "via": "brain_local_fallback"}


