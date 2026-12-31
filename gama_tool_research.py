"""Extracted from gama_harness (gama_tool_research); live harness context resolved at call time."""


def tool_research(harness, question, timeout=180):
    """GAMA_RESEARCH_V1: web research with citations — search -> fetch(top) -> synthesis [n] -> sources."""
    h = harness
    _external_profile = h._external_profile
    _web_answer = h._web_answer
    llm_chat = h.llm_chat
    web_fetch = h.web_fetch
    web_search = h.web_search
    q = str(question or "").strip()[:500]
    if not q:
        return {"ok": False, "err": "no questions"}
    if not _external_profile():
        try:
            import gama_research as _GR
            _r = _GR.ask(q)
            if _r and str(_r.get("answer") or "").strip():
                return {"ok": True, "engine": "research_v2", "out": _r.get("answer"), "sources": _r.get("sources"),
                        "fresh_sources": _r.get("fresh_sources"), "verification": _r.get("verification")}
        except Exception:
            pass
    srcs = []
    try:
        sr = web_search(q, 8)
    except Exception:
        sr = {}
    links = (sr.get("results") or []) if isinstance(sr, dict) else []

    def _grab(it):
        try:
            u = it.get("url")
            if not u:
                return None
            fr = web_fetch(u, 6000)
            txt = (fr.get("text") or "").strip()[:4000]
            if txt:
                return {"url": u, "title": (it.get("title") or u), "text": txt}
        except Exception:
            return None
        return None

    import concurrent.futures as _cf
    srcs = []
    try:
        with _cf.ThreadPoolExecutor(max_workers=6) as _ex:
            _res = list(_ex.map(_grab, links[:6]))
        srcs = [dict(r, n=i + 1) for i, r in enumerate([x for x in _res if x])]
    except Exception:
        srcs = []
    if not srcs:
        try:
            _wa = _web_answer(q)
            if _wa:
                return {"ok": True, "engine": "research", "out": _wa, "sources": []}
        except Exception:
            pass
        return {"ok": False, "err": "no sources (search/fetch empty)", "q": q}
    ctx = "\n\n".join("[%d] %s (%s)\n%s" % (s["n"], s["title"], s["url"], s["text"]) for s in srcs)
    sysp = ("Ti si GAMA istrazivac. Odgovori na pitanje KORISTECI SAMO date izvore. "
            "Svaku tvrdnju potkrijepi citatom [n]. Ako izvor ne pokriva tvrdnju, napisi 'bez dokaza'. "
            "Nikad ne izmisljaj. Na kraju navedi listu izvora. Pisi na bosanskom.")
    try:
        r = llm_chat([{"role": "system", "content": sysp},
                      {"role": "user", "content": str(question) + "\n\nIZVORI:\n" + ctx}], timeout=timeout)
        ans = (((r.get("message") or {}).get("content")) or "").strip()
    except Exception as e:
        return {"ok": False, "err": "sinteza: %s" % str(e)[:150]}
    if not ans:
        return {"ok": False, "err": "empty synthesis"}
    out = ans + "\n\n**Izvori:**\n" + "\n".join("[%d] %s" % (s["n"], s["url"]) for s in srcs)
    return {"ok": True, "engine": "research", "out": out, "sources": [s["url"] for s in srcs]}


