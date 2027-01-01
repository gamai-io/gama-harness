"""Extracted from gama_harness (gama_memory_recall); live harness context resolved at call time."""


def brain_recall(harness, q, k=4):
    _h = harness
    _BRAIN_CACHE = _h._BRAIN_CACHE
    _BRAIN_TOOL_DOWN = _h._BRAIN_TOOL_DOWN
    _brain_hdr = _h._brain_hdr
    _brain_local_tool_fallback = _h._brain_local_tool_fallback
    _brain_url = _h._brain_url
    _external_profile = _h._external_profile
    _folda = _h._folda
    _is_synth = _h._is_synth
    _mem_drop_line = _h._mem_drop_line
    _mem_fuzzy = _h._mem_fuzzy
    _mem_scope = _h._mem_scope
    _re = _h._re
    log = _h.log
    os = _h.os
    re = _h.re
    requests = _h.requests
    time = _h.time
    if _external_profile():
        return ""
    import time as _t
    def _local_fb():
        try:
            _lr = _brain_local_tool_fallback(q, k)
            if isinstance(_lr, dict) and int(_lr.get("count") or 0) > 0:
                return str(_lr.get("text") or "")
        except Exception:
            pass
        return ""
    try:
        if _t.time() < float(_BRAIN_TOOL_DOWN.get("until") or 0):
            return _local_fb()
    except Exception:
        pass
    try:
        ck = "b|%s|%s" % (str(q)[:120].lower(), int(k))
        e = _BRAIN_CACHE.get(ck)
        if e and (_t.time() - e[0] < 300):
            return e[1]
    except Exception:
        ck = None
    """Vrati relevantne zapise iz GAMA mozga (memory :8065) za dati upit."""
    if requests is None or not q:
        return ""
    _rown, _ruid, _rscp = _mem_scope()
    _rparams = {"q": str(q)[:300], "k": int(k)}
    if not _rown:
        _rparams["scope"] = "user"; _rparams["user_id"] = _ruid
    try:  # BRAIN_TIMEOUT_V2 (2026-11-28): 6 s + ponovni poziv = do 12 s blokade glavnog toka
        _bt_tmo = float(os.environ.get("GAMA_BRAIN_TIMEOUT", "2.5"))
        try:
            r = requests.get(_brain_url() + "/search", headers=_brain_hdr(),
                             params=_rparams, timeout=_bt_tmo)
        except Exception as _be1:
            _is_timeout = "timeout" in str(_be1).lower()
            try:
                _BRAIN_TOOL_DOWN["until"] = _t.time() + 15.0
            except Exception:
                pass
            log("BRAIN_TIMEOUT_V2: /search %.1fs %s" % (_bt_tmo, "timeout" if _is_timeout else "greska"))
            return _local_fb()
        j = r.json() or {}
        hits = j.get("hits") or []
        if not _rown and not hits:
            try:  # BRAIN_GLOBAL_RETRY_V1
                r2 = requests.get(_brain_url() + "/search", headers=_brain_hdr(),
                                  params={"q": str(q)[:300], "k": int(k)}, timeout=_bt_tmo)
                hits = (r2.json() or {}).get("hits") or []
            except Exception:
                pass
        if not _rown:
            _rpriv = "/private/user/%s/" % _ruid
            _allh = list(hits)
            hits = [h for h in _allh if _rpriv in str(h.get("ref") or h.get("path") or "")]
            if not hits:
                hits = [h for h in _allh if str(h.get("acl_scope") or "") == "global"
                        or str(h.get("scope") or "") == "global"]
        out = []
        try:
            _btoks = [w for w in re.findall(r"[A-Za-z0-9\-]{3,}", str(q or ""))
                      if _folda(w.lower()) not in ("koji", "koja", "koje", "kako", "zasto", "gdje",
                                                   "kada", "kad", "sta", "the", "and", "je", "li", "se")]
            _btoks = [_folda(w.lower()) for w in _btoks]
        except Exception:
            _btoks = []
        for h in hits[:int(k)]:
            txt = (h.get("text") or "").strip()
            if txt and not _is_synth(txt) and not _mem_drop_line(txt):  # MEM_SANITIZE_V1
                if _btoks:
                    _fl = _folda(txt.lower())
                    _hitn = sum(1 for w in _btoks if (w in _fl) or (len(w) >= 5 and w[:5] in _fl))
                    _need = len(_btoks) if len(_btoks) <= 2 else max(2, int(len(_btoks) * 0.75 + 0.999))
                    if _hitn < _need:
                        continue
                out.append("- " + txt[:400])
        try:
            import glob as _gl
            toks = []
            for w in _re.findall(r"[A-Za-z0-9\-]{3,}", str(q)):
                _fw = _folda(w.lower())
                if _fw in ("koji", "koja", "koje", "kako", "zasto", "gdje", "kada", "kad", "sta",
                           "the", "and", "je", "li", "se", "za", "sta"):
                    continue
                toks.append(_fw)
            toks = list(dict.fromkeys(toks))
            if toks:
                base = os.path.expanduser("~/.agents/memory")
                if not _rown:
                    base = os.path.join(base, "private", "user", _ruid)
                _pats = ([base + "/*.md"] if not _rown else [base + "/gama/*.md", base + "/transakcije/*.md"])
                _t0b = time.time()
                _allf = [f for _p in _pats for f in _gl.glob(_p)]
                _prio = [f for f in _allf if any(t in _folda(os.path.basename(f).lower()) for t in toks)]
                _rest = [f for f in _allf if f not in set(_prio)]
                for fp in (_prio + _rest):
                    if time.time() - _t0b > 3.0 or len(out) >= int(k) + 3:
                        break
                    try:
                        if os.path.getsize(fp) > 800_000:
                            continue
                        c = open(fp, encoding="utf-8", errors="replace").read()
                    except Exception:
                        continue
                    _cands = []
                    _in_fm = False
                    for _li, line in enumerate(c.splitlines()):
                        _sline = line.strip()
                        if _sline == "---":
                            _in_fm = not _in_fm
                            continue
                        if _in_fm or not _sline:
                            continue
                        _low_s = _sline.lower()
                        if _low_s.startswith(("tags:", "updated:", "status:", "#", "title:", "date:")):
                            continue
                        low = _folda(_low_s)
                        if all(t in low for t in toks[:3]) and len(_sline) > 10 and not _is_synth(_sline) and not _mem_drop_line(_sline):
                            _sc = len(_sline) + (30 if any(ch.isdigit() for ch in _sline) or "-" in _sline else 0)
                            _cands.append((_sc, _sline))
                    if _cands:
                        _cands.sort(reverse=True)
                        out.append("- [fajl %s] %s" % (os.path.basename(fp), _cands[0][1][:300]))
        except Exception:
            pass
        if not out:
            try:
                _fz = _mem_fuzzy(q, 5)
                if _fz and _btoks:
                    _flines = []
                    for _ln in str(_fz).splitlines():
                        _lf = _folda(_ln.lower())
                        if any((w in _lf) or (len(w) >= 5 and w[:5] in _lf) for w in _btoks):
                            _flines.append(_ln)
                    _fz = "\n".join(_flines)
                if _fz:
                    out.append(_fz)
            except Exception:
                pass
        return "\n".join(out[:int(k) + 6])
    except Exception:
        return ""


