"""Extracted from gama_harness (gama_web_search); live harness context resolved at call time."""


def web_search(harness, q, n=6):
    """WEB_SEARCH_V4: parallel keyless+BYOK web search with URL dedup, spam filter and diagnostics.

    Priority: configured BYOK providers -> local/self-hosted SearXNG -> DuckDuckGo/Bing/Mojeek/
    Wikipedia -> optional public SearXNG. No keys are bundled; public installs work keyless.
    """
    h = harness
    _bing_html = h._bing_html
    _brave = h._brave
    _ddg_html = h._ddg_html
    _dead = h._dead
    _env_key = h._env_key
    _firecrawl = h._firecrawl
    _mojeek_html = h._mojeek_html
    _query_terms = h._query_terms
    _relevant = h._relevant
    _score_hit = h._score_hit
    _searxng = h._searxng
    _serpapi = h._serpapi
    _serper = h._serper
    _tavily = h._tavily
    _wikipedia = h._wikipedia
    _yacy = h._yacy
    os = h.os
    requests = h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed", "tried": {}}
    q = str(q or "").strip()
    if not q:
        return {"ok": False, "err": "empty query", "tried": {}}
    try:
        n = max(1, min(10, int(n or 6)))
    except Exception:
        n = 6
    terms = _query_terms(q)
    cands = []
    keyed = [("firecrawl", _firecrawl, "FIRECRAWL_API_KEY"), ("serper", _serper, "SERPER_API_KEY"),
             ("serpapi", _serpapi, "SERPAPI_API_KEY"), ("tavily", _tavily, "TAVILY_API_KEY"),
             ("brave", _brave, "BRAVE_API_KEY")]
    for name, fn, envn in keyed:
        if _env_key(envn) and not _dead(name):
            cands.append((name, fn))
    keyless = [("searxng", lambda qq, nn: _searxng(qq, nn), None),
               ("ddg", _ddg_html, None), ("bing", _bing_html, None),
               ("mojeek", _mojeek_html, None), ("wikipedia", _wikipedia, None),
               ("yacy", _yacy, None)]
    for name, fn, _ in keyless:
        if not _dead(name):
            cands.append((name, fn))
    pub = str(os.environ.get("GAMA_SEARXNG_PUBLIC", "") or "").strip()
    if pub and not _dead("searxng_pub"):
        cands.append(("searxng_pub", lambda qq, nn: _searxng(qq, nn, base=pub.split(",")[0].strip(), tag="searxng_pub")))

    import concurrent.futures as _cf
    tried = {}

    def _run_one(name, fn):
        try:
            res = fn(q, n) or []
            return name, [x for x in res if isinstance(x, dict) and str(x.get("url") or "").startswith("http")]
        except Exception:
            return name, []

    def _run_phase(phase_cands, deadline=13):
        got = []
        if not phase_cands:
            return got
        ex = _cf.ThreadPoolExecutor(max_workers=min(8, max(2, len(phase_cands))))
        futs = {ex.submit(_run_one, name, fn): name for name, fn in phase_cands}
        try:
            for fut in _cf.as_completed(futs, timeout=deadline):
                name = futs[fut]
                try:
                    nm, res = fut.result(timeout=0.5)
                except Exception:
                    nm, res = name, []
                tried[nm] = len(res)
                if res:
                    got.append((nm, res))
                if sum(_score_hit(x, terms) > 0 for _, rr in got for x in rr) >= n:
                    break
        except _cf.TimeoutError:
            pass
        finally:  # WEB_SEARCH_DEADLINE_V1: do not block on slow providers
            for fut, name in futs.items():
                if not fut.done():
                    fut.cancel()
            try:
                ex.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass
        return got

    # WEB_FAST_PRIORITY_V1: configured keys + local SearXNG first; only run slow keyless
    # fallbacks when priority sources did not return enough results.
    priority = [x for x in cands if x[0] in ("firecrawl", "serper", "serpapi", "tavily", "brave", "searxng")]
    fallback = [x for x in cands if x not in priority]
    collected = _run_phase(priority, deadline=12)
    if sum(_score_hit(x, terms) > 0 for _, r in collected for x in r) < n:
        collected += _run_phase(fallback, deadline=12)
    order = {name: i for i, (name, _) in enumerate(cands)}
    collected.sort(key=lambda pair: order.get(pair[0], 99))
    seen_url = set()
    host_n = {}
    loose_seen, loose_host_n = set(), {}
    strong, weak, loose = [], [], []
    from urllib.parse import urlparse as _up, urlunparse as _upu

    for name, res in collected:
        ranked = sorted(res, key=lambda it: -_score_hit(it, terms))
        for it in ranked:
            u = str(it.get("url") or "").strip()
            if not u.startswith("http"):
                continue
            p = _up(u)
            host = (p.netloc or "").lower()
            if host.startswith("www."):
                host = host[4:]  # WEB_SEARCH_HOST_V1: lstrip("www.") stripped w's too
            if not host or any(bad in host for bad in ("bing.com", "duckduckgo.com", "go.microsoft.com")):
                continue
            norm = _upu(("https", host, p.path.rstrip("/"), "", p.query.split("&utm_")[0], "")).lower()
            sc = _score_hit(it, terms)
            rec = {"url": u, "title": str(it.get("title") or "").strip()[:200],
                   "snippet": str(it.get("snippet") or "").strip()[:600], "src": it.get("src") or name}
            if sc <= 0:
                if ((_relevant(it, terms) or str(rec.get("snippet") or "").strip())
                        and norm not in loose_seen and loose_host_n.get(host, 0) < 2):
                    loose_seen.add(norm)
                    loose_host_n[host] = loose_host_n.get(host, 0) + 1
                    loose.append(rec)
                continue
            if norm in seen_url or host_n.get(host, 0) >= 2:
                continue
            seen_url.add(norm)
            host_n[host] = host_n.get(host, 0) + 1
            (strong if sc >= 2 or len(terms) < 3 else weak).append(rec)
    out = (strong + weak)[:n]
    _loose_used = False
    if len(out) < min(n, 3):
        for _rec in loose:
            if len(out) >= n:
                break
            if _rec.get("url") in {x.get("url") for x in out}:
                continue
            out.append(dict(_rec, loose=True))
            _loose_used = True
    if not out:
        return {"ok": False, "err": "no results", "tried": tried}
    _via = "+".join(sorted(set(str(x.get("src") or "?") for x in out)))
    if _loose_used:
        _via += "+fallback"
    return {"ok": True, "count": len(out), "results": out,
            "via": _via, "tried": tried}


