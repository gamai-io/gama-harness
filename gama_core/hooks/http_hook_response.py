"""Extracted from gama_harness (_http_hook_response) into gama_core.hooks.http_hook_response; live harness context resolved at call time."""


def _http_hook_response(harness, url, body, headers):
    """HTTP_HOOKS_V1 (OpenCode 2.4.4 parity): let session.http.request plugins answer model calls."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _HookHTTPResponse = h._HookHTTPResponse
    log = h.log
    os = h.os
    try:
        if str(os.environ.get("GAMA_HTTP_HOOKS") or "").strip() == "0":
            return None
        import gama_http_hooks as _HH
        try:
            _sid = str(_CUR_SID_V.get() or "")
        except Exception:
            _sid = ""
        _rep = _HH.dispatch(url, method="POST", headers=dict(headers or {}), body=body, sid=_sid)
        if _rep.get("handled") and isinstance(_rep.get("response"), dict):
            _resp = _rep["response"]
            _hr = _HookHTTPResponse(_resp.get("status", 200), _resp.get("headers"), _resp.get("body"))
            try:
                log("HTTP_HOOK_RESPONSE_V1: url=%s status=%s" % (str(url)[:100], _hr.status_code))
            except Exception:
                pass
            return _hr
    except Exception as _he:
        try:
            log("HTTP_HOOKS greska (fail-open): %s" % str(_he)[:150], "warn")
        except Exception:
            pass
    return None

