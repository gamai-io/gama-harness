"""Extracted from gama_harness (tool_deep_search) into gama_core.tools.tool_deep_search; live harness context resolved at call time."""


def tool_deep_search(harness, q, mode="auto", k=8):
    """GAMA_SEARCH_TOOL_V2: :7132/search (fast/deep/auto) with reliable web_search fallback."""
    h = harness
    os = h.os
    web_search = h.web_search
    import urllib.request as _u, json as _js
    q = str(q or "").strip()
    if not q:
        return {"ok": False, "err": "treba q"}
    _toks = [str(os.environ.get("GAMA_HARNESS_TOKEN") or ""), str(os.environ.get("GAMA_HC_TOKEN") or "")]
    _toks = [x for x in _toks if x]
    if _toks:
        for _tok in _toks:
            try:
                body = _js.dumps({"q": q, "mode": mode, "k": int(k or 8)}).encode()
                req = _u.Request("http://127.0.0.1:7132/search", data=body,
                                 headers={"Content-Type": "application/json", "X-Token": _tok},
                                 method="POST")
                j = _js.loads(_u.urlopen(req, timeout=12).read().decode())
                if isinstance(j, dict) and (j.get("ok") or j.get("results") or j.get("answer")):
                    return j
            except Exception:
                pass
    try:
        wr = web_search(q, max(1, min(10, int(k or 8))))
        if wr and wr.get("ok") and wr.get("results"):
            res = wr["results"]
            ans = "\n".join(str(x.get("snippet") or x.get("title") or "")[:300]
                             for x in res[:5] if str(x.get("snippet") or x.get("title") or "").strip())
            return {"ok": True, "results": [{"title": x.get("title"), "url": x.get("url"),
                                             "snippet": x.get("snippet"), "source": x.get("src")} for x in res],
                    "answer": ans[:2000], "via": "web_search_fallback",
                    "tried": wr.get("tried") or {}}
        return {"ok": False, "err": (wr or {}).get("err") or "no results", "tried": (wr or {}).get("tried") or {}}
    except Exception as e:
        return {"ok": False, "err": "search: %s" % str(e)[:150]}

