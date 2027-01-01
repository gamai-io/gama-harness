"""Extracted HarnessHandler helper methods from gama_harness.py (2027-01-01)."""


class _ExtractedHarnessHandlerMethods:
    def handle(harness, self):
        h = harness
        _HANDLER_REJECTED = h._HANDLER_REJECTED
        _HANDLER_SEM = h._HANDLER_SEM
        _LONG_STREAM_SEM = h._LONG_STREAM_SEM
        try:
            _hp = str(getattr(self, "path", "") or "").split("?", 1)[0]
        except Exception:
            _hp = ""
        _cheap = _hp in ("/health", "/metrics", "/stop", "/version")
        _long = _hp in ("/stream", "/sse", "/term/stream", "/eyes.mjpg") or (_hp.startswith("/share/") and _hp.endswith("/events"))
        _acquired = False
        _acq_long = False
        if _long:  # LONG_STREAM_SEM_V1: SSE/PTY/MJPEG must not exhaust the shared handler pool
            _acq_long = _LONG_STREAM_SEM.acquire(timeout=2)
            if not _acq_long:
                try:
                    self.close_connection = True
                except Exception:
                    pass
                return
        elif not _cheap:
            _acquired = _HANDLER_SEM.acquire(timeout=20)
            if not _acquired:
                try:
                    _HANDLER_REJECTED[0] += 1
                    self.close_connection = True
                except Exception:
                    pass
                return
        try:
            return super(h.HarnessHandler, self).handle()
        finally:
            if _acquired:
                try:
                    _HANDLER_SEM.release()
                except Exception:
                    pass
            if _acq_long:
                try:
                    _LONG_STREAM_SEM.release()
                except Exception:
                    pass

    def _method_not_allowed(harness, self):
        h = harness
        _http_json = h._http_json
        try:
            self.close_connection = True
        except Exception:
            pass
        return _http_json(self, 405, {"ok": False, "err": "method not allowed", "allow": "GET, POST",
                                      "method": str(getattr(self, "command", "") or "")},
                          headers={"Allow": "GET, POST", "Connection": "close"})

    def _bearer_token(harness, self):
        h = harness
        try:
            _a = str(self.headers.get("Authorization") or "").strip()
            if _a.lower().startswith("bearer "):
                return _a[7:].strip()
        except Exception:
            pass
        return ""

    def _auth_ok(harness, self):
        h = harness
        CONFIG = h.CONFIG
        _eph_token = h._eph_token
        _hmac_eq = h._hmac_eq
        _oidc_token_ok = h._oidc_token_ok
        _route_scope = h._route_scope
        os = h.os
        _flag = str(os.environ.get("GAMA_AUTH_TOKENS", "") or "").strip().lower()
        if _flag in ("1", "true", "on", "yes"):
            try:
                import gama_auth as _ga
                _tok = str(self.headers.get("X-Token") or "") or (self._bearer_token() if hasattr(self, "_bearer_token") else "")
                # AUTH_MAIN_TOKEN_V1: the deployment token in config.env/.env stays valid in multi-token mode.
                _main_t = str(CONFIG.get("token") or "")
                if _main_t and _tok and _hmac_eq(_tok, _main_t):
                    return True
                _old_t = str(CONFIG.get("token_old") or "")
                if _old_t and _tok and _hmac_eq(_tok, _old_t):
                    return True
                _path = str(os.environ.get("GAMA_AUTH_TOKENS_PATH") or os.environ.get("GAMA_AUTH_TOKENS_FILE") or getattr(_ga, "DEFAULT_TOKENS_PATH", "") or "")
                _cmd = str(getattr(self, "command", "GET") or "GET").upper()
                _p = str(getattr(self, "path", "") or "").split("?", 1)[0].strip().lower()
                _scope = _route_scope(_p, _cmd)
                # LOOPBACK_TRUST_MULTITOKEN_V1: local root process (no proxy headers)
                try:
                    _pxm = any(self.headers.get(x) for x in (
                        "X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP",
                        "True-Client-IP", "X-Forwarded-Host"))
                    if (not _pxm and self.client_address[0] in ("127.0.0.1", "::1")
                            and self._loopback_host_ok()
                            and str(os.environ.get("GAMA_REQUIRE_TOKEN_LOOPBACK", "1")).strip().lower()
                            not in ("1", "true", "on", "yes")):
                        return True
                except Exception:
                    pass
                _er0 = _eph_token(_tok)
                if _er0 is not None:
                    return str(_scope or "read").lower() in [str(x).lower() for x in (_er0.get("scopes") or [])]
                _r = _ga.check(_tok, _scope, _path)
                if not isinstance(_r, dict) or not _r.get("ok"):
                    if _oidc_token_ok(_tok, _scope):
                        return True
                    return False
                _a = _ga.allow(str(_r.get("id") or ""), 1, _path)
                return bool(isinstance(_a, dict) and _a.get("ok"))
            except Exception:
                pass
        _px = any(self.headers.get(x) for x in ("X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP", "True-Client-IP", "X-Forwarded-Host"))
        if (not _px and self.client_address[0] in ("127.0.0.1", "::1") and self._loopback_host_ok()
                and os.environ.get("GAMA_REQUIRE_TOKEN_LOOPBACK", "1").strip().lower() not in ("1", "true", "yes", "on")):
            return True
        # AUTH_HARDEN_V1: fail-closed + timing-safe
        token = str(CONFIG.get("token") or "")
        _h = self.headers.get("X-Token") or ""
        if not _h:
            try:
                _h = self._bearer_token()  # CRITICAL_BEARER_V1
            except Exception:
                _h = ""
        # OIDC_SINGLE_TOKEN_V1: a verified OIDC JWT works even when multi-token auth is off.
        _scope1 = _route_scope(str(getattr(self, "path", "") or "").split("?", 1)[0],
                               str(getattr(self, "command", "GET") or "GET"))
        if not token:
            return bool(_h) and _oidc_token_ok(_h, _scope1)
        if _hmac_eq(_h, token):
            return True
        _er1 = _eph_token(_h)
        if _er1 is not None:
            return str(_scope1 or "read").lower() in [str(x).lower() for x in (_er1.get("scopes") or [])]
        _old = str(CONFIG.get("token_old") or "")
        if bool(_old) and _hmac_eq(_h, _old):
            return True
        return bool(_h) and _oidc_token_ok(_h, _scope1)

    def _client_token(harness, self):
        h = harness
        _t = str(self.headers.get("X-Token") or "")
        if _t:
            return _t
        try:
            return str(self._bearer_token() or "")
        except Exception:
            return ""

    def _loopback_host_ok(harness, self):
        """LOOPBACK_HOST_ALLOWLIST_V1: DNS-rebinding Host header must be local/configured."""
        h = harness
        CONFIG = h.CONFIG
        os = h.os
        urllib = h.urllib
        try:
            _h = str(self.headers.get("Host") or "").strip().lower()
            if not _h:
                return True
            _name = urllib.parse.urlsplit("//" + _h).hostname or ""
            if not _name:
                return False
            if _name in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
                return True
            _allow = set()
            for _v in (os.environ.get("GAMA_HOST"), os.environ.get("HARNESS_HOST"),
                       str(CONFIG.get("host") or "")):
                _v = str(_v or "").strip().lower().split("%")[0]
                if _v and _v not in ("0.0.0.0", "::"):
                    _allow.add(_v)
            return _name in _allow
        except Exception:
            return False

    def _is_loopback_client(harness, self):
        h = harness
        _px = any(self.headers.get(x) for x in ("X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP",
                                                "True-Client-IP", "X-Forwarded-Host"))
        return (not _px) and (self.client_address[0] in ("127.0.0.1", "::1"))

    def _private_client(harness, self):
        h = harness
        try:
            import ipaddress as _ipa
            a = _ipa.ip_address(str(self.client_address[0]))
            return a.is_loopback or a.is_private or str(a).startswith("100.")
        except Exception:
            return False

    def _body_dict_or_400(harness, self):
        """BODY_DICT_V1: returns dict or None (response already sent). Never double-responds."""
        h = harness
        _http_json = h._http_json
        _b = self._read_body()
        if _b is None:
            return None
        if not isinstance(_b, dict):
            return _http_json(self, 400, {"ok": False, "err": "body must be a JSON object"}) or None
        return _b

    def _read_body(harness, self, max_bytes=None):
        """Return the body dict; if the body is too large send 413 and return None.
        BODY_SENTINEL_V1: the caller MUST `if x is None: return` (no second response on the same connection)."""
        h = harness
        _http_json = h._http_json
        json = h.json
        try:
            self._body_read = True  # BODY_CONSUMED_V1 (2026-12-02): za keep-alive desync guard
            _te = str(self.headers.get("Transfer-Encoding") or "").strip().lower()
            if _te and _te != "identity":  # BODY_TE_REJECT_V1: no chunked smuggling
                try:
                    _rb = json.dumps({"ok": False, "err": "Transfer-Encoding not supported"}).encode()
                    self.send_response(411)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(_rb)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(_rb)
                except Exception:
                    pass
                try:
                    self.close_connection = True
                except Exception:
                    pass
                return None
            _cls = self.headers.get_all("Content-Length") or []
            if len(_cls) > 1:   # BODY_DUP_CL_V1: duplicate Content-Length is suspicious -> 400
                self.send_response(400)
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                return None
            length = int(self.headers.get("Content-Length") or 0)
        except Exception:
            length = 0
        _cap_b = int(max_bytes if max_bytes else (2 * 1024 * 1024))  # BODY_CAP_V2
        if length > _cap_b:
            try:
                _rb = json.dumps({"ok": False, "err": "body too large", "max_bytes": _cap_b}).encode()
                self.send_response(413)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(_rb)))
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    self.wfile.write(_rb)
                except Exception:
                    pass
                try:
                    self.close_connection = True
                except Exception:
                    pass
            except Exception:
                pass
            return None
        if length <= 0:
            return {}
        try:
            _raw = self.rfile.read(length).decode("utf-8", "replace") or "{}"
            _parsed = json.loads(_raw)
            if _parsed is None:      # BODY_NULL_V1: JSON "null" caused a hang (no response)
                return {}
            return _parsed
        except Exception:
            try:
                return _http_json(self, 400, {"ok": False, "err": "invalid JSON"}) or None
            except Exception:
                return None

    def do_OPTIONS(harness, self):  # CORS_OPTIONS_V1
        h = harness
        _cors_allow_origin = h._cors_allow_origin
        self.send_response(204)
        _acao = _cors_allow_origin(self.headers.get("Origin"), (self.headers.get("X-Forwarded-Host") or self.headers.get("Host")))  # CORS_SAFE_V1
        if _acao:
            self.send_header("Access-Control-Allow-Origin", _acao)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Headers",
                         "Content-Type, X-Token, Authorization, X-Gama-Model, X-Gama-Profile, X-Gama-Source")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(harness, self):
        h = harness
        _CUR_TOKEN_V = h._CUR_TOKEN_V
        _req_begin = h._req_begin
        _req_end = h._req_end
        try:  # GET_TOKEN_CTX_V1: GET handlers must see the request token (owner window bypass fix)
            _CUR_TOKEN_V.set(self._client_token())
        except Exception:
            pass
        _rid = _req_begin("GET", self.path)
        try:
            return self._do_GET_impl()
        finally:
            try:
                _CUR_TOKEN_V.set("")
            except Exception:
                pass
            _req_end(_rid)

    def do_POST(harness, self):
        h = harness
        _CHAT_PATHS = h._CHAT_PATHS
        _CHAT_SEM = h._CHAT_SEM
        _CHAT_T = h._CHAT_T
        _CUR_TOKEN_V = h._CUR_TOKEN_V
        _QUEUE_MAX = h._QUEUE_MAX
        _QUEUE_STATE = h._QUEUE_STATE
        _RATE_LOCK = h._RATE_LOCK
        _cors_allow_origin = h._cors_allow_origin
        _http_json = h._http_json
        _rate_allow = h._rate_allow
        _req_begin = h._req_begin
        _req_end = h._req_end
        os = h.os
        time = h.time
        try:
            _orig = str(self.headers.get("Origin") or "").strip()
            _p_og = str(self.path or "").split("?", 1)[0]
            if _orig and _p_og != "/ui/share-target" and _cors_allow_origin(_orig, (self.headers.get("X-Forwarded-Host") or self.headers.get("Host"))) is None:
                return _http_json(self, 403, {"ok": False, "err": "cross-origin request blocked"})
            # Even without Origin (simple form POST), require JSON for mutating endpoints
            _ct_post = str(self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            _len_post = int(self.headers.get("Content-Length") or 0)
            if _len_post > 0:
                _p0 = str(self.path or "").split("?", 1)[0]
                _ct_ok = (_ct_post == "application/json"
                          or (_ct_post.startswith("multipart/") and _p0 in ("/session/upload", "/ui/share-target", "/stt")))
                if _p0 in ("/session/upload", "/ui/share-target", "/stt"):
                    _ct_ok = True
                if not _ct_ok:
                    return _http_json(self, 415, {"ok": False, "err": "Content-Type must be application/json"})
        except Exception:
            pass
        try:
            if str(self.path or "").startswith(("/chat", "/smart", "/agent")):
                _CHAT_T.t0 = time.time()
        except Exception:
            pass
        _rid = _req_begin("POST", self.path)
        _need_sem = self.path.split("?", 1)[0] in _CHAT_PATHS
        if _need_sem:
            _rtok0 = self.headers.get("X-Token") or ""
            if not _rtok0:
                try: _rtok0 = self._bearer_token()
                except Exception: _rtok0 = ""
            if not _rate_allow(_rtok0 or self.client_address[0]):  # RATE_LIMIT_V1
                try:
                    return _http_json(self, 429, {"ok": False, "err": "too many requests",
                                                  "retry_after": 2}, headers={"Retry-After": "2"})
                except Exception:
                    return
            try:
                _wait_s = float(os.environ.get("GAMA_CHAT_WAIT", "120"))
            except Exception:
                _wait_s = 25.0
            _qfull = False
            try:
                with _RATE_LOCK:
                    if _QUEUE_STATE["n"] >= _QUEUE_MAX:
                        _qfull = True
                    else:
                        _QUEUE_STATE["n"] += 1
            except Exception:
                pass
            if _qfull:
                try:
                    return _http_json(self, 429, {"ok": False, "err": "queue full, try again",
                                                  "retry_after": 5}, headers={"Retry-After": "5"})
                except Exception:
                    return
            try:
                _got_slot = _CHAT_SEM.acquire(timeout=max(0.0, _wait_s))
            finally:
                try:
                    with _RATE_LOCK:
                        _QUEUE_STATE["n"] = max(0, int(_QUEUE_STATE["n"]) - 1)
                except Exception:
                    pass
            if not _got_slot:
                try:
                    return _http_json(self, 429, {"ok": False, "err": "busy, try again",
                                                  "retry_after": 5}, headers={"Retry-After": "5"})
                except Exception:
                    return
        try:  # POST_TOKEN_CTX_V1: token available to all POST handlers
            _CUR_TOKEN_V.set(self._client_token())
        except Exception:
            pass
        try:
            return self._do_POST_impl()
        finally:
            if _need_sem:
                try:
                    _CHAT_SEM.release()
                except Exception:
                    pass
            try:
                _CUR_TOKEN_V.set("")
            except Exception:
                pass
            _req_end(_rid)


handle = _ExtractedHarnessHandlerMethods.handle
_method_not_allowed = _ExtractedHarnessHandlerMethods._method_not_allowed
_bearer_token = _ExtractedHarnessHandlerMethods._bearer_token
_auth_ok = _ExtractedHarnessHandlerMethods._auth_ok
_client_token = _ExtractedHarnessHandlerMethods._client_token
_loopback_host_ok = _ExtractedHarnessHandlerMethods._loopback_host_ok
_is_loopback_client = _ExtractedHarnessHandlerMethods._is_loopback_client
_private_client = _ExtractedHarnessHandlerMethods._private_client
_body_dict_or_400 = _ExtractedHarnessHandlerMethods._body_dict_or_400
_read_body = _ExtractedHarnessHandlerMethods._read_body
do_OPTIONS = _ExtractedHarnessHandlerMethods.do_OPTIONS
do_GET = _ExtractedHarnessHandlerMethods.do_GET
do_POST = _ExtractedHarnessHandlerMethods.do_POST
