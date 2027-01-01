"""Extracted from gama_harness (gama_http_json); live harness context resolved at call time."""


def http_json(harness, handler, code, obj, headers=None, raw=False):
    h = harness
    _CHAT_HIST_CTX = h._CHAT_HIST_CTX
    _CHAT_T = h._CHAT_T
    _chat_hist_save = h._chat_hist_save
    _cors_allow_origin = h._cors_allow_origin
    _push_notify_async = h._push_notify_async
    _secret_guard = h._secret_guard
    _security_headers = h._security_headers
    _strip_tool_markup = h._strip_tool_markup
    json = h.json
    time = h.time
    try:
        if isinstance(obj, dict) and str(getattr(handler, "path", "")).split("?", 1)[0] in ("/chat", "/v1/chat"):
            import gama_truth as _GTt
            _GTt.finalize(obj)
    except Exception:
        pass
    try:
        _hctx = _CHAT_HIST_CTX.get()
        if _hctx is not None:
            _CHAT_HIST_CTX.set(None)
            if isinstance(obj, dict):
                _hsid, _htxt = _hctx
                _hsay = obj.get("say") or obj.get("answer") or obj.get("content") or obj.get("text") or ""
                if (isinstance(_hsay, str) and _hsay.strip() and str(_hsid or "").strip()
                        and str(_htxt or "").strip() and obj.get("ok") is not False
                        and not obj.get("stopped") and not obj.get("timeout")):
                    _chat_hist_save(_hsid, _htxt, _hsay)
                    try:  # WEBPUSH_CHAT_DONE_V1
                        if not obj.get("background") and str(getattr(handler, "path", "")).split("?", 1)[0] in ("/chat", "/v1/chat"):
                            _push_notify_async("GAMACODE — answer ready", str(_hsay)[:140], tag="done-" + str(_hsid)[:12],
                                               url="/ui?sid=" + str(_hsid))
                    except Exception:
                        pass
    except Exception:
        pass
    try:
        # so the next request on the same keep-alive connection gets parsed as a method -> HTTP 501.
        if str(getattr(handler, "command", "") or "").upper() in ("POST", "PUT", "PATCH") \
                and not getattr(handler, "_body_read", False):
            try:
                handler.close_connection = True
            except Exception:
                pass
            headers = dict(headers or {})
            headers.setdefault("Connection", "close")
    except Exception:
        pass
    try:  # WWW_AUTH_V1: standardni 401 marker
        if int(code) == 401:
            headers = dict(headers or {})
            headers.setdefault("WWW-Authenticate", 'Bearer realm="gama-harness"')
    except Exception:
        pass
    try:  # CORS_SAFE_ALL_V1: same allowlist on normal JSON responses, not just preflight/download
        _acao2 = _cors_allow_origin(getattr(handler, "headers", {}).get("Origin"),
                                    getattr(handler, "headers", {}).get("Host"))
        if _acao2:
            headers = dict(headers or {})
            headers.setdefault("Access-Control-Allow-Origin", _acao2)
            headers.setdefault("Vary", "Origin")
    except Exception:
        pass
    try:
        if isinstance(obj, dict):
            try:
                _pth = str(getattr(handler, "path", "") or "")
                _t0x = getattr(_CHAT_T, "t0", None)
                if _pth.startswith(("/chat", "/smart", "/agent")) and _t0x and "elapsed_ms" not in obj:
                    obj["elapsed_ms"] = int((time.time() - _t0x) * 1000)
            except Exception:
                pass
        if isinstance(obj, dict):
            for _k in ("say", "answer", "content", "text"):
                if raw and _k == "text":
                    continue
                _v = obj.get(_k)
                if isinstance(_v, str):
                    obj[_k] = _secret_guard(_strip_tool_markup(_v), "")  # _HTTP_JSON_SECRET_GUARD_V1
                elif isinstance(_v, dict) and isinstance(_v.get("content"), str):
                    _v["content"] = _secret_guard(_strip_tool_markup(_v["content"]), "")
            if isinstance(obj.get("err"), str):
                obj["err"] = _secret_guard(obj["err"], "")
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    except Exception:
        body = b'{"ok":false,"err":"serialize"}'
    # (ConnectionReset/BrokenPipe from handler.end_headers) -> no traceback in the journal.
    try:
        handler.send_response(code)
        try:
            _sec = dict(_security_headers())  # SEC_HEADERS_V1
            _sec.update({str(_k): str(_v) for _k, _v in (headers or {}).items()})
            for _hk, _hv in _sec.items():
                handler.send_header(str(_hk), str(_hv))
        except Exception:
            pass
        handler.send_header("Content-Type", "application/json; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
    except Exception:
        return False
    try:
        handler.wfile.write(body)
    except Exception:
        pass


