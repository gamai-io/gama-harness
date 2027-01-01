"""Extracted from gama_harness (_http_hook_call) into gama_core.hooks.http_hook_call; live harness context resolved at call time."""


def _http_hook_call(harness, h, payload):
    """Call HTTP hook; return (rc, stdout, stderr). Only 2xx = success (JSON body).

    Network/HTTP errors are raised as exception -> _run_hooks treats them as fail-open for HTTP.
    """
    _h = harness
    _hook_expand_env = _h._hook_expand_env
    json = _h.json
    import urllib.request as _ur
    hp = h.get("http") or {}
    url = _hook_expand_env(hp.get("url") or "")
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("http hook: url mora biti http(s)")
    hdrs = {"Content-Type": "application/json", "User-Agent": "gama-harness-hooks/1"}
    for k, v in (hp.get("headers") or {}).items():
        hdrs[str(k)] = _hook_expand_env(v)
    method = str(hp.get("method") or "POST").upper()
    data = None
    if method in ("POST", "PUT", "PATCH"):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = _ur.Request(url, data=data, headers=hdrs, method=method)
    with _ur.urlopen(req, timeout=float(h["timeout_s"])) as r:
        code = int(getattr(r, "status", 200) or 200)
        raw = r.read(65536)
    text = raw.decode("utf-8", "replace").strip()
    if code < 200 or code >= 300:
        raise RuntimeError("http %d" % code)
    return 0, text, ""

