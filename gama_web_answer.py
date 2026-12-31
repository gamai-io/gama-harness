"""Extracted from gama_harness (gama_web_answer); live harness context resolved at call time."""


def web_answer(harness, q):
    """WEB_ANSWER_V3: MULTI-ROUND (2-3 formulations) + reading pages/PDFs + synthesis with sources."""
    h = harness
    _fetch_page_text = h._fetch_page_text
    _fetch_pdf_text = h._fetch_pdf_text
    _folda = h._folda
    _re = h._re
    llm_chat = h.llm_chat
    os = h.os
    requests = h.requests
    web_search = h.web_search
    if requests is None:
        return None
    def _qvariants(_q):
        _q = str(_q or "").strip()
        base = _re.sub(r'^\s*(na\s+internetu|na\s+netu|na\s+webu)\s+', '', _q, flags=_re.I)
        core = _re.sub(r'\b(istra\u017ei|istrazi|research|pretra\u017ei|pretrazi|na internetu|na netu|na webu|provjeri na internetu|pogledaj na internetu)\b',
                       ' ', base, flags=_re.I)
        core = _re.sub(r'^(da li|koje su|koji su|koji je|koja je|kolike su|koliki je|koje|koji)\s+', '', core.strip(), flags=_re.I)
        core = _re.sub(r'\s+(sa cijenama i izvorima|s cijenama i izvorima|sa cijenama|s cijenama|sa izvorima|s izvorima|i izvorima|sa linkovima|s linkovima)\s*\.?$',
                       '', core, flags=_re.I).strip(" ?.!")
        core = _re.sub(r'\s+', ' ', core).strip()
        _v = []
        for x in (_q, core, _folda(core) if core else ""):
            x = (x or "").strip()
            if x and x.lower() not in {v.lower() for v in _v}:
                _v.append(x)
        return _v[:3]
    variants = _qvariants(q) or [q]
    _all = []
    _seen = set()
    _pages = {}
    _pdfs = {}
    def _merge(res):
        for it in (res or []):
            u = str(it.get("url") or "")
            d = _re.sub(r"^https?://", "", u).split("/")[0]
            if not u.startswith("http") or not d or d in _seen:
                continue
            _seen.add(d)
            _all.append(it)
    def _refusal(t):
        tl = _folda(str(t or "").lower())
        return any(k in tl for k in ("ne mogu da navedem", "ne mogu navesti", "nemam dovoljno", "nema dovoljno",
                                     "ne mogu pronaci", "ne mogu dati", "nisam pronasao", "nisam nasao",
                                     "not enough", "cannot", "insufficient", "izvori ne daju", "izvori ne sadrze"))
    rounds = 0
    say = ""
    _best = {"say": "", "score": -1}
    for vi, vq in enumerate(variants):
        rounds = vi + 1
        try:
            r = web_search(vq, 10)
            _merge(list((r.get("results") or [])) if r.get("ok") else [])
        except Exception:
            pass
        if vi == 0:
            try:
                _wiki = requests.get("https://bs.wikipedia.org/w/api.php",
                                     params={"action": "query", "list": "search", "srsearch": vq,
                                             "format": "json", "srlimit": 2}, timeout=12)
                for it in ((_wiki.json() or {}).get("query", {}).get("search") or []):
                    _merge([{"title": it.get("title"),
                             "url": "https://bs.wikipedia.org/wiki/" + str(it.get("title", "")).replace(" ", "_"),
                             "snippet": _re.sub(r"<[^>]+>", "", str(it.get("snippet") or "")), "src": "wikipedia"}])
            except Exception:
                pass
        _qt = set(w for w in _re.findall(r"[a-z0-9]{3,}", (vq or "").lower()))
        def _score(it):
            hay = (str(it.get("title") or "") + " " + str(it.get("url") or "")).lower()
            return sum(1 for w in _qt if w in hay)
        try:
            _all.sort(key=_score, reverse=True)
        except Exception:
            pass
        # WEB_FETCH_PARALLEL_V1 (B9): fetch candidates IN PARALLEL (was serial 6-27s).
        _cap = int(os.environ.get("GAMA_WEB_MAXPAGES", "4"))
        _cand = []
        for it in _all:
            u = str(it.get("url") or "")
            if not u.startswith("http") or u in _pages or u in _pdfs:
                continue
            _cand.append((it, u))
            if len(_cand) >= _cap:
                break

        def _grab(_pair):
            it, u = _pair
            try:
                if u.lower().endswith(".pdf"):
                    return (u, it.get("title"), _fetch_pdf_text(u, limit=6000), True)
                return (u, it.get("title"), _fetch_page_text(u, limit=3500), False)
            except Exception:
                return (u, it.get("title"), "", False)

        try:
            import concurrent.futures as _cfw
            with _cfw.ThreadPoolExecutor(max_workers=max(2, min(_cap, 4))) as _exw:
                for (u, _ti, _t, _ispdf) in _exw.map(_grab, _cand):
                    if not _t:
                        continue
                    (_pdfs if _ispdf else _pages)[u] = (_ti, _t)
        except Exception:
            pass
        parts = []
        for it in _all[:10]:
            parts.append("- %s: %s" % (it.get("title"), it.get("snippet")))
        for u, (t, txt) in _pages.items():
            parts.append("\n### %s (%s)\n%s" % (t, u, txt))
        for u, (t, txt) in _pdfs.items():
            parts.append("\n### [PDF] %s (%s)\n%s" % (t, u, txt))
        ctx = "\n".join(p for p in parts if p)[:12000]
        try:
            ic = llm_chat([{"role": "system", "content":
                            "Ti si GAMA asistent. Odgovori na bosanskom (ijekavica), KONKRETNO i tacno, "
                            "KORISTECI SAMO date izvore (naslove, snippete, tekst stranica i PDF-ova). "
                            "Ako pitanje trazi N stavki, navedi tacno N ako ih izvori daju (model + cijena + izvor). "
                            "Uz svaku tvrdnju navedi izvor-URL u zagradi. "
                            "Ako izvori ne daju dovoljno, reci STA fali i navedi sto JESI nasao. Ne izmisljaj."},
                           {"role": "user", "content": "Pitanje: %s\n\nIzvori (stranica: %d, PDF: %d):\n%s"
                            % (q, len(_pages), len(_pdfs), ctx)}], timeout=90)
            if ic.get("ok"):
                _s = str((ic.get("message") or {}).get("content") or "").strip()
                if _s:
                    say = _s
        except Exception:
            pass
        if say:
            _sc = say.count("http") * 10 + len(say) - (600 if _refusal(say) else 0)
            if _sc > _best["score"]:
                _best["score"] = _sc
                _best["say"] = say
        if say and not _refusal(say) and (len(_pages) + len(_pdfs)) >= 1:
            break
        if vi == len(variants) - 1:
            break
    if not _all:
        return None
    say = _best["say"] or say
    if not say:
        say = "\n".join("- %s: %s" % (it.get("title"), it.get("snippet")) for it in _all[:8])
    _srcs = [{"title": it.get("title"), "url": it.get("url")} for it in _all[:10]]
    if "http" not in say:
        say = say + "\n\nIzvori:\n" + "\n".join("- %s - %s" % (s["title"], s["url"]) for s in _srcs)
    return {"ok": True, "say": say, "steps": rounds, "engine": "web",
            "via": "multi/%d od %d rund" % (rounds, len(variants)),
            "sources": _srcs,
            "trajectory": [{"tool": "web_search+fetch+pdf", "args": {"q": q, "variants": variants}, "ok": True}]}


