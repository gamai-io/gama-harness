"""Extracted from gama_harness (gama_provider_detect_local); live harness context resolved at call time."""


def provider_detect_local(harness, base_in=""):
    """DETECT_LOCAL_MODELS_V1: find a local OpenAI-compatible server (Ollama/LM Studio/llama.cpp)
    and list installed models. Loopback only."""
    h = harness
    requests = h.requests
    urllib = h.urllib
    try:
        _in = str(base_in or "").strip().rstrip("/")
        _cands = []
        if _in:
            _root = _in[:-3] if _in.endswith("/v1") else _in
            if "11434" in _root or "ollama" in _root.lower():
                _cands.append(("ollama", _root, _root + "/v1"))
            else:
                _cands.append(("ollama", _root, _root + "/v1"))
                _cands.append(("openai", _root, _in if _in.endswith("/v1") else _in + "/v1"))
        else:
            _cands = [
                ("ollama", "http://127.0.0.1:11434", "http://127.0.0.1:11434/v1"),
                ("openai", "http://127.0.0.1:1234", "http://127.0.0.1:1234/v1"),
                ("openai", "http://127.0.0.1:8080", "http://127.0.0.1:8080/v1"),
            ]
        _allowed_host = ("127.0.0.1", "localhost", "::1", "[::1]")
        _seen_url = set()
        for kind, root, v1 in _cands:
            try:
                _host = (urllib.parse.urlsplit(root).hostname or "").lower()
                if _host not in ("127.0.0.1", "localhost", "::1"):
                    continue
                if root in _seen_url:
                    continue
                _seen_url.add(root)
            except Exception:
                continue
            _names = []
            if kind == "ollama":
                try:
                    _r = requests.get(root + "/api/tags", timeout=2.5, headers={"User-Agent": "GAMACODE-local-detect"})
                    if _r.ok:
                        for _m in ((_r.json() or {}).get("models") or []):
                            _n = str((_m or {}).get("name") or (_m or {}).get("model") or "").strip()
                            if _n and _n not in _names:
                                _names.append(_n)
                except Exception:
                    pass
                if not _names:
                    try:
                        _r = requests.get(v1 + "/models", timeout=2.5, headers={"User-Agent": "GAMACODE-local-detect"})
                        if _r.ok:
                            for _m in ((_r.json() or {}).get("data") or []):
                                _n = str((_m or {}).get("id") or "").strip()
                                if _n and _n not in _names:
                                    _names.append(_n)
                    except Exception:
                        pass
            else:
                try:
                    _r = requests.get(v1 + "/models", timeout=2.5, headers={"User-Agent": "GAMACODE-local-detect"})
                    if _r.ok:
                        for _m in ((_r.json() or {}).get("data") or []):
                            _n = str((_m or {}).get("id") or "").strip()
                            if _n and _n not in _names:
                                _names.append(_n)
                except Exception:
                    pass
            if _names:
                return {"ok": True, "found": True, "provider": kind, "base": v1,
                        "models": _names[:100], "count": len(_names)}
        return {"ok": False, "found": False,
                "err": "No local AI server found. Start Ollama (http://127.0.0.1:11434), LM Studio (:1234) or llama.cpp (:8080), then try again.",
                "hint": "Install Ollama from ollama.com, run: ollama pull local-model-9b-q8-v8-t10 (or any model), keep Ollama running."}
    except Exception as _de:
        return {"ok": False, "found": False, "err": "local detect error: %s" % str(_de)[:160]}


