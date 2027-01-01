"""Extracted from gama_harness (multi_ask) into gama_core.llm.multi_ask; live harness context resolved at call time."""


def multi_ask(harness, question, timeout=120):
    h = harness
    _provider_list = h._provider_list
    _resolve_provider_key = h._resolve_provider_key
    requests = h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    import concurrent.futures
    provs = _provider_list("llm")

    def one(p):
        base = str(p.get("base") or "").rstrip("/")
        key = _resolve_provider_key(p.get("key"))
        m = p.get("model") or "?"
        if not base:
            return m, None
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = "Bearer " + key
        try:
            r = requests.post(base + "/chat/completions",
                              json={"model": m, "messages": [{"role": "user", "content": question}],
                                    "temperature": 0.2}, headers=headers, timeout=timeout)
            r.raise_for_status()
            ch = (r.json() or {}).get("choices") or [{}]
            return m, (ch[0].get("message") or {}).get("content", "")
        except Exception as e:
            return m, "ERR " + str(e)[:100]

    out = {}
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(provs))) as ex:
            for m, ans in ex.map(one, provs):
                out[m] = ans
    except Exception as e:
        return {"ok": False, "err": str(e)}
    return {"ok": True, "answers": out}

