"""Extracted from gama_harness (gama_memory_pack); live harness context resolved at call time."""


def memory_pack_build_inner(harness, text, _pk, sid=None):
    """MEMORY_INJECT_V1 teski dio (blokira) - pokrece se u POZADINI; upisuje _PACK_CACHE.
    X5: filtrira po scope (global + vlastiti sid) i dodaje vlastite sesijske zapise."""
    h = harness
    SM = h.SM
    _GMEM = h._GMEM
    _PACK_CACHE = h._PACK_CACHE
    _PACK_INFLIGHT = h._PACK_INFLIGHT
    _PACK_LOCK = h._PACK_LOCK
    _PACK_TTL = h._PACK_TTL
    _brain_recall = h._brain_recall
    _claude_mem_recall = h._claude_mem_recall
    _filter_scope_text = h._filter_scope_text
    _line_scope = h._line_scope
    _mem_fuzzy = h._mem_fuzzy
    _mem_pack_sanitize = h._mem_pack_sanitize
    _safe_sid = h._safe_sid
    _scope_visible = h._scope_visible
    _session_lines = h._session_lines
    _x5_on = h._x5_on
    json = h.json
    os = h.os
    re = h.re
    time = h.time
    import time as _t
    try:
        _mo = str(text or "")
        _GEN = set(("daj navedi nabroji izlistaj pokazi kazi reci napisi sastavi objasni opisi predlozi "
                    "kratak kratka kratko ukratko razlog razloga prednost prednosti primjer primjera primjeri "
                    "ideja ideje savjet korak koraka lista listu molim please write give list name short "
                    "briefly reason reasons example examples explain tell show help about more best thing things").split())
        _mt = [w for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-_.]{3,}", _mo) if w.lower() not in _GEN]
        _dist = [w for w in _mt if len(w) >= 5 or any(_c.isdigit() for _c in w)]
        _recall = bool(re.search(r"(?i)(memorij|sjec|sje\u0107|zapis|znamo|brain|povijest|historij|prosli put|"
                                 r"zadnji put|naucil|nau\u010dil|lekcij|ponud|kupac|faktur|pdv|zalih|cijen|"
                                 r"sifra|\u0161ifra|konto|stanje|fleet|cvor|\u010dvor)", _mo))
        if not _dist and not _recall:
            _PACK_CACHE[_pk] = (_t.time(), "")
            try:
                with _PACK_LOCK:
                    _PACK_INFLIGHT.discard(_pk)
            except Exception:
                pass
            return ""
    except Exception:
        pass
    parts = []
    _any_ok = [False]
    # FUZZY_MEM_V1: tolerantni pogodci iz nase memorije (tipfeleri/dijakritika) — UVIJEK, prvi
    try:
        _fz = _mem_fuzzy(text, 5)
        _any_ok[0] = True
        if _fz and _x5_on():
            _fz = _filter_scope_text(_fz, sid)
        if _fz:
            parts.append("nasa memorija (tolerantno):\n" + _fz)
    except Exception:
        pass
    # UNIFIED_MEM_V1: gama_memory.recall fuzuje brain+claude-mem+CBR+skill (dedup+RRF)
    try:
        if _GMEM is not None:
            _gm = _GMEM.recall(text, 6)
            if _gm is not None:
                _any_ok[0] = True
            _lines = []
            for r in (_gm or []):
                try:
                    _src = r.get("source") if isinstance(r, dict) else "?"
                    _txt = (r.get("text") if isinstance(r, dict) else str(r)) or ""
                except Exception:
                    continue
                if _x5_on():
                    _txt = _filter_scope_text(_txt, sid)
                if _txt:
                    _lines.append("- [%s] %s" % (_src, _txt[:300]))
            if _lines:
                parts.append("\n".join(_lines[:6]))
    except Exception:
        pass
    if not parts:
        try:
            _cm = _claude_mem_recall(text, 4)
            _any_ok[0] = True
            if _x5_on():
                _cm = _filter_scope_text(_cm, sid)
            if _cm:
                parts.append("claude-mem:\n" + _cm)
        except Exception:
            pass
        try:
            _b = _brain_recall(text, 5)
            _any_ok[0] = True
            if _x5_on():
                _b = _filter_scope_text(_b, sid)
            if _b:
                parts.append("memory:\n" + _b)
        except Exception:
            pass
    try:
        _tf = os.path.join(os.path.expanduser("~/.agents/memory"), "transakcije", time.strftime("%Y-%m-%d") + ".md")
        if os.path.exists(_tf):
            with open(_tf, encoding="utf-8", errors="replace") as f:
                _ls = [x.strip() for x in f.read().splitlines() if x.strip()]
            if _x5_on():
                _ls = [x for x in _ls if _scope_visible(_line_scope(x), sid)]
            if _ls:
                parts.append("danasnje lekcije:\n" + "\n".join("- " + x.lstrip("- ")[:200] for x in _ls[-6:]))
    except Exception:
        pass
    # X5: OWN session records (private to this sid) — NEVER other people's
    try:
        _sl = _session_lines(sid, 6) if _x5_on() else []
        if _sl:
            parts.append("vlastita sesija (%s):\n" % _safe_sid(sid) + "\n".join("- " + x.lstrip("- ")[:200] for x in _sl))
    except Exception:
        pass
    try:
        if SM is not None and hasattr(SM, "mem_recall"):
            _mr = SM.mem_recall(text, 3)
            if _mr:
                _tval = _mr if isinstance(_mr, str) else json.dumps(_mr, ensure_ascii=False)
                if _x5_on():
                    _tval = _filter_scope_text(_tval, sid)
                if _tval:
                    parts.append("CBR/mem:\n" + str(_tval)[:800])
    except Exception:
        pass
    _out = ""
    if parts:
        # MEM_SANITIZE_V1 (2026-10-21): nikad sirova memorija u prompt (T_sys #2 trovanje).
        _out = _mem_pack_sanitize(
            "SJETI SE (nasa zajednicka memorija — koristi ovo, ti SI GAMACODE dio naseg sistema):\n"
            + "\n".join(parts))
    if _out or _any_ok[0]:
        _PACK_CACHE[_pk] = (_t.time(), _out)
    try:  # PACK_CACHE_CAP_V1 (was unlimited -> RSS 800MB+)
        if len(_PACK_CACHE) > 512:
            _now = _t.time()
            for _k in [k for k, v in list(_PACK_CACHE.items()) if _now - v[0] > _PACK_TTL]:
                _PACK_CACHE.pop(_k, None)
            while len(_PACK_CACHE) > 512:
                _PACK_CACHE.pop(next(iter(_PACK_CACHE)), None)
    except Exception:
        pass
    try:
        with _PACK_LOCK:
            _PACK_INFLIGHT.discard(_pk)
    except Exception:
        pass
    return _out