def fresh_mem_grep(harness, text, limit=3, tail=True, sid=None):
    """FRESH_MEM_GREP_V1 (2026-11-22): fresh 'remember' entries immediately in prompt,
    without waiting for the 10-minute brain index."""
    h = harness
    _GAMA_AGENTS_DIR = h._GAMA_AGENTS_DIR
    _MEMGREP_CACHE = h._MEMGREP_CACHE
    _code_like = h._code_like
    _external_profile = h._external_profile
    _folda = h._folda
    _line_scope = h._line_scope
    _mem_scope = h._mem_scope
    _re = h._re
    _safe_sid = h._safe_sid
    _scope_visible = h._scope_visible
    _x5_on = h._x5_on
    os = h.os
    time = h.time
    if _external_profile():
        return ""
    try:
        import glob as _g
        _ownm, _uidm, _scpm = _mem_scope()
        if not _ownm:
            tail = False  # MEM_SCOPE_V1: tudji/globalni tail se ne ubacuje
        _q = str(text or "")
        # MEM_GREP_DISTINCT_V1 (2026-11-27): generic words ("give three ...") are not a signal;
        _GEN = set(("daj navedi nabroji izlistaj pokazi kazi reci napisi sastavi objasni opisi predlozi "
                    "koda kod koji koja koje sta sta the and projekta projekt tri dva jedan jedna cetiri pet "
                    "kratak kratka kratko ukratko razlog razloga prednost prednosti primjer primjera primjeri "
                    "ideja ideje savjet korak koraka lista listu molim please write give list name short "
                    "briefly reason reasons example examples explain tell show help about more best").split())
        _toks = [w for w in _re.findall(r"[A-Za-z0-9][A-Za-z0-9\-_.]{2,}", _q)
                 if _folda(w.lower()) not in _GEN]
        _toks = [_folda(w.lower()) for w in _toks if len(w) >= 4 or any(_c.isdigit() for _c in w)]
        if not _toks:
            return ""
        try:
            _mem_sig = _re.search(r"(?i)(memorij|zapamti|sje[cć]a|prethodn|ranije|pro[sš]li put|nastavi)", _q)
            if not _mem_sig:
                if _code_like(_q):
                    return ""
                if _re.search(r"(?i)(napisi|napiši|napravi|kreiraj|sastavi|izvezi|export)\b.{0,80}"
                              r"(fajl|\.md|\.txt|\.pdf|\.docx|\.xlsx|\.csv|dokument|izvje[sš]taj|report)", _q):
                    return ""
        except Exception:
            pass
        _cut = time.time() - 7 * 86400
        _out = []
        _seen = set()
        if tail:
          try:
            import datetime as _dtm
            _tf = (_GAMA_AGENTS_DIR + "/memory/transakcije/%s.md" % _dtm.date.today().isoformat())
            if os.path.exists(_tf):
                with open(_tf, "r", encoding="utf-8", errors="replace") as _fh:
                    _tail = _fh.readlines()[-25:]
                for _line in reversed(_tail):
                    if "[GAMA-MEM" not in _line and "memory_write" not in _line:
                        continue
                    _s = _line.strip()
                    if not _s or _s in _seen:
                        continue
                    _sl = _s.lower()
                    if not any(_w.lower()[:6] in _sl for _w in _toks):
                        continue
                    _seen.add(_s)
                    _out.append("transakcije/%s: %s" % (os.path.basename(_tf), _s[:300]))
                    if len(_out) >= limit:
                        return "\n".join(_out)
          except Exception:
            pass
        _seen = {x.split(": ", 1)[-1] for x in _out}
        _mroot = (_GAMA_AGENTS_DIR + "/memory") if _ownm else (_GAMA_AGENTS_DIR + "/memory/private/user/%s" % _uidm)
        # i kesiramo listu 120 s.
        _files = []
        _ck = (_mroot, int(_cut // 3600))
        _ce = _MEMGREP_CACHE.get(_ck)
        if _ce and (time.time() - _ce[0] < 120):
            _files = _ce[1]
        else:
            _dirs = [_mroot + "/transakcije", _mroot + "/gama", _mroot + "/transactions"]
            _own_sess = None
            if sid and _x5_on():
                try:
                    _own_sess = os.path.join(_mroot, "sessions", _safe_sid(sid) + ".md")
                except Exception:
                    _own_sess = None
            _seen_f = set()
            if _own_sess and os.path.isfile(_own_sess):
                try:
                    if os.path.getmtime(_own_sess) >= _cut:
                        _files.append(_own_sess)
                except Exception:
                    pass
            for _dd in _dirs:
                try:
                    for _fp in _g.glob(_dd + "/*.md"):
                        if _fp in _seen_f:
                            continue
                        _seen_f.add(_fp)
                        try:
                            if os.path.getmtime(_fp) >= _cut:
                                _files.append(_fp)
                        except Exception:
                            continue
                except Exception:
                    continue
                if len(_files) >= 600:
                    break
            try:
                _MEMGREP_CACHE[_ck] = (time.time(), _files)
                if len(_MEMGREP_CACHE) > 32:
                    _MEMGREP_CACHE.clear()
            except Exception:
                pass
        _lines_scanned = [0]
        for _fp in _files:
            try:
                if os.path.getmtime(_fp) < _cut:
                    continue
                try:
                    if os.path.getsize(_fp) > 300_000:
                        continue
                except Exception:
                    continue
                with open(_fp, "r", encoding="utf-8", errors="replace") as _fh:
                    for _ln, _line in enumerate(_fh, 1):
                        _lines_scanned[0] += 1
                        if _lines_scanned[0] > 30000:
                            break
                        _ll = _folda(_line.lower())
                        def _tokhit(_w):
                            # MEM_TOK_STRICT_V1: prefix-4 merged "automatskog" with "autonomni"
                            # and "testiranja" with "testira" -> other people's dev logs in a general question.
                            _w = _folda(_w.lower())
                            if _w in _ll:
                                return True
                            return len(_w) >= 7 and _w[:6] in _ll
                        if not all(_tokhit(_w) for _w in _toks[:3]):
                            continue
                        _s = _line.strip()
                        if not _s or _s in _seen:
                            continue
                        _seen.add(_s)
                        # FRESH_GREP_SID_SCOPE_V1: nikad tudje sesijske linije u prompt
                        try:
                            if not _scope_visible(_line_scope(_line), sid):
                                continue
                        except Exception:
                            pass
                        _out.append("%s:%d: %s" % (os.path.basename(_fp), _ln, _s[:300]))
                        if len(_out) >= limit:
                            return "\n".join(_out)
            except OSError:
                continue
        return "\n".join(_out)
    except Exception:
        return ""


