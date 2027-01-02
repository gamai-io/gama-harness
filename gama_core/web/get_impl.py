"""Extracted from gama_harness (HarnessHandler._do_GET_impl) into gama_core.web.get_impl; live harness context resolved at call time."""


class _ExtractedHarnessHandlerMethods:
    def _do_GET_impl(harness, self):
        h = harness
        CONFIG = h.CONFIG
        DATA_DIR = h.DATA_DIR
        DEAD_UNTIL = h.DEAD_UNTIL
        EYES_CTX = h.EYES_CTX
        EYES_LATEST = h.EYES_LATEST
        EYES_LOCK = h.EYES_LOCK
        EYES_TTL = h.EYES_TTL
        HIST_REASON_MAX = h.HIST_REASON_MAX
        NODE_OS = h.NODE_OS
        PROVIDERS = h.PROVIDERS
        RES = h.RES
        RULES_MAX_CHARS = h.RULES_MAX_CHARS
        SESSIONS = h.SESSIONS
        SESSIONS_LOCK = h.SESSIONS_LOCK
        SESS_META = h.SESS_META
        STOP_PATH = h.STOP_PATH
        TOOLS = h.TOOLS
        WORKDIR = h.WORKDIR
        _ACTIVE_SUBS = h._ACTIVE_SUBS
        _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
        _ALIAS_TOOLS = h._ALIAS_TOOLS
        _BG_JOBS = h._BG_JOBS
        _BG_LOCK = h._BG_LOCK
        _BG_SUBS = h._BG_SUBS
        _BG_SUBS_LOCK = h._BG_SUBS_LOCK
        _CTX_STATS = h._CTX_STATS
        _CTX_STATS_LOCK = h._CTX_STATS_LOCK
        _FASTPATH_CORE = h._FASTPATH_CORE
        _FILES_RUNTIME_RE = h._FILES_RUNTIME_RE
        _FILES_SEARCH_IGNORE = h._FILES_SEARCH_IGNORE
        _GAMA_OUT_DIR = h._GAMA_OUT_DIR
        _GENERAL_BLOCK_TOOLS = h._GENERAL_BLOCK_TOOLS
        _GHCF = h._GHCF
        _GI = h._GI
        _GPERC = h._GPERC
        _MCPM = h._MCPM
        _NODES_CACHE = h._NODES_CACHE
        _PENDING_EDITS = h._PENDING_EDITS
        _PENDING_LOCK = h._PENDING_LOCK
        _PERM_FILE = h._PERM_FILE
        _REGISTRY = h._REGISTRY
        _REPO_FILES_CAP = h._REPO_FILES_CAP
        _SID_MODEL_LOCK = h._SID_MODEL_LOCK
        _SID_MODEL_OVERRIDE = h._SID_MODEL_OVERRIDE
        _STEER_LOCK = h._STEER_LOCK
        _TELE = h._TELE
        _TERMS = h._TERMS
        _TOOL_CACHE = h._TOOL_CACHE
        _TOOL_ERR_LOCK = h._TOOL_ERR_LOCK
        _TOOL_ERR_STATS = h._TOOL_ERR_STATS
        _TOOL_LAT = h._TOOL_LAT
        _TOOL_LAT_LOCK = h._TOOL_LAT_LOCK
        _TOOL_SLOW_EVENTS = h._TOOL_SLOW_EVENTS
        _TOOL_SLOW_S = h._TOOL_SLOW_S
        _USAGE = h._USAGE
        _USAGE_LOCK = h._USAGE_LOCK
        _admin_panel_data = h._admin_panel_data
        _admin_system_data = h._admin_system_data
        _bg_get = h._bg_get
        _brain_hdr = h._brain_hdr
        _ck_load = h._ck_load
        _code_project_dir = h._code_project_dir
        _compact_archive_read = h._compact_archive_read
        _context_window = h._context_window
        _cors_allow_origin = h._cors_allow_origin
        _ct_get = h._ct_get
        _ct_list = h._ct_list
        _device_auth_allowed = h._device_auth_allowed
        _eph_issue = h._eph_issue
        _evlog_read = h._evlog_read
        _external_profile = h._external_profile
        _extract_b64 = h._extract_b64
        _eyes_bytes = h._eyes_bytes
        _eyes_shrink = h._eyes_shrink
        _feedback_summary = h._feedback_summary
        _files_search = h._files_search
        _files_workspace_root = h._files_workspace_root
        _fleet_grid_data = h._fleet_grid_data
        _fleet_thumb_path = h._fleet_thumb_path
        _fs_deny_name = h._fs_deny_name
        _fs_ok = h._fs_ok
        _grant_info = h._grant_info
        _health_ident = h._health_ident
        _health_payload = h._health_payload
        _hist_for_agent = h._hist_for_agent
        _hist_steps_compact = h._hist_steps_compact
        _hist_tokens = h._hist_tokens
        _hmac_eq = h._hmac_eq
        _hooks_admin = h._hooks_admin
        _http_json = h._http_json
        _infer_reasoning_levels = h._infer_reasoning_levels
        _invite_take = h._invite_take
        _is_local_target = h._is_local_target
        _is_owner_token = h._is_owner_token
        _join_rate_ok = h._join_rate_ok
        _kill_active_pgids = h._kill_active_pgids
        _live_get = h._live_get
        _manifest_stats = h._manifest_stats
        _mcp_bridge = h._mcp_bridge
        _mcp_cfg_count = h._mcp_cfg_count
        _mcp_is_mgr = h._mcp_is_mgr
        _mcp_mgr = h._mcp_mgr
        _memory_http_sanitize = h._memory_http_sanitize
        _model_health = h._model_health
        _models_health = h._models_health
        _models_rich = h._models_rich
        _models_with_health = h._models_with_health
        _nt3_schedule = h._nt3_schedule
        _nt4_mcp_disabled = h._nt4_mcp_disabled
        _perm_list = h._perm_list
        _perm_project = h._perm_project
        _plan_id_ok = h._plan_id_ok
        _plan_path = h._plan_path
        _plan_read = h._plan_read
        _policy_load = h._policy_load
        _product_desktop = h._product_desktop
        _profile = h._profile
        _profile_default = h._profile_default
        _profile_norm = h._profile_norm
        _profile_tool_blocked = h._profile_tool_blocked
        _prometheus_text = h._prometheus_text
        _provider_list = h._provider_list
        _provider_settings_state = h._provider_settings_state
        _push_vapid_keys = h._push_vapid_keys
        _query_token_allowed = h._query_token_allowed
        _queue = h._queue
        _queue_get = h._queue_get
        _repo_files_search = h._repo_files_search
        _repo_from_text = h._repo_from_text
        _rewind_load = h._rewind_load
        _rules_load = h._rules_load
        _running_has = h._running_has
        _runs_path = h._runs_path
        _secret_guard = h._secret_guard
        _security_headers = h._security_headers
        _sess_can_access = h._sess_can_access
        _sess_export = h._sess_export
        _sess_export_html = h._sess_export_html
        _sess_export_md = h._sess_export_md
        _sess_guard = h._sess_guard
        _session_cost_24h = h._session_cost_24h
        _session_limit_usd = h._session_limit_usd
        _session_name_get = h._session_name_get
        _sessions_rows = h._sessions_rows
        _sessions_search = h._sessions_search
        _share_list = h._share_list
        _share_lookup = h._share_lookup
        _share_view_css = h._share_view_css
        _share_view_html = h._share_view_html
        _share_view_js = h._share_view_js
        _sid_ok = h._sid_ok
        _sid_worktree_get = h._sid_worktree_get
        _slash_list_commands = h._slash_list_commands
        _sse_ring_add = h._sse_ring_add
        _sse_ring_since = h._sse_ring_since
        _static_asset_path = h._static_asset_path
        _steer_items = h._steer_items
        _stop_age = h._stop_age
        _stop_file = h._stop_file
        _stop_flag_set = h._stop_flag_set
        _stop_ttl = h._stop_ttl
        _stream_event = h._stream_event
        _stream_register = h._stream_register
        _stream_ticket_consume = h._stream_ticket_consume
        _stream_unregister = h._stream_unregister
        _subagent_hist_list = h._subagent_hist_list
        _subagent_spend_snapshot = h._subagent_spend_snapshot
        _term_authorized = h._term_authorized
        _term_read = h._term_read
        _todo_read = h._todo_read
        _token_admin_ok = h._token_admin_ok
        _token_ledger_stats = h._token_ledger_stats
        _token_scope_ok = h._token_scope_ok
        _tool_canon = h._tool_canon
        _tool_mode_admin = h._tool_mode_admin
        _tool_mode_catalog = h._tool_mode_catalog
        _tool_mode_default = h._tool_mode_default
        _tool_mode_resolve = h._tool_mode_resolve
        _toolset_allowed = h._toolset_allowed
        _trace_html = h._trace_html
        _ui_gzip = h._ui_gzip
        _ui_rev = h._ui_rev
        _ui_static = h._ui_static
        _ui_tabs_get = h._ui_tabs_get
        _update_check = h._update_check
        _update_job_get = h._update_job_get
        _usage_file_agg = h._usage_file_agg
        _voice_lat_summary = h._voice_lat_summary
        agents_status = h.agents_status
        agents_view = h.agents_view
        agents_wait = h.agents_wait
        all_tools = h.all_tools
        brain_map = h.brain_map
        checkpoint_list = h.checkpoint_list
        eyes_ticket_make = h.eyes_ticket_make
        eyes_ticket_ok = h.eyes_ticket_ok
        fleet_all = h.fleet_all
        fleet_hc = h.fleet_hc
        hashlib = h.hashlib
        hc = h.hc
        job_get = h.job_get
        job_list = h.job_list
        json = h.json
        list_models = h.list_models
        log = h.log
        node_caps_static = h.node_caps_static
        os = h.os
        repomap = h.repomap
        requests = h.requests
        stop_apply = h.stop_apply
        stop_requested = h.stop_requested
        time = h.time
        tool_research = h.tool_research
        tool_subagent_cancel = h.tool_subagent_cancel
        tool_subagent_status = h.tool_subagent_status
        urllib = h.urllib
        web_fetch = h.web_fetch
        web_search = h.web_search
        __file__ = h.__file__
        path = self.path.split("?", 1)[0]
        if _external_profile() and (
                path in ("/status", "/introspect", "/memory", "/resources", "/shot", "/hcflow",
                         "/perception", "/research", "/oc_sessions", "/oc_session", "/brain",
                         "/nodes", "/ruke", "/cvorovi", "/mcp/stats", "/providers", "/pool",
                         "/join", "/grant", "/trace", "/fastpaths", "/hooks", "/rules",
                         "/gtl/stats", "/gtl/receipt", "/gtl/pubkey", "/sister", "/orchestrate",
                         "/fanout", "/invite", "/review", "/plugins", "/tts", "/stt",
                         "/admin/panel", "/admin/system", "/metrics", "/traces", "/dash",
                         "/engines", "/catalog", "/route", "/ui/dash.html", "/ui/dash.js",
                         "/ui/min.html", "/ui/min.js")
                or path.startswith(("/eyes", "/fleet/", "/cluster_api", "/metrics/", "/admin/", "/gtl/"))):
            return _http_json(self, 404, {"ok": False, "err": "not available in this build"})
        if path in ("/cluster_api", "/cluster_api/"):  # cluster_api_LINK_V1 (2026-10-31)
            self.send_response(302)
            self.send_header("Location", "https://your-host.example.com:8797/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        # UI_STATIC_V1 (2026-11-10): our web UI (ui/index.html + app.js + style.css), public as /ui
        if path == "/ui/rev":  # UI_REV_V1
            return _http_json(self, 200, {"ok": True, "rev": _ui_rev()}, headers={"Cache-Control": "no-store"})
        if path in ("/ui", "/ui/"):
            _ui = _ui_static("index.html")
            if _ui is None:
                return _http_json(self, 404, {"ok": False, "err": "ui/index.html not found"})
            _ct, _ub = _ui
            _gz_ok = False
            try:
                if "gzip" in str(self.headers.get("Accept-Encoding") or "").lower() and len(_ub) > 1024:
                    _zb = _ui_gzip("index.html", _ub)
                    if _zb:
                        _ub = _zb
                        _gz_ok = True
            except Exception:
                pass
            self.send_response(200)
            self.send_header("Content-Type", _ct)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Vary", "Accept-Encoding")
            if _gz_ok:
                self.send_header("Content-Encoding", "gzip")
            for _hk, _hv in _security_headers().items():
                self.send_header(_hk, _hv)
            self.send_header("Content-Length", str(len(_ub)))
            self.end_headers()
            self.wfile.write(_ub)
            return
        if path == "/push/vapid":  # WEBPUSH_VAPID_V1
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _vk = _push_vapid_keys()
            if not _vk:
                return _http_json(self, 501, {"ok": False, "err": "cryptography unavailable for VAPID"})
            return _http_json(self, 200, {"ok": True, "key": _vk.get("pub"), "sub": _vk.get("sub")})
        if path == "/ui/tabs":  # UI_TABS_SYNC_V1
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _tr = _ui_tabs_get(self._client_token())
            _tv = [x for x in _tr["tabs"] if _sess_can_access(x, self._client_token(), self._is_loopback_client())]
            _av = _tr["active"] if _tr["active"] in _tv else (_tv[-1] if _tv else "")
            return _http_json(self, 200, {"ok": True, "tabs": _tv, "active": _av})
        if path.startswith("/ui/"):
            _uname = path[len("/ui/"):]
            _ui = _ui_static(_uname)
            if _ui is None:
                return _http_json(self, 404, {"ok": False, "err": "not found", "path": path[:120]})
            _ct, _ub = _ui
            _gz_ok = False
            try:
                if "gzip" in str(self.headers.get("Accept-Encoding") or "").lower() and len(_ub) > 1024:
                    _zb = _ui_gzip(_uname, _ub)
                    if _zb:
                        _ub = _zb
                        _gz_ok = True
            except Exception:
                pass
            self.send_response(200)
            self.send_header("Content-Type", _ct)
            self.send_header("Cache-Control", "no-store" if _uname.endswith((".html", ".js", ".css")) else "public, max-age=3600")
            self.send_header("Vary", "Accept-Encoding")
            if _gz_ok:
                self.send_header("Content-Encoding", "gzip")
            for _hk, _hv in _security_headers().items():
                self.send_header(_hk, _hv)
            self.send_header("Content-Length", str(len(_ub)))
            self.end_headers()
            self.wfile.write(_ub)
            return
        # DASH_V1 (2026-11-11): mobile dashboard, public page as /ui (requests the token itself)
        if path in ("/dash", "/dash.js", "/dash.css", "/min"):
            _dname = "dash.html" if path == "/dash" else ("min.html" if path == "/min" else path.lstrip("/"))
            _ui = _ui_static(_dname)
            if _ui is None:
                return _http_json(self, 404, {"ok": False, "err": "%s not found" % _dname})
            _ct, _ub = _ui
            self.send_response(200)
            self.send_header("Content-Type", _ct)
            self.send_header("Cache-Control", "no-store")
            for _hk, _hv in _security_headers().items():
                self.send_header(_hk, _hv)
            self.send_header("Content-Length", str(len(_ub)))
            self.end_headers()
            self.wfile.write(_ub)
            return
        if path == "/job" or path.startswith("/job/"):
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            _jgtok = self._client_token()
            def _jmine(_s):
                try:
                    if not str(_s or "").strip():
                        return bool(self._is_loopback_client() or _token_admin_ok(_jgtok))
                    return _sess_can_access(str(_s or ""), _jgtok, self._is_loopback_client())
                except Exception:
                    return False
            if path == "/job":
                _jl = job_list()
                _jobs2 = [x for x in (_jl.get("jobs") or []) if _jmine(x.get("sid"))]
                return _http_json(self, 200, dict(_jl, jobs=_jobs2, count=len(_jobs2)))
            _jparts = [p for p in path.split("/") if p]
            if len(_jparts) == 2:
                _jo = job_get(_jparts[1])
                if not _jo:
                    return _http_json(self, 404, {"ok": False, "err": "no job", "id": _jparts[1][:32]})
                if not _jmine(_jo.get("sid")):
                    return _http_json(self, 403, {"ok": False, "err": "job belongs to another session"})
                return _http_json(self, 200, _jo)
            return _http_json(self, 404, {"ok": False, "err": "not found", "path": path[:120]})
        if path.startswith("/share/"):
            # SHARE_VIEW_V1: /share/<tok> = JSON, /share/<tok>/view = HTML stranica,
            from urllib.parse import urlparse as _suv, parse_qs as _sqv
            _srest = path[len("/share/"):].strip("/")
            _sq2 = _sqv(_suv(self.path).query or "")
            _since2 = (_sq2.get("since") or [None])[0]
            _html2 = False
            _js2 = False
            _css2 = False
            _ev2 = False
            if _srest.endswith("/view"):
                _srest = _srest[:-5].strip("/")
                _html2 = True
            elif _srest.endswith("/view.js"):
                _srest = _srest[:-8].strip("/")
                _js2 = True
            elif _srest.endswith("/view.css"):
                _srest = _srest[:-9].strip("/")
                _css2 = True
            elif _srest.endswith("/events"):
                _srest = _srest[:-7].strip("/")
                _ev2 = True
            if _srest.endswith("/json"):
                _srest = _srest[:-5].strip("/")
            elif _srest.endswith(".json"):
                _srest = _srest[:-5].strip("/")
            _sr = _share_lookup(_srest, since=_since2)
            if not _sr:
                if _html2:
                    _hb = ("<!doctype html><meta charset=utf-8><title>GAMA share</title>"
                           "<body style='font:14px system-ui;padding:40px;background:#0e1116;color:#e6edf3'>"
                           "<h2>Link ne postoji ili je istekao</h2><p>Zatraži novi share link.</p>").encode()
                    self.send_response(404)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(_hb)))
                    self.end_headers()
                    try:
                        self.wfile.write(_hb)
                    except Exception:
                        pass
                    return
                return _http_json(self, 404, {"ok": False, "err": "share does not exist or has expired"})
            if _html2:
                _hb = _share_view_html(_srest).encode("utf-8")
                _ct = "text/html; charset=utf-8"
            elif _js2:
                _hb = _share_view_js(_srest).encode("utf-8")
                _ct = "application/javascript; charset=utf-8"
            elif _css2:
                _hb = _share_view_css().encode("utf-8")
                _ct = "text/css; charset=utf-8"
            elif not _ev2:
                return _http_json(self, 200, _sr)
            if _ev2:
                _sv2 = 0
                try:
                    _sv2 = int((_sq2.get("since") or ["0"])[0] or 0)
                except Exception:
                    _sv2 = 0
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Accel-Buffering", "no")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                _hb2 = time.time()
                _end2 = time.time() + min(180.0, float(os.environ.get("GAMA_SHARE_SSE_MAX", "1800")))  # SHARE_SSE_CAP_V1
                try:
                    while time.time() < _end2:
                        _jj2 = _share_lookup(_srest, since=_sv2)
                        if not _jj2:
                            self.wfile.write(b"event: end\ndata: {\"err\":\"expired\"}\n\n")
                            try:
                                self.wfile.flush()
                            except Exception:
                                pass
                            break
                        _msgs2 = _jj2.get("messages") or []
                        if _msgs2:
                            _sv2 = int(_jj2.get("total") or _sv2)
                            _pl2 = json.dumps({"ok": True, "messages": _msgs2, "total": _sv2, "sid": _jj2.get("sid")})
                            self.wfile.write(("data: " + _pl2 + "\n\n").encode("utf-8"))
                            self.wfile.flush()
                            _hb2 = time.time()
                        elif (time.time() - _hb2) > 12:
                            self.wfile.write(b": hb\n\n")
                            self.wfile.flush()
                            _hb2 = time.time()
                        time.sleep(0.4)
                except (BrokenPipeError, ConnectionResetError):
                    pass
                except Exception:
                    pass
                return
            if _html2 or _js2 or _css2:
                self.send_response(200)
                self.send_header("Content-Type", _ct)
                self.send_header("Cache-Control", "no-store")
                try:
                    for _hk, _hv in _security_headers().items():
                        self.send_header(_hk, _hv)
                except Exception:
                    pass
                self.send_header("Content-Length", str(len(_hb)))
                self.end_headers()
                try:
                    self.wfile.write(_hb)
                except Exception:
                    pass
                return
            return _http_json(self, 200, _sr)
        # FLEET_GRID_V1 (2026-11-11): admin grid + thumb servis
        if path == "/fleet/grid" or path.startswith("/fleet/thumb/"):
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            if path == "/fleet/grid":
                return _http_json(self, 200, _fleet_grid_data())
            _fnode = path[len("/fleet/thumb/"):].strip("/")
            _ffile = _fleet_thumb_path(_fnode)
            if not _ffile:
                return _http_json(self, 404, {"ok": False, "err": "thumb not found", "node": _fnode[:40]})
            try:
                with open(_ffile, "rb") as _ffh:
                    _fdata = _ffh.read()
            except OSError as _ffe:
                return _http_json(self, 500, {"ok": False, "err": "read: %s" % str(_ffe)[:120]})
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg" if _ffile.lower().endswith(".jpg") else "image/png")
            self.send_header("Cache-Control", "no-store")
            try:
                for _hk, _hv in _security_headers().items():
                    self.send_header(_hk, _hv)
            except Exception:
                pass
            self.send_header("Content-Length", str(len(_fdata)))
            self.end_headers()
            try:
                self.wfile.write(_fdata)
            except Exception:
                pass
            return
        if path not in self.GET_KNOWN and not path.startswith("/plan/") and not path.startswith("/change/"):
            try:
                if path in self.POST_KNOWN:
                    return _http_json(self, 405, {"ok": False, "err": "method not allowed", "allow": "POST"},
                                      headers={"Allow": "POST"})
            except Exception:
                pass
            return _http_json(self, 404, {"ok": False, "err": "not found", "path": path[:120]})
        if path == "/device/auth":
            try:
                # DEVICE_AUTH_HOST_V1 + DEVICE_AUTH_LOOPBACK_V1: reject DNS-rebinding/public Host;
                # auto-mint only for real loopback (or explicit owner private-network opt-in).
                _px_d = any(self.headers.get(x) for x in (
                    "X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP",
                    "True-Client-IP", "X-Forwarded-Host"))
                _dallowed, _dreason = _device_auth_allowed(
                    self.client_address[0], bool(self._loopback_host_ok()),
                    proxied=_px_d, external=_external_profile())
                if not _dallowed:
                    return _http_json(self, 403, {"ok": False, "err": _dreason})
                from urllib.parse import parse_qs as _dq, urlparse as _du
                _dqq = _dq(_du(self.path).query or "")
                _did = "".join(ch for ch in str((_dqq.get("did") or [""])[0]) if ch.isalnum() or ch in "-_")[:48] or "local"
                _dsid = "local-user" if _external_profile() else "nodeb-superadmin"
                try:
                    _dttl = max(300.0, min(86400.0, float(os.environ.get("GAMA_DEVICE_TOKEN_TTL_S", "43200") or 43200)))
                except Exception:
                    _dttl = 43200.0
                _dt = _eph_issue(_dsid, scopes=["read", "chat", "write", "admin", "approvals"], ttl=_dttl)
                if not _dt:
                    return _http_json(self, 500, {"ok": False, "err": "device token mint failed"})
                log("DEVICE_AUTO_AUTH_V1: did=%s sid=%s ttl=%ds (token NIJE ispisan)" % (_did[:16], _dsid, int(_dttl)))
                return _http_json(self, 200, {"ok": True, "token": str(_dt), "sid": _dsid,
                                              "ttl_s": int(_dttl), "full": (not _external_profile()), "superadmin": (not _external_profile())})
            except Exception as _de:
                return _http_json(self, 500, {"ok": False, "err": str(_de)[:140]})
        if path == "/join":  # INVITE_LINK_V1: kod -> prijava (localStorage) -> /ui
            try:
                from urllib.parse import parse_qs as _jQ, urlparse as _jU
                _jq = _jQ(_jU(self.path).query or "")
                _jc = str((_jq.get("code") or [""])[0])
                if not _join_rate_ok(str(self.client_address[0])):
                    return _http_json(self, 429, {"ok": False, "err": "too many attempts, wait a minute"})
                _jr = _invite_take(_jc)
                if not _jr:
                    log("INVITE_TAKE_V1: bad/expired kod sa %s" % str(self.client_address[0])[:32], "warn")
                    return _http_json(self, 403, {"ok": False, "err": "invalid code (one-time, 15 min)"})
                # JOIN_SCOPED_TOKEN_V1: nikad master/owner token u invite linku; kratkotrajni scoped token
                # JOIN_SUPERADMIN_SCOPES_V1: superadmin invite must have admin+approvals scope
                # (otherwise TOOL_SCOPE_GUARD_V1 blocks shell/fs_write and /grant, even though the sid has a grant).
                _jsa = bool(_jr.get("sa"))
                _jscopes = (["read", "chat", "write", "admin", "approvals"] if _jsa
                            else ["read", "chat", "write"])
                _jt = _eph_issue(str(_jr.get("sid") or ""), scopes=_jscopes,
                                 ttl=(3600.0 if _jsa else 43200.0))
                if not _jt:
                    return _http_json(self, 500, {"ok": False, "err": "join token mint failed"})
                _jsn = json.dumps(str(_jt or ""))
                _jsid = json.dumps(str(_jr.get("sid") or ""))
                _jhtml = ("<!doctype html><html><head><meta charset='utf-8'>"
                          "<meta name='referrer' content='no-referrer'><title>GAMACODE</title></head><body>"
                          "<p>Prijavljujem...</p><script>"
                          "try{localStorage.setItem('gama_token'," + _jsn + ");"
                          "localStorage.setItem('gama_sid'," + _jsid + ");"
                          "localStorage.removeItem('gama_log');}catch(e){}"
                          "location.replace('/ui');</script></body></html>")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store, max-age=0")
                self.send_header("X-Content-Type-Options", "nosniff")
                # logs the login (I did not even try the browser, curl does not see it). This ONE-LINE
                self.send_header("Content-Security-Policy",
                                 "default-src 'none'; script-src 'unsafe-inline'; "
                                 "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
                self.send_header("Referrer-Policy", "no-referrer")
                # JOIN_LEN_V1: without Content-Length the connection stays open -> curl 8s, browser timeout
                _jbytes = _jhtml.encode("utf-8")
                self.send_header("Content-Length", str(len(_jbytes)))
                self.send_header("Connection", "close")
                self.close_connection = True
                self.end_headers()
                try:
                    self.wfile.write(_jbytes)
                except Exception:
                    pass
                log("INVITE_OK_V1: prijava sid=%s sa=%s" % (str(_jr.get("sid"))[:24], bool(_jr.get("sa"))))
                return
            except Exception as _je:
                return _http_json(self, 500, {"ok": False, "err": str(_je)[:140]})
        if path not in ("/", "/health", "/ui", "/ui/rev", "/app", "/favicon.ico", "/icon-192.png", "/icon-512.png", "/icon-maskable-512.png", "/apple-touch-icon.png", "/manifest.json", "/manifest.webmanifest", "/sw.js") \
                and path not in ("/download", "/dl", "/shot", "/eyes.mjpg", "/eyes/grid", "/eyes/ticket", "/stream", "/sse", "/join", "/trace", "/term/stream") and not self._auth_ok():
            return _http_json(self, 401, {"ok": False, "err": "bad token"})
        if path == "/feedback/summary":  # FEEDBACK_API_V1 (2026-11-13)
            from urllib.parse import parse_qs as _fq, urlparse as _fu
            _fd = (_fq(_fu(self.path).query).get("days") or ["7"])[0]
            return _http_json(self, 200, _feedback_summary(_fd))
        if path == "/admin/panel":  # ADMIN_PANEL_V1 (2026-11-11): admin scope
            try:
                return _http_json(self, 200, _admin_panel_data())
            except Exception as _ae:
                return _http_json(self, 500, {"ok": False, "err": "admin panel: %s" % str(_ae)[:160]})
        if path == "/admin/system":  # ADMIN_SYSTEM_V1: verzija/git/provajderi za UI Sistem panel
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            return _http_json(self, 200, _admin_system_data())
        if path == "/metrics":
            _pb = _prometheus_text().encode("utf-8")
            self.send_response(200)
            try:
                for _hk, _hv in _security_headers().items():
                    self.send_header(_hk, _hv)
            except Exception:
                pass
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(_pb)))
            self.end_headers()
            try:
                self.wfile.write(_pb)
            except Exception:
                pass
            return
        if path == "/stats":
            if _external_profile():
                _b0 = vars(harness).get("_BOOT_TS")
                return _http_json(self, 200, {"ok": True, "service": "gama-harness", **_health_ident(),
                    "model": CONFIG.get("model"), "profile": _profile(), "tools": len(all_tools()),
                    "uptime_s": (int(time.time() - _b0) if _b0 else None), "ts": int(time.time())})
            try:
                import gama_engines as _GE
                _en = len(getattr(_GE, "E", {}) or {})
            except Exception:
                _en = 0
            try:
                _cur=_MCPM[0]
                if _mcp_is_mgr(_cur):
                    _sp2=_cur._servers() if hasattr(_cur,"_servers") else None
                    _ms=len(_sp2) if _sp2 is not None else len(getattr(_cur,"servers",{}) or {})
                else:
                    _ms=_mcp_cfg_count()
            except Exception:
                _ms = 0
            _b0 = vars(harness).get("_BOOT_TS")
            return _http_json(self, 200, {"ok": True, "service": "gama-harness", **_health_ident(),
                "model": CONFIG.get("model"),
                "profile": _profile(), "rootless": (os.geteuid() != 0), "tools": len(TOOLS), "engines": _en, "mcp_servers": _ms,
                "uptime_s": (int(time.time() - _b0) if _b0 else None), "ts": int(time.time())})
        if path == "/v1/models":
            _ids = []
            if not _external_profile():
                try:
                    import gama_engines as _GE
                    _ids = [("s-" + str(k)) for k in (getattr(_GE, "E", {}) or {}).keys()]
                except Exception:
                    pass
            _all = [CONFIG.get("model") or "deepseek-flash"] + _ids
            if _external_profile():
                try:
                    for _p in (PROVIDERS or []):
                        _pm = str((_p or {}).get("model") or "").strip()
                        if _pm:
                            _all.append(_pm)
                except Exception:
                    pass
            _seen, _data = set(), []
            for _i in _all:
                if _i in _seen:
                    continue
                _seen.add(_i)
                _data.append({"id": _i, "object": "model", "owned_by": ("provider" if _external_profile() else "gama")})
            return _http_json(self, 200, {"object": "list", "data": _data})
        if path == "/route":
            from urllib.parse import urlparse as _rup, parse_qs as _rpq
            _rt = (_rpq(_rup(self.path).query).get("text") or [""])[0].strip()
            try:
                import gama_engines as _GE
                if _rt:
                    _c, _cands = _GE.route_smart(_rt)
                    return _http_json(self, 200, {"ok": True, "class": _c,
                        "engines": [e for e in (_cands or []) if e in _GE.E]})
                return _http_json(self, 200, {"ok": True, "class": "",
                    "engines": sorted((getattr(_GE, "E", {}) or {}).keys())})
            except Exception as _e3:
                return _http_json(self, 200, {"ok": False, "err": "route: %s" % str(_e3)[:200]})
        if path == "/changes" or path.startswith("/change/"):  # CHANGES_V1 (2026-10-21)
            if path == "/changes":
                from urllib.parse import urlparse as _ucs, parse_qs as _pcs
                _qc = _pcs(_ucs(self.path).query)
                try:
                    _lim = int((_qc.get("limit") or ["20"])[0])
                except Exception:
                    _lim = 20
                return _http_json(self, 200, _ct_list(_lim, self._client_token()))
            _cid = path[len("/change/"):].strip("/")
            return _http_json(self, 200, _ct_get(_cid, token=self._client_token()))
        if path == "/gtl/pubkey":
            try:
                from gama_dsc.tool_receipt import LEDGER as _GL
                return _http_json(self, 200, {"ok": True, "key_id": _GL.key_id,
                                              "pem": _GL.public_pem()})
            except Exception as _ge:
                return _http_json(self, 500, {"ok": False, "err": str(_ge)[:160]})
        if path == "/gtl/stats":
            try:
                from gama_dsc.tool_receipt import LEDGER as _GL
                return _http_json(self, 200, _GL.stats())
            except Exception as _ge:
                return _http_json(self, 500, {"ok": False, "err": str(_ge)[:160]})
        if path == "/gtl/receipt":
            try:
                from gama_dsc.tool_receipt import LEDGER as _GL
                from urllib.parse import parse_qs as _pq, urlparse as _up
                _q = _pq(_up(self.path).query or "")
                _rid = (_q.get("id") or [""])[0].strip()
                _rec = _GL.get(_rid) if _rid else None
                return _http_json(self, 200 if _rec else 404, {"ok": bool(_rec), "receipt": _rec})
            except Exception as _ge:
                return _http_json(self, 500, {"ok": False, "err": str(_ge)[:160]})
        if path == "/grant":  # SUPERADMIN_V1: session grant state (no secrets)
            try:
                from urllib.parse import parse_qs as _gq, urlparse as _gup
                _g = _gq(_gup(self.path).query or "")
                _gsid = ((_g.get("sid") or [""])[0] or "").strip()
                _act, _lvl, _rem = _grant_info(_gsid or None)
                return _http_json(self, 200, {"ok": True, "active": bool(_act), "level": _lvl or "",
                                              "expires_in_s": int(_rem) if _act else 0,
                                              "levels": ["none", "full", "superadmin"]})
            except Exception as _ge0:
                return _http_json(self, 500, {"ok": False, "err": str(_ge0)[:160]})
        if path == "/trace":  # TRACE_PAGE_V1
            try:
                from urllib.parse import parse_qs as _tq, urlparse as _tup
                _q = _tq(_tup(self.path).query or "")
                _sid = ((_q.get("sid") or [""])[0] or "").strip()
                _qtok = str((_q.get("token") or [""])[0] or "")
            except Exception:
                _sid, _qtok = "", ""
            _tok_h = self._client_token()
            if _qtok and not _query_token_allowed(self._is_loopback_client(), _qtok):
                _qtok = ""
                if not _tok_h:
                    return _http_json(self, 401, {"ok": False, "err": "query token not allowed; use X-Token/Authorization header"})
            _tok_use = _tok_h or _qtok
            _tok_ok = self._auth_ok() or _token_scope_ok(_qtok, "read")
            if not _tok_ok:
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            if _sid and not _sess_can_access(_sid, _tok_use, self._is_loopback_client()):
                return _http_json(self, 403, {"ok": False, "err": "sid pripada drugom vlasniku", "sid": _sid})
            if not _sid and not (_token_admin_ok(_tok_use) or self._is_loopback_client()):
                return _http_json(self, 403, {"ok": False, "err": "trace without sid is admin-only"})
            _tb = _trace_html(_sid).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(_tb)))
            self.end_headers()
            self.wfile.write(_tb)
            return
        if path == "/health":
            from urllib.parse import parse_qs as _hpq, urlparse as _hup
            _hq = _hpq(_hup(self.path).query or "")
            _hfull = str((_hq.get("full") or ["0"])[0]).strip().lower() in ("1", "true", "yes", "on")
            if _hfull and not (bool(self._client_token()) and self._auth_ok()):
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            _hp = _health_payload(auth_ok=self._auth_ok(), full=_hfull)
            if _external_profile() and isinstance(_hp, dict):
                _hk = ("ok", "service", "ver", "build", "stale", "file_ver", "file_build", "changed",
                       "version", "profile", "rootless", "model", "model_actual", "model_alias",
                       "model_calls", "tools", "mcp_servers", "mcp_alive", "budget", "busy",
                       "degraded", "uptime_s", "ts", "sandbox")
                _hp = {k: _hp.get(k) for k in _hk if k in _hp}
            return _http_json(self, 200, _hp)
        if path == "/metrics/voice":  # VOICE_LATENCY_V1 (GET)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            return _http_json(self, 200, {"ok": True, "tts": _voice_lat_summary("tts"),
                                          "stt": _voice_lat_summary("stt")})
        if path == "/metrics/summary":  # T1-METRICS (2026-10-21): per-request telemetrija (JSON)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            from urllib.parse import urlparse as _ums, parse_qs as _pms
            _qm = _pms(_ums(self.path).query)
            try:
                _hrs = float((_qm.get("hours") or ["24"])[0])
            except Exception:
                _hrs = 24.0
            _hrs = max(0.1, min(24 * 30, _hrs))
            if _TELE is None:
                return _http_json(self, 200, {"ok": True, "count": 0, "p50": None, "p95": None,
                                              "fallback_rate": 0.0, "since_hours": _hrs,
                                              "error": "gama_telemetry nije ucitan"})
            try:
                _sm = _TELE.summary(since_hours=_hrs)
            except Exception as _me:
                _sm = {"count": 0, "p50": None, "p95": None, "fallback_rate": 0.0,
                       "error": str(_me)[:200]}
            if not isinstance(_sm, dict):
                _sm = {"count": 0}
            try:  # OPENCODE_TELEMETRY_V1: live cache-hit rate + subagent spend parity
                _tls = _token_ledger_stats()
                _pt = int(_tls.get("prompt_tokens") or 0)
                _cht = int(_tls.get("cache_hit_tokens") or 0)
                _tmm = {}
                try:
                    _tmf = getattr(h, "_token_metrics_values", None)
                    if callable(_tmf):
                        _tmm = _tmf() or {}
                except Exception:
                    _tmm = {}
                _cr_t = int(_tmm.get("gama_cache_read_tokens_total") or 0)
                _cc_t = int(_tmm.get("gama_cache_creation_tokens_total") or 0)
                _pct_t = float(_tmm.get("gama_prompt_cache_hit_pct") or 0.0)
                if not _pct_t and _pt > 0 and _cht > 0:
                    _pct_t = round(100.0 * float(_cht) / float(_pt), 2)
                _sm["cache"] = {"prompt_tokens": _pt, "cache_hit_tokens": _cht,
                                "hit_rate": round(_cht / float(_pt), 4) if _pt > 0 else 0.0,
                                "cache_hits": int(_tls.get("cache_hits") or 0),
                                "cache_read_tokens": _cr_t,
                                "cache_creation_tokens": _cc_t,
                                "cache_hit_pct": _pct_t}
                _sm["subagent_spend"] = _subagent_spend_snapshot()
            except Exception:
                pass
            try:  # ROUTE_TRACE_V1: additive last provider routing trace (no secrets)
                _rts = None
                _rtsf = getattr(h, "route_trace_snapshot", None)
                if callable(_rtsf):
                    _rts = _rtsf()
                else:
                    from gama_core.llm import route_trace as _rt_mod
                    _rts = _rt_mod.last_summary()
                if _rts is not None:
                    _sm["route_trace"] = _rts
            except Exception:
                pass
            return _http_json(self, 200, dict({"ok": True}, **_sm))
        if path == "/introspect":  # GAMA_INTROSPECT_V1
            if _GI is None:
                return _http_json(self, 200, {"ok": False, "err": "introspect module not loaded"})
            try:
                return _http_json(self, 200, {"ok": True, "about": _GI.about(), "summary": _GI.summary(profile=("general" if _profile() == "general" else ""))})
            except Exception as _ie:
                return _http_json(self, 200, {"ok": False, "err": str(_ie)[:200]})
        if path == "/hooks":
            _hj = _hooks_admin("list")
            return _http_json(self, 200, dict({"ok": bool(_hj.get("ok", True))}, **_hj))
        if path == "/rules":
            _rl = _rules_load()
            return _http_json(self, 200, {"ok": True, "items": _rl.get("items") or [],
                                          "chars": len(_rl.get("text") or ""),
                                          "max_chars": RULES_MAX_CHARS,
                                          "precedence": ["user", "project", "team"],
                                          "text": _rl.get("text") or ""})
        if path == "/hcflow":  # GAMA_HCFLOW_V1: open/click with verification
            from urllib.parse import urlparse as _u3, parse_qs as _p3
            _q3 = _p3(_u3(self.path).query)
            _n3 = (_q3.get("node") or ["localnode"])[0]
            _op = (_q3.get("op") or ["open"])[0]
            _arg = (_q3.get("arg") or [""])[0]
            if not _toolset_allowed("hc"):  # TOOLSET_HCFLOW_V1 (2026-11-06): mutira remote -> allowlist gate
                return _http_json(self, 403, {"ok": False, "denied": "toolset",
                    "err": "TOOLSET_V1: hc/hcflow not allowed for this request"})
            if _GHCF is None:
                return _http_json(self, 200, {"ok": False, "err": "hcflow module not loaded"})
            try:
                if _op == "open":
                    _r3 = _GHCF.open_and_wait(_n3, _arg or "notepad")
                elif _op == "click":
                    _r3 = _GHCF.click_text(_n3, _arg)
                else:
                    _r3 = {"ok": False, "err": "op must be open|click"}
                return _http_json(self, 200, _r3 if isinstance(_r3, dict) else {"ok": True, "r": _r3})
            except Exception as _e3:
                return _http_json(self, 200, {"ok": False, "err": str(_e3)[:200]})
        if path == "/perception":  # GAMA_PERCEPTION_V1: fuzija UIA+OCR+SoM za cvor
            from urllib.parse import urlparse as _up2, parse_qs as _pq2
            _q2 = _pq2(_up2(self.path).query)
            _n2 = (_q2.get("node") or ["localnode"])[0]
            if _GPERC is None:
                return _http_json(self, 200, {"ok": False, "err": "perception module not loaded"})
            try:
                _o2 = _GPERC.observe(_n2)
                _o2.pop("shot_b64", None)
                return _http_json(self, 200, _o2)
            except Exception as _e2:
                return _http_json(self, 200, {"ok": False, "err": str(_e2)[:200]})
        if path == "/capability":
            from urllib.parse import urlparse as _up, parse_qs as _pq
            _q = _pq(_up(self.path).query)
            _s = (_q.get("q") or [""])[0]
            try:
                _k = int((_q.get("k") or ["10"])[0])
            except Exception:
                _k = 10
            if _REGISTRY is None or not _REGISTRY.get().ready:
                return _http_json(self, 200, {"ok": False, "err": "registry not ready"})
            return _http_json(self, 200, {"ok": True, "q": _s, "vec": _REGISTRY.get().vready, "results": _REGISTRY.get().search(_s, _k)})
        if path == "/crystallize":  # SKILL_CRYSTALLIZE_V1 (auth)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            try:
                import subprocess as _sp
                _o = _sp.run(["python3", "workspace/gama_skill_crystallize.py"], capture_output=True, text=True, timeout=60)
                return _http_json(self, 200, {"ok": True, "out": (_o.stdout or _o.stderr or "")[-2000:]})
            except Exception as _e:
                return _http_json(self, 200, {"ok": False, "err": str(_e)})
        if path == "/usage":  # COST_TRACK_V1 + USAGE_BREAKDOWN_V1 (2026-10-22)
            _qsid = ""
            try:  # SESSION_BUDGET_V1: /usage?sid=X -> session_cost_usd + limit
                from urllib.parse import urlparse as _upU, parse_qs as _pqU
                _qsid = ((_pqU(_upU(self.path).query).get("sid") or [""])[0]) or ""
            except Exception:
                _qsid = ""
            with _USAGE_LOCK:
                _u = dict(_USAGE)
            _ua = _usage_file_agg()  # out/usage.jsonl (request_id/model/sid/cost po pozivu)
            _u["cost_usd"] = round(float(_ua.get("cost_usd") or 0.0), 6)
            # USAGE_FILE_TOKENS_V1: tokens from file (survives restart; same source as cost)
            _u["prompt_tokens"] = int(_ua.get("prompt_tokens") or 0)
            _u["completion_tokens"] = int(_ua.get("completion_tokens") or 0)
            _u["cache_hit_tokens"] = int(_ua.get("cache_hit_tokens") or 0)
            # CACHE_TELEMETRY_V1: provider prompt-cache token accounting (additive fields)
            _u["cache_read_tokens"] = int(_ua.get("cache_read_tokens") or 0)
            _u["cache_creation_tokens"] = int(_ua.get("cache_creation_tokens") or 0)
            _u["cache_hit_pct"] = float(_ua.get("cache_hit_pct") or 0.0)
            _u["total_tokens"] = _u["prompt_tokens"] + _u["completion_tokens"]
            _u["cost_usd_est"] = _u["cost_usd"]  # legacy ime, sada iz prices.json po pozivu
            _tot = (_u.get("cache_hit", 0) + _u.get("cache_miss", 0)) or 1
            _u["cache_hit_rate"] = round(_u.get("cache_hit", 0) / _tot, 4)
            _u["calls"] = int(_ua.get("lines") or _u.get("calls") or 0)
            _pt_tot = int(_u.get("prompt_tokens") or 0)
            _ht_tot = int(_u.get("cache_hit_tokens") or 0)
            _u["cache_hit_rate"] = round(_ht_tot / _pt_tot, 4) if _pt_tot > 0 else 0.0
            _bd_full = _ua.get("by_day") or {}
            _today_k = time.strftime("%Y-%m-%d")
            _tstat = _bd_full.get(_today_k) or {}
            _u["today_cost_usd"] = round(float(_tstat.get("cost_usd") or 0.0), 6)
            _u["today_calls"] = int(_tstat.get("llm_calls") or 0)
            _u["today_tokens"] = int(_tstat.get("prompt_tokens") or 0) + int(_tstat.get("completion_tokens") or 0)
            _u["today_date"] = _today_k
            try:  # USAGE_PAYLOAD_CAP_V1: bound response size (top cost models/sids, last 90 days)
                _u["by_model"] = dict(sorted((_ua.get("by_model") or {}).items(),
                                             key=lambda kv: -float((kv[1] or {}).get("cost_usd") or 0))[:50])
                _u["by_sid"] = dict(sorted((_ua.get("by_sid") or {}).items(),
                                           key=lambda kv: -float((kv[1] or {}).get("cost_usd") or 0))[:50])
                _u["by_day"] = dict(sorted(_bd_full.items(), key=lambda kv: str(kv[0]), reverse=True)[:90])
            except Exception:
                _u["by_model"] = _ua.get("by_model") or {}
                _u["by_sid"] = _ua.get("by_sid") or {}
                _u["by_day"] = _bd_full
            _mh = _model_health()  # MODEL_ID_CONSISTENCY_V1
            _u["model"] = _mh.get("model")
            _u["model_actual"] = _mh.get("model_actual")
            _u["model_alias"] = _mh.get("model_alias")
            _u["model_alias_map"] = _mh.get("model_alias_map")
            _u["usage_rows"] = int(_ua.get("lines") or 0)
            _u["usage_source"] = "out/usage.jsonl"
            _u["cost_price_source"] = "prices.json"
            _u["session_sid"] = _qsid  # SESSION_BUDGET_V1
            _u["session_window_h"] = 24
            _u["session_limit_usd"] = _session_limit_usd()
            _u["limit"] = _u["session_limit_usd"]
            try:
                _u["session_cost_usd"] = (round(_session_cost_24h(_qsid), 6) if _qsid else 0.0)
            except Exception:
                _u["session_cost_usd"] = 0.0
            return _http_json(self, 200, {"ok": True, "usage": _u})
        if path == "/stop_status":  # STOP_STATUS_V1: age_s + expires_in_s (TTL)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            try:
                from urllib.parse import urlparse as _up6, parse_qs as _pq6
                _qs6 = _pq6(_up6(self.path).query)
                _sid6 = (_qs6.get("sid") or [""])[0]
                _ttl6 = _stop_ttl()
                _out6 = {"ok": True, "ttl_s": _ttl6, "sid": _sid6}
                _targets = [("global", STOP_PATH)]
                if _sid6:
                    _targets.append(("sid", _stop_file(_sid6)))
                for _k6, _p6 in _targets:
                    _e6 = os.path.exists(_p6)
                    _a6 = _stop_age(_p6) if _e6 else None
                    _x6 = (max(0.0, _ttl6 - _a6) if (_e6 and _a6 is not None and _ttl6 > 0) else None)
                    _out6[_k6] = {"exists": _e6,
                                  "age_s": (round(_a6, 1) if _a6 is not None else None),
                                  "expires_in_s": (round(_x6, 1) if _x6 is not None else None)}
                _out6["stop"] = stop_requested(_sid6 or None, self._client_token())
                return _http_json(self, 200, _out6)
            except Exception as _se6:
                return _http_json(self, 500, {"ok": False, "err": str(_se6)})
        if path == "/stop":  # STOP_PER_SID_V2
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            from urllib.parse import urlparse as _up4, parse_qs as _pq4
            _qs4 = _pq4(_up4(self.path).query)
            _sid4 = ((_qs4.get("sid") or [""])[0]
                     or (self.headers.get("X-Gama-Sid") or "")
                     or (self.headers.get("X-Gama-Session") or "")).strip()
            _sc4 = (_qs4.get("scope") or [""])[0]
            if not _sid4:  # STOP_REQUIRE_SID_V1 (2026-11-22): shared token ne smije gasiti tudju sesiju
                return _http_json(self, 400, {"ok": False, "err": "no sid"})
            try:  # STOP_OWNER_V1 (2026-11-06): GET /stop isto postuje vlasnistvo
                if _sid4 and not _sess_can_access(_sid4, self._client_token(), self._is_loopback_client()):
                    return _http_json(self, 403, {"ok": False, "denied": "owner",
                        "err": "STOP_V1: sid pripada drugoj sesiji"})
                if str(_sc4).lower() == "global" and not self._is_loopback_client():
                    return _http_json(self, 403, {"ok": False, "denied": "owner",
                        "err": "STOP_V1: scope=global is local admin only"})
            except Exception:
                pass
            if str(_sc4).lower() != "global" and not _running_has(_sid4):
                return _http_json(self, 200, {"ok": True, "sid": _sid4, "stopped": False,
                                              "running": False, "scope": "sid",
                                              "say": "No active turn for that sid"})
            _r4 = stop_apply(_sid4, _sc4, self._client_token())
            try:
                _kpg4 = _kill_active_pgids(str(_sid4 or ""))
                if _kpg4:
                    log("STOP_PROC_GROUP_KILL_V1: sid=%s pgids=%d" % (str(_sid4)[:30], _kpg4), "warn")
            except Exception:
                pass
            try:  # STOP_CASCADE_V1: stop children/subagents of the stopped session too
                _kids4 = []
                with _ACTIVE_SUBS_LOCK:
                    _kids4 += [dict(v) for v in _ACTIVE_SUBS.values()
                               if v.get("status") == "running" and str(v.get("parent_sid") or "") == _sid4]
                with _BG_SUBS_LOCK:
                    _kids4 += [dict(v, bg_id=k) for k, v in _BG_SUBS.items()
                               if v.get("status") == "running" and str(v.get("parent_sid") or "") == _sid4]
                for _k4 in _kids4:
                    _cs4 = str(_k4.get("sub_sid") or "")
                    if _cs4:
                        try:
                            stop_apply(sid=_cs4)
                        except Exception:
                            pass
                        try:
                            _stop_flag_set(_cs4)
                        except Exception:
                            pass
                    try:
                        tool_subagent_cancel({"id": _k4.get("bg_id") or _k4.get("sub_sid") or ""})
                    except Exception:
                        pass
            except Exception:
                pass
            _code4 = 200 if _r4.get("ok") else 400
            return _http_json(self, _code4, dict(_r4, stop=bool(_r4.get("stopped")),
                                                 oc_abort=bool(_r4.get("aborted"))))
        if path == "/routing":  # ORCHESTRATE_ROUTE_V1 (javno)
            from urllib.parse import urlparse, parse_qs
            _q = parse_qs(urlparse(self.path).query)
            _t = (_q.get("text") or [""])[0] or "otvori notepad na nodebu"
            try:
                import gama_router2 as _R2
                _rt = _R2.classify(_t)
            except Exception as _e:
                return _http_json(self, 200, {"ok": False, "err": "router2: %s" % _e, "text": _t})
            return _http_json(self, 200, {"ok": True, "text": _t, "routing": _rt})
        if path == "/intent":  # INTENT_DET_V1 (F3): deterministicki intent + confidence
            from urllib.parse import urlparse, parse_qs
            _q = parse_qs(urlparse(self.path).query)
            _t = (_q.get("text") or [""])[0]
            try:
                import gama_intent as _GINT
                _it = _GINT.classify(_t)
            except Exception as _e:
                return _http_json(self, 200, {"ok": False, "err": "gama_intent: %s" % _e, "text": _t})
            _cat = False
            if (_q.get("catalog") or [""])[0] in ("1", "true", "yes"):
                try:
                    return _http_json(self, 200, {"ok": True, "catalog": _GINT.catalog()})
                except Exception:
                    pass
            return _http_json(self, 200, {"ok": True, "text": _t, "intent": _it})
        if path == "/web":
            from urllib.parse import urlparse, parse_qs
            import re as _re
            _q = parse_qs(urlparse(self.path).query)
            _qstr = (_q.get("q") or [""])[0].strip()
            _url = (_q.get("url") or [""])[0].strip()
            try:
                if not _url and _qstr and (_re.match(r"^https?://", _qstr) or _re.match(r"^[\w.-]+\.[a-z]{2,}(/|$)", _qstr, _re.I)):
                    _url = _qstr if _qstr.startswith("http") else "https://" + _qstr
                if _url:
                    _r = web_fetch(_url, 20000)
                    return _http_json(self, 200, {"ok": bool(_r.get("ok")), "url": _url, "text": _r.get("text") or "", "via": "fetch"})
                if _qstr:
                    _sr = web_search(_qstr, 8)
                    _links = (_sr.get("results") or []) if isinstance(_sr, dict) else []
                    _txt = ""
                    try:
                        if _links:
                            _r2 = web_fetch(_links[0].get("url"), 12000)
                            _txt = _r2.get("text") or ""
                    except Exception:
                        pass
                    return _http_json(self, 200, {"ok": True, "q": _qstr, "links": _links, "text": _txt, "via": "search"})
            except Exception as _e:
                return _http_json(self, 200, {"ok": False, "err": str(_e)[:160]})
            return _http_json(self, 200, {"ok": False, "err": "no q"})
        if path == "/cluster_api" or path.startswith("/cluster_api/"):  # cluster_api_PROXY_V1
            try:
                import urllib.request as _ur
                _sub = path[len("/cluster_api"):] or "/"
                _qs = ("?" + self.path.split("?", 1)[1]) if "?" in self.path else ""
                _url = "http://127.0.0.1:8797" + _sub + _qs
                _body = None
                _cl = int(self.headers.get("Content-Length") or 0)
                if _cl > 8 * 1024 * 1024:  # cluster_api_BODY_CAP_V1: sprijeci neograniceno citanje tijela
                    return _http_json(self, 413, {"ok": False, "err": "body prevelik"})
                if _cl:
                    _body = self.rfile.read(_cl)
                _req = _ur.Request(_url, data=_body, method=self.command)
                for _h in ("Content-Type", "Accept", "Authorization"):
                    _v = self.headers.get(_h)
                    if _v:
                        _req.add_header(_h, _v)
                with _ur.urlopen(_req, timeout=120) as _r:
                    _data = _r.read()
                    _ct = _r.headers.get("Content-Type") or "text/html; charset=utf-8"
                self.send_response(200)
                self.send_header("Content-Type", _ct)
                self.send_header("Content-Length", str(len(_data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(_data)
                return
            except Exception as _e:
                _msg = ("cluster_api proxy greska: " + str(_e)[:200]).encode()
                self.send_response(502)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(_msg)))
                self.end_headers()
                self.wfile.write(_msg)
                return
        if path == "/term/stream":  # TERM_STREAM_V1 (2026-12-02): SSE push of output (no polling)
            from urllib.parse import urlparse as _upv3, parse_qs as _pqv3
            _qv3 = _pqv3(_upv3(self.path).query)
            _tq3 = str((_qv3.get("tid") or [""])[0])
            _qtk3 = str((_qv3.get("ticket") or [""])[0])
            # (POST /term/ticket with X-Token) instead of a token in the URL.
            _ticket3_ok = False
            if _qtk3:
                _ts3 = _stream_ticket_consume(_qtk3, sid="", token="")
                _ticket3_ok = bool(_ts3 and _ts3 == ("term:" + _tq3))
            _auth3 = bool(_ticket3_ok or self._auth_ok())
            if not _auth3:
                return _http_json(self, 401, {"ok": False, "err": "bad terminal ticket (POST /term/ticket)"})
            if not _tq3 or _tq3 not in _TERMS:
                return _http_json(self, 404, {"ok": False, "err": "unknown terminal"})
            if not _ticket3_ok and not _term_authorized(_tq3, self._client_token()):
                return _http_json(self, 403, {"ok": False, "err": "terminal pripada drugoj sesiji"})
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            _since3 = 0
            _last_hb = time.time()
            _ends = time.time() + float(os.environ.get("GAMA_TERM_STREAM_MAX", "1800"))
            try:
                while time.time() < _ends:
                    _o3 = _term_read(_tq3, _since3)
                    if not _o3.get("ok"):
                        try:
                            self.wfile.write(b"event: end\ndata: {\"err\":\"closed\"}\n\n")
                        except Exception:
                            pass
                        break
                    _since3 = _o3.get("next") or _since3
                    _d3 = _o3.get("data") or ""
                    if _d3:
                        _pl3 = json.dumps({"d": _d3, "next": _since3, "alive": bool(_o3.get("alive"))})
                        self.wfile.write(("data: " + _pl3 + "\n\n").encode("utf-8"))
                        self.wfile.flush()
                        _last_hb = time.time()
                    elif (time.time() - _last_hb) > 12:
                        self.wfile.write(b": hb\n\n")
                        self.wfile.flush()
                        _last_hb = time.time()
                    if not _o3.get("alive"):
                        self.wfile.write(b"event: end\ndata: {\"alive\":false}\n\n")
                        try:
                            self.wfile.flush()
                        except Exception:
                            pass
                        break
                    time.sleep(0.12)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:
                pass
            return
        if path == "/term/output":  # TERMINAL_PTY_V1: polling PTY session output
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            from urllib.parse import urlparse as _upv2, parse_qs as _pqv2
            _qv2 = _pqv2(_upv2(self.path).query)
            _tq = str((_qv2.get("tid") or [""])[0])
            if not _term_authorized(_tq, self._client_token()):
                return _http_json(self, 403, {"ok": False, "err": "terminal pripada drugoj sesiji"})
            try:
                _sq = int((_qv2.get("since") or ["0"])[0] or 0)
            except Exception:
                _sq = 0
            return _http_json(self, 200, _term_read(_tq, _sq))
        if path == "/file/view":  # FILE_VIEW_V1 (2026-12-01): in-app reader for the UI (same guards as fs_read)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            from urllib.parse import urlparse as _upv, parse_qs as _pqv
            _qv = _pqv(_upv(self.path).query)
            _fpv = str((_qv.get("path") or _qv.get("file") or [""])[0]).strip()
            try:
                _mxv = int((_qv.get("max") or ["400000"])[0])
            except Exception:
                _mxv = 400000
            _mxv = max(1000, min(_mxv, 1000000))
            if not _fpv:
                return _http_json(self, 400, {"ok": False, "err": "path is required"})
            _rpv = os.path.realpath(_fpv)
            if _fs_deny_name(_rpv) or (not _fs_ok(_rpv)):
                return _http_json(self, 403, {"ok": False, "err": "path not allowed"})
            try:  # UPLOAD_VIEW_SCOPE_V1
                _upv_root = os.path.realpath(os.path.join(DATA_DIR, "uploads"))
                if _rpv.startswith(_upv_root + os.sep) and not _token_admin_ok(self._client_token()):
                    _urelv = os.path.relpath(_rpv, _upv_root).split(os.sep)[0]
                    if not _sess_can_access(_urelv, self._client_token(), self._is_loopback_client()):
                        return _http_json(self, 403, {"ok": False, "err": "upload belongs to another session"})
            except Exception:
                pass
            if not os.path.isfile(_rpv):
                return _http_json(self, 404, {"ok": False, "err": "file does not exist"})
            try:
                _szv = os.path.getsize(_rpv)
                with open(_rpv, "rb") as _fv:
                    _dtv = _fv.read(_mxv)
            except Exception as _fve:
                return _http_json(self, 500, {"ok": False, "err": str(_fve)[:160]})
            if b"\x00" in _dtv[:4096]:
                return _http_json(self, 415, {"ok": False, "err": "binary file"})
            _trv = _szv > _mxv
            if _trv:
                try:
                    _txtv = _dtv.decode("utf-8")
                except UnicodeDecodeError as _ude:
                    _txtv = _dtv[:max(0, _ude.start)].decode("utf-8", "replace")
            else:
                _txtv = _dtv.decode("utf-8", "replace")
            _shav = hashlib.sha256(_dtv).hexdigest()
            return _http_json(self, 200, {"ok": True, "path": _rpv, "text": _txtv,
                                          "bytes": _szv, "truncated": bool(_trv),
                                          "sha256": _shav, "sha256_partial": bool(_trv),
                                          "lines": _txtv.count("\n") + 1},
                              raw=True)
        if path in ("/download", "/dl"):  # FILE_DOWNLOAD_V1
            from urllib.parse import urlparse, parse_qs
            import mimetypes
            _q = parse_qs(urlparse(self.path).query)
            _tok = str(CONFIG.get("token") or "")
            _qtok = (_q.get("token") or _q.get("t") or [""])[0]
            try:
                _qtok_ok = bool(_tok) and _hmac_eq(_qtok, _tok)
            except Exception:
                _qtok_ok = False
            if _qtok_ok and not _query_token_allowed(self._is_loopback_client(), _qtok):  # QUERY_TOKEN_LOOPBACK_V1
                _qtok_ok = False
            if not (self._auth_ok() or _qtok_ok):
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            _fpath = ((_q.get("path") or _q.get("file") or [""])[0]).strip()
            try:  # DOWNLOAD_SESSION_SCOPE_V1: uploads/<sid> only readable by that sid's owner
                _up_root = os.path.realpath(os.path.join(DATA_DIR, "uploads"))
                _cand = os.path.realpath(_fpath)
                if _cand.startswith(_up_root + os.sep) and not _token_admin_ok(self._client_token()):
                    _rel = os.path.relpath(_cand, _up_root).split(os.sep)[0]
                    if not _sess_can_access(_rel, self._client_token(), self._is_loopback_client()):
                        return _http_json(self, 403, {"ok": False, "err": "upload belongs to another session"})
            except Exception:
                pass
            try:
                _rp = os.path.realpath(_fpath)
            except Exception:
                _rp = ""
            # DL_DIRS_ONLY_V1 (2026-10-21): NEVER the whole WORKDIR (source, sessions, cache, trace).
            _allow = [os.path.realpath(d) for d in ("/tmp", "/tmp/out", _GAMA_OUT_DIR,
                                                    os.path.expanduser("~/gama_docs"), "workspace/out",
                                                    os.path.join(DATA_DIR, "uploads"), "/tmp",
                                                    "/tmp/gama_media_out")]  # SHOTS_ALLOW_V1 + UPLOADS_ALLOW_V1 + MEDIA_ALLOW_V1
            _DL_BAD_EXT = (".py", ".pyc", ".db", ".sqlite", ".jsonl", ".log", ".env", ".pem", ".key",
                           ".xhtml", ".xht", ".mht", ".mhtml", ".svgz")
            try:  # STT_TMP_NO_DOWNLOAD_V1
                if os.path.basename(os.path.realpath(_rp)).startswith("gama_stt_"):
                    return _http_json(self, 403, {"ok": False, "err": "temporary STT file not downloadable"})
            except Exception:
                pass
            try:  # DL_TMP_ADMIN_ONLY_V1: top-level /tmp files readable only by admin/owner tokens
                _tmp_real = os.path.realpath("/tmp")
                _spec_dirs = [os.path.realpath(d) for d in ("/tmp/out", _GAMA_OUT_DIR, "/tmp/gama_media_out",
                                                             os.path.join(DATA_DIR, "uploads"),
                                                             os.path.expanduser("~/gama_docs"), "workspace/out")]
                if _rp.startswith(_tmp_real + os.sep) and not any(_rp == a or _rp.startswith(a + os.sep) for a in _spec_dirs):
                    if not (_token_admin_ok(self._client_token()) or self._is_loopback_client()):
                        return _http_json(self, 403, {"ok": False, "err": "temp file requires admin token"})
            except Exception:
                pass
            _bn = os.path.basename(_rp).lower()
            if (not _rp or not any(_rp == a or _rp.startswith(a + os.sep) for a in _allow)
                    or _bn.startswith(".")
                    or _bn.endswith(_DL_BAD_EXT)
                    or _bn in ("harness.json", "providers.json", ".env", ".gama_bus.env",
                               ".gamacode_keys.env", ".gama-harness.env")):
                return _http_json(self, 403, {"ok": False, "err": "path not allowed"})
            if not os.path.exists(_rp) or os.path.isdir(_rp):
                return _http_json(self, 404, {"ok": False, "err": "file does not exist", "path": _fpath})
            try:
                with open(_rp, "rb") as _ff:
                    _fdata = _ff.read()
                _mime = mimetypes.guess_type(_rp)[0] or "application/octet-stream"
                _fname = os.path.basename(_rp).replace('"', "").replace("\\", "")
                _att = os.path.splitext(_fname)[1].lower() in (".html", ".htm", ".svg", ".xml", ".js", ".mjs")
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream" if _att else _mime)
                self.send_header("Content-Disposition", ('attachment' if _att else 'inline') + '; filename="%s"' % _fname)
                self.send_header("X-Content-Type-Options", "nosniff")
                _acao = _cors_allow_origin(self.headers.get("Origin"), (self.headers.get("X-Forwarded-Host") or self.headers.get("Host")))  # CORS_SAFE_V1
                if _acao:
                    self.send_header("Access-Control-Allow-Origin", _acao)
                    self.send_header("Vary", "Origin")
                self.send_header("Content-Length", str(len(_fdata)))
                self.end_headers()
                self.wfile.write(_fdata)
                return
            except Exception as _fe:
                return _http_json(self, 500, {"ok": False, "err": "download error: %s" % _fe})
        if path == "/shot":  # SHOT_ROUTE_V1
            import base64 as _b64
            from urllib.parse import urlparse, parse_qs
            _q = parse_qs(urlparse(self.path).query)
            _tok = str(CONFIG.get("token") or "")
            _qtok = ""
            if not (self._auth_ok() or (bool(_tok) and _hmac_eq(_qtok, _tok))):
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            _host = ((_q.get("host") or ["localnode"])[0] or "localnode").strip()
            try:
                if _is_local_target(_host):
                    _res = hc("screenshot_b64", timeout=60)
                else:
                    _res = fleet_hc(_host, "screenshot_b64", timeout=120)
            except Exception as _e:
                return _http_json(self, 500, {"ok": False, "err": "hc error: %s" % _e, "host": _host})
            _b = _extract_b64(_res)
            if not _b and isinstance(_res, dict):
                _b = _extract_b64(_res.get("out"))
            if not _b:
                return _http_json(self, 500, {"ok": False, "err": "no snapshot", "host": _host, "hc": _res})
            try:
                _png = _b64.b64decode(_b)
            except Exception as _e:
                return _http_json(self, 500, {"ok": False, "err": "b64 error: %s" % _e})
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(_png)))
            self.end_headers()
            self.wfile.write(_png)
            return
        if path == "/eyes/status":  # EYES_STATUS_V1 (F2)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            now = time.time()
            with EYES_LOCK:
                st = {n: {"age": round(now - float(v.get("ts") or 0), 2), "w": v.get("w"), "h": v.get("h"),
                          "bytes": v.get("bytes"), "src": v.get("src"),
                          "stale": (now - float(v.get("ts") or 0)) > EYES_TTL}
                      for n, v in EYES_LATEST.items()}
            return _http_json(self, 200, {"ok": True, "count": len(st), "ttl": EYES_TTL, "eyes": st})
        if path == "/eyes/grid":  # EYES_GRID_V1 (I6): one page with all eyes (MJPEG grid)
            if not self._auth_ok():
                _qtok = ""
                try:
                    _ug = urllib.parse.urlparse(self.path)
                    _qtok = (urllib.parse.parse_qs(_ug.query).get("token") or [""])[0]
                except Exception:
                    _qtok = ""
                _mtok = str(CONFIG.get("token") or "")
                # QUERY_TOKEN_LOOPBACK_V1: non-loopback must use a header (token in URL leaks into logs)
                if _qtok and not _query_token_allowed(self._is_loopback_client(), _qtok):
                    return _http_json(self, 401, {"ok": False, "err": "query token not allowed; use X-Token/Authorization header"})
                if not (_qtok and _mtok and _hmac_eq(_qtok, _mtok)):
                    return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _g = ("<!doctype html><html lang=bs><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                  "<title>GAMA Oči</title><style>body{background:#0d1117;color:#c9d1d9;font-family:system-ui,sans-serif;margin:0}"
                  "#bar{padding:8px 12px;background:#161b22;border-bottom:1px solid #30363d;position:sticky;top:0;z-index:2}"
                  ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:8px;padding:8px}"
                  ".cell{background:#161b22;border:1px solid #30363d;border-radius:8px;overflow:hidden}"
                  ".cell h3{margin:0;padding:6px 8px;font-size:13px;background:#21262d}"
                  ".cell img{width:100%;display:block;min-height:120px;background:#000}"
                  "input{width:340px;background:#0d1117;color:#c9d1d9;border:1px solid #30363d;border-radius:6px;padding:5px}"
                  "</style></head><body><div id=bar>Token: <input id=tok placeholder='X-Token (master)'> <b id=n></b> "
                  "<a href='/' style='color:#58a6ff;margin-left:12px'>UI</a></div><div class=grid id=g></div><script>"
                  "let T=new URLSearchParams(location.search).get('token')||localStorage.getItem('gama_grid_tok')||'';"
                  "if(location.search.indexOf('token=')>=0){try{history.replaceState(null,'',location.pathname);}catch(e){}}"
                  "async function tk(k){try{let r=await (await fetch('/eyes/ticket?node='+encodeURIComponent(k)+'&ttl=600',{headers:{'X-Token':T}})).json();return r.ticket||'';}catch(e){return '';}}"
                  "let inp=document.getElementById('tok');inp.value=T;"
                  "inp.oninput=function(){T=this.value.trim();localStorage.setItem('gama_grid_tok',T);render();};"
                  "async function st(){try{return await (await fetch('/eyes/status',{headers:{'X-Token':T}})).json();}catch(e){return{};}}"
                  "async function render(){let s=await st();let e=s.eyes||{};let g=document.getElementById('g');g.innerHTML='';"
                  "document.getElementById('n').textContent='('+Object.keys(e).length+' očiju, ttl '+s.ttl+'s)';"
                  "for(const k of Object.keys(e)){let c=document.createElement('div');c.className='cell';"
                  "let h=document.createElement('h3');h.textContent=k+' '+((e[k]||{}).src||'');c.appendChild(h);"
                  "let im=new Image();im.src='/eyes.mjpg?node='+encodeURIComponent(k)+'&fps=4&w=960&q=60&t='+encodeURIComponent(await tk(k));"
                  "c.appendChild(im);g.appendChild(c);}}"
                  "render();setInterval(render,15000);</script></body></html>")
            _gb = _g.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(_gb)))
            self.end_headers()
            self.wfile.write(_gb)
            return
        if path == "/eyes/ticket":  # EYES_TICKET_V1
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            try:
                from urllib.parse import urlparse as _up, parse_qs as _pq
                _tq = _pq(_up(self.path).query)
                _tn = ((_tq.get("node") or ["localnode"])[0] or "localnode").strip().lower()
                _ttl = int((_tq.get("ttl") or ["600"])[0] or 600)
                return _http_json(self, 200, {"ok": True, "node": _tn, "ticket": eyes_ticket_make(_tn, _ttl),
                                              "expires_in": _ttl})
            except Exception as _te:
                return _http_json(self, 400, {"ok": False, "err": str(_te)[:120]})
        if path == "/eyes.mjpg":
            import base64 as _b64
            from urllib.parse import urlparse, parse_qs
            _q = parse_qs(urlparse(self.path).query)
            _node = ((_q.get("node") or ["localnode"])[0] or "localnode").strip().lower()
            _tkt = (_q.get("t") or _q.get("ticket") or [""])[0]
            if not (self._auth_ok() or eyes_ticket_ok(_node, _tkt)):
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            _fps = max(1, min(30, int((_q.get("fps") or ["8"])[0] or 8)))
            _w = max(240, min(1920, int((_q.get("w") or ["960"])[0] or 960)))
            _ql = max(20, min(90, int((_q.get("q") or ["60"])[0] or 60)))
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=eyeframe")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            _deadline = time.time() + float(os.environ.get("GAMA_EYES_STREAM_SECS", "120"))
            _interval = 1.0 / _fps
            while time.time() < _deadline:
                _t0 = time.time()
                _jpg = None
                _e = _eyes_bytes(_node)
                if _e:
                    _jpg = _e
                if not _jpg:
                    for _cc in ("shot_scaled %d %d" % (_w, _ql), "shot_fast", "shot_stream %d %d" % (_w, _ql)):
                        try:
                            if _is_local_target(_node):
                                _r = hc(_cc, timeout=20)
                            else:
                                _r = fleet_hc(_node, _cc, timeout=20)
                            _b = _extract_b64(_r)
                            if not _b and isinstance(_r, dict):
                                _b = _extract_b64(_r.get("out"))
                            if _b:
                                _jpg = _b64.b64decode(_b)
                                _jpg = _eyes_shrink(_jpg, _w, _ql)
                                break
                        except Exception:
                            pass
                if not _jpg:
                    time.sleep(_interval)
                    continue
                try:
                    self.wfile.write(b"--eyeframe\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                     + str(len(_jpg)).encode() + b"\r\n\r\n" + _jpg + b"\r\n")
                    self.wfile.flush()
                except Exception:
                    return
                _sp = _interval - (time.time() - _t0)
                if _sp > 0:
                    time.sleep(_sp)
            return
        if path in ("/eyes", "/oko"):
            if not self._auth_ok():  # SENSITIVE_GET_AUTH_V1
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            etxt = ""
            try:
                if os.path.exists(EYES_CTX):
                    etxt = open(EYES_CTX, encoding="utf-8", errors="replace").read().strip()
            except Exception:
                pass
            b64 = ""
            try:
                b64 = _extract_b64(hc("shot_fast", timeout=40))
                if not b64:
                    b64 = _extract_b64(hc("screenshot_b64", timeout=40))
            except Exception:
                b64 = ""
            return _http_json(self, 200, {"ok": True, "eyes": etxt, "png_b64": b64,
                                          "ts": int(time.time())})
        if path in ("/skills/list", "/skills/get"):  # SKILLS_ADMIN_HTTP_V1: list/read skills from managed roots
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _skgtok = self._client_token()
            if not (_token_admin_ok(_skgtok) or _is_owner_token(_skgtok)
                    or self._is_loopback_client() or (_product_desktop() and _token_scope_ok(_skgtok, "write"))):
                return _http_json(self, 403, {"ok": False, "err": "skills read is only for admin/owner token"})
            try:
                import gama_skills_admin as _SA2
                _qs = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                _scwd = ((_qs.get("cwd") or [""])[0] or "").strip()
                if _scwd and not (_token_admin_ok(self._client_token()) or self._is_loopback_client()):
                    _wr = os.path.realpath(WORKDIR or os.getcwd())
                    _cr = os.path.realpath(_scwd)
                    if not (_cr == _wr or _cr.startswith(_wr.rstrip("/") + "/")):
                        return _http_json(self, 403, {"ok": False, "err": "cwd outside workspace"})
                if not _scwd:
                    _scwd = WORKDIR or os.getcwd()
                if path == "/skills/list":
                    _slist = _SA2.list_skills(cwd=_scwd)
                    _sdirs = [{"source": src, "path": p} for src, p in _SA2.skill_dirs(cwd=_scwd)]
                    return _http_json(self, 200, {"ok": True, "skills": _slist, "count": len(_slist),
                                                  "dirs": _sdirs})
                _sname = ((_qs.get("name") or [""])[0] or "").strip()
                if not _sname:
                    return _http_json(self, 400, {"ok": False, "err": "name is required"})
                _sres = _SA2.get_skill(_sname, cwd=_scwd)
                return _http_json(self, 200 if _sres.get("ok") else 404, _sres)
            except Exception as _sae:
                return _http_json(self, 500, {"ok": False, "err": "skills: %s" % str(_sae)[:160]})
        if path in ("/memory/list", "/memory/get", "/memory/search"):  # MEMORY_ADMIN_HTTP_V1: manage ~/.agents/memory/gama topics
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _mrtok = self._client_token()
            if not (_token_admin_ok(_mrtok) or _is_owner_token(_mrtok)
                    or self._is_loopback_client() or _product_desktop()):
                return _http_json(self, 403, {"ok": False, "err": "memory read is only for admin/owner token"})
            try:
                import gama_memory_admin as _MA2
                _qm = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                if path == "/memory/list":
                    _mres2 = _MA2.list_topics()
                elif path == "/memory/search":
                    _mq = ((_qm.get("q") or _qm.get("query") or [""])[0] or "").strip()
                    try:
                        _mlim = max(1, min(50, int((_qm.get("limit") or ["20"])[0] or 20)))
                    except Exception:
                        _mlim = 20
                    _mres2 = _MA2.search_topics(_mq, limit=_mlim)
                else:
                    _mtopic = ((_qm.get("topic") or _qm.get("name") or [""])[0] or "").strip()
                    if not _mtopic:
                        return _http_json(self, 400, {"ok": False, "err": "topic is required"})
                    _mres2 = _MA2.get_topic(_mtopic)
                _mst = 200
                if not _mres2.get("ok"):
                    _mst = 404 if (path == "/memory/get" and _mres2.get("err") == "not found") else 400
                return _http_json(self, _mst, _memory_http_sanitize(_mres2, listing=(path == "/memory/list")))
            except Exception as _mae:
                return _http_json(self, 500, {"ok": False, "err": "memory: %s" % str(_mae)[:160]})
        if path == "/slash/list":  # SLASH_LIST_V1: built-in + custom slash commands for UI autocomplete
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                _slc = _slash_list_commands()
                return _http_json(self, 200, {"ok": True, "count": len(_slc), "commands": _slc})
            except Exception as _sle:
                return _http_json(self, 200, {"ok": False, "err": "slash/list: %s" % str(_sle)[:160], "commands": []})
        if path == "/permissions":  # PERMISSIONS_UI_V2: overview for Settings > Permissions
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                _qp = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                _psid = ((_qp.get("sid") or [""])[0] or self.headers.get("X-Gama-Sid") or "").strip()
                if _psid and not _sid_ok(_psid):
                    return _http_json(self, 400, {"ok": False, "err": "invalid sid"})
                if _psid and not _sess_can_access(_psid, self._client_token(), self._is_loopback_client()):
                    return _http_json(self, 403, {"ok": False, "err": "sid pripada drugoj sesiji"})
                import gama_permission_modes as _GPMp
                _plist = _perm_list(_psid)
                _mode_p = _GPMp.current_mode(_psid)
                _rules_p = []
                try:
                    if _token_admin_ok(self._client_token()) or self._is_loopback_client():
                        _rules_p = list(_policy_load().get("rules") or [])
                except Exception:
                    _rules_p = []
                _outp = {"ok": True, "sid": _psid, "mode": _mode_p,
                         "modes": list(_GPMp.MODES), "session": _plist.get("session") or [],
                         "project": _plist.get("project") or {"root": _perm_project(), "patterns": []},
                         "file": _plist.get("file") or _PERM_FILE, "policy_rules": _rules_p,
                         "ttl_s": _plist.get("ttl_s")}
                return _http_json(self, 200, _outp)
            except Exception as _pe_p:
                return _http_json(self, 200, {"ok": False, "err": "permissions: %s" % str(_pe_p)[:160]})
        if path == "/settings/providers":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                return _http_json(self, 200, _provider_settings_state())
            except Exception as _pse:
                return _http_json(self, 200, {"ok": False, "err": "providers: %s" % str(_pse)[:160]})
        if path in ("/providers", "/pool"):
            if not self._auth_ok():  # SENSITIVE_GET_AUTH_V1
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            out = []
            for p in _provider_list("llm"):
                n = str(p.get("name") or p.get("model"))
                out.append({"name": n, "tier": p.get("tier"), "model": p.get("model"),
                            "kind": "remote" if str(p.get("base", "")).startswith("http") else "local",
                            "dead": DEAD_UNTIL.get(n, 0) > time.time()})
            return _http_json(self, 200, {"ok": True, "count": len(out), "providers": out})
        if path == "/resources":  # RESOURCE_ROUTE_V1
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            if RES is None:
                return _http_json(self, 200, {"ok": False, "err": "gama_resources is unavailable"})
            try:
                _res = {"ok": True, "policy": "CONTROL_PLANE_V1",
                        "resources": RES.snapshot(ttl=0),
                        "pick_bulk": RES.pick_bulk(), "pressure": RES.pressure(),
                        "local_capacity": RES.local_capacity()}  # CPU_RAM_ROUTE_V1
                try:  # CONTROL_PLANE_V1: Kontabo/remote1=kontrola, Vast=radnik
                    _res["overloaded"] = RES.overloaded()
                    _res["overloaded_control"] = RES.overloaded(scope="control")
                    _res["overloaded_vast"] = RES.overloaded(scope="vast")
                    _res["thresholds"] = {
                        "localnode": {"pressure": RES.CP_PRESSURE, "ram": RES.CP_RAM_PCT, "cpu": RES.CP_CPU_PCT},
                        "remote1": {"load_frac": RES.remote1_LOAD_FRAC},
                        "vast": {"gpu": RES.WORKER_GPU_PCT, "vram": RES.WORKER_VRAM_PCT, "ram": RES.WORKER_RAM_PCT},
                        "local_max_workers": RES.LOCAL_MAX_WORKERS,
                    }
                except Exception:
                    pass
                try:
                    _res["hotness"] = RES.hotness()
                    _res["local_workers"] = RES.local_workers()
                except Exception:
                    pass
                return _http_json(self, 200, _res)
            except Exception as _rse:
                return _http_json(self, 200, {"ok": False, "err": "resources: %s" % _rse})
        if path == "/memory":  # MEMORY_ROUTE_V1: sta GAMACODE pamti (zajednicka memorija)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            out = {"ok": True, "stats": None, "danas": [], "teme": [], "index": ""}
            try:
                if requests is not None:
                    _st = requests.get("http://127.0.0.1:8065/stats", headers=_brain_hdr(), timeout=6)
                    out["stats"] = _st.json()
            except Exception:
                pass
            _md = os.path.expanduser("~/.agents/memory")
            try:
                _tf = os.path.join(_md, "transakcije", time.strftime("%Y-%m-%d") + ".md")
                if os.path.exists(_tf):
                    with open(_tf, encoding="utf-8", errors="replace") as f:
                        _lines = [x.rstrip() for x in f.readlines() if x.strip()]
                    out["danas"] = _lines[-40:]
            except Exception:
                pass
            try:
                _gd = os.path.join(_md, "gama")
                _files = []
                for _fn in os.listdir(_gd):
                    if _fn.endswith(".md"):
                        _fp = os.path.join(_gd, _fn)
                        _files.append((os.path.getmtime(_fp), _fn))
                _files.sort(reverse=True)
                out["teme"] = [{"ime": _fn[:-3], "ts": int(_ts)} for _ts, _fn in _files[:12]]
            except Exception:
                pass
            try:
                _ix = os.path.join(_md, "INDEX.md")
                if os.path.exists(_ix):
                    with open(_ix, encoding="utf-8", errors="replace") as f:
                        out["index"] = "".join(f.readlines()[-40:])
            except Exception:
                pass
            try:  # _FINAL_SECRET_GUARD_V1 (2026-11-03): posljednja linija odbrane od prompt/key leaka
                if isinstance(out, dict):
                    if out.get("say") is not None:
                        out["say"] = _secret_guard(out.get("say"), text)
                    if out.get("answer") is not None:
                        out["answer"] = _secret_guard(out.get("answer"), text)
            except Exception:
                pass
            return _http_json(self, 200, out)
        if path == "/schedule":  # SCHEDULE_API_V1: list scheduled jobs for UI
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _stok0 = self._client_token()
            if not (_token_admin_ok(_stok0) or _is_owner_token(_stok0)):
                return _http_json(self, 403, {"ok": False, "err": "schedule is only for admin/owner token"})
            try:
                return _http_json(self, 200, _nt3_schedule({"action": "list"}))
            except Exception as _sce:
                return _http_json(self, 400, {"ok": False, "err": "schedule: %s" % str(_sce)[:160]})
        if path == "/mcp":  # mcp_bridge_LITE_V1: jedinstven pregled svih MCP servera
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            if _external_profile():
                return _http_json(self, 200, {"ok": True, "servers": [], "count": 0, "enabled": [], "disabled": []})
            out = {"ok": True, "servers": [], "count": 0}
            try:
                import gama_introspect as _gi2
                m = _gi2._mcp_servers()
                out["servers"] = sorted(m.get("names") or [])
                out["enabled"] = m.get("enabled") or []
                out["disabled"] = m.get("disabled") or []
                out["count"] = m.get("total") or len(out["servers"])
            except Exception as _me:
                out = {"ok": False, "err": "mcp: %s" % str(_me)[:150]}
            try:  # MCP_TOGGLE_STATE_V1: merge persistent disabled list from _mcp_disabled.json
                _pdis = list(_nt4_mcp_disabled() or []) if out.get("ok") else []
                if _pdis:
                    _alld = sorted(set(out.get("disabled") or []) | set(_pdis))
                    out["disabled"] = _alld
                    out["enabled"] = sorted(x for x in (out.get("servers") or []) if x not in _alld)
                    out["persistent_disabled"] = _pdis
            except Exception:
                pass
            return _http_json(self, 200, out)
        if path == "/agents/view":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                from urllib.parse import urlparse as _utp_v, parse_qs as _pqp_v
                _qv = _pqp_v(_utp_v(self.path).query)
                _lv = int((_qv.get("limit") or ["50"])[0])
                _allv = str((_qv.get("all") or ["0"])[0]).strip().lower() in ("1", "true", "yes", "on")
            except Exception:
                _lv, _allv = 50, False
            try:
                return _http_json(self, 200, agents_view(_lv, hide_bench=(not _allv),
                                                        is_loopback=self._is_loopback_client(),
                                                        token=self._client_token()))
            except Exception as _ave:
                return _http_json(self, 200, {"ok": False, "err": "agents/view: %s" % str(_ave)[:160]})
        if path == "/subagents/status":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _st_r = tool_subagent_status({"list": True})
            _st_tok = self._client_token()
            if not _token_admin_ok(_st_tok):
                def _vis_sub(x):
                    if not isinstance(x, dict):
                        return False
                    for _k in ("parent_sid", "sub_sid", "sid"):
                        _v = str(x.get(_k) or "")
                        if _v and _sess_can_access(_v, _st_tok, self._is_loopback_client()):
                            return True
                    return False
                _st_r["active"] = [x for x in (_st_r.get("active") or []) if _vis_sub(x)]
                _st_r["background"] = [x for x in (_st_r.get("background") or []) if _vis_sub(x)]
                _st_r["running"] = sum(1 for x in _st_r["active"] if x.get("status") == "running")
            return _http_json(self, 200, _st_r)
        if path == "/agents/status":  # AGENTS_STATUS_V1 (2026-11-13, herdr-lite)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                _ast = agents_status()
                try:
                    _ast["spend"] = _subagent_spend_snapshot()
                except Exception:
                    pass
                _ast_tok = self._client_token()
                if not (_token_admin_ok(_ast_tok) or self._is_loopback_client()):
                    def _ast_vis(_x):
                        try:
                            if not isinstance(_x, dict):
                                return False
                            for _k in ("parent_sid", "sub_sid", "sid"):
                                _v = str(_x.get(_k) or "")
                                if _v and _sess_can_access(_v, _ast_tok, False):
                                    return True
                            return False
                        except Exception:
                            return False
                    _ast["agents"] = [x for x in (_ast.get("agents") or []) if _ast_vis(x)]
                    _ast["subagents"] = [x for x in (_ast.get("subagents") or []) if _ast_vis(x)]
                    _cnt = {"working": 0, "blocked": 0, "idle": 0}
                    for _x in _ast["agents"]:
                        _cnt[_x.get("state")] = _cnt.get(_x.get("state"), 0) + 1
                    _ast["counts"] = _cnt
                return _http_json(self, 200, _ast)
            except Exception as _ase:
                return _http_json(self, 200, {"ok": False, "err": "agents/status: %s" % str(_ase)[:160]})
        if path == "/agents/wait":  # AGENTS_WAIT_V1 (2026-11-13): cekaj da sid/stanje nastupi
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                from urllib.parse import urlparse as _utp, parse_qs as _pqp
                _qp = _pqp(_utp(self.path).query)
                _wsid = (_qp.get("sid") or [""])[0]
                _wst = (_qp.get("state") or ["blocked"])[0]
                try:
                    _wto = float((_qp.get("timeout") or ["30"])[0])
                except Exception:
                    _wto = 30.0
            except Exception:
                _wsid, _wst, _wto = "", "blocked", 30.0
            try:
                return _http_json(self, 200, agents_wait(_wsid, _wst, _wto))
            except Exception as _awe:
                return _http_json(self, 200, {"ok": False, "err": "agents/wait: %s" % str(_awe)[:160]})
        if path == "/context/archive":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            try:
                _qs = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                _qsid = (_qs.get("sid") or [""])[0]
                _qn = int((_qs.get("n") or ["30"])[0])
            except Exception:
                _qsid, _qn = "", 30
            if not _sid_ok(_qsid):
                return _http_json(self, 400, {"ok": False, "err": "invalid sid"})
            if not _sess_guard(_qsid, self._client_token()):
                return _http_json(self, 403, {"ok": False, "err": "session access denied"})
            _rows = _compact_archive_read(_qsid, _qn)
            return _http_json(self, 200, {"ok": True, "count": len(_rows), "messages": _rows})
        if path == "/metrics/context":  # CTX_METRICS_V1: koliko se konteksta salje po sidu
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            try:
                _qs = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                _qsid = (_qs.get("sid") or [""])[0]
            except Exception:
                _qsid = ""
            if _qsid and not _sid_ok(_qsid):
                return _http_json(self, 400, {"ok": False, "err": "invalid sid"})
            if _qsid and not _sess_guard(_qsid, self._client_token()):
                return _http_json(self, 403, {"ok": False, "err": "session access denied"})
            _row = None
            if _qsid:
                try:  # CTX_METRICS_V1: izracunaj UZIVO (stanje se mijenja svakim turnom)
                    _dq0 = SESSIONS.get(_qsid) or []
                    _full = [x for x in list(_dq0)
                             if isinstance(x, dict) and x.get("role") in ("user", "assistant", "system")]
                    _sent = _hist_for_agent(_qsid, log_it=False)
                    _tf, _ts = _hist_tokens(_full), _hist_tokens(_sent)
                    _row = {"msgs_full": len(_full), "msgs_sent": len(_sent),
                            "tokens_full": _tf, "tokens_sent": _ts,
                            "saved_pct": (round(100.0 * (1 - _ts / _tf), 1) if _tf else 0.0)}
                except Exception:
                    _row = None
                if _row is None:
                    with _CTX_STATS_LOCK:
                        _row = _CTX_STATS.get(_qsid)
            else:
                with _CTX_STATS_LOCK:
                    _row = {"sids": len(_CTX_STATS),
                            "avg_saved_pct": (round(sum(v.get("saved_pct", 0) for v in _CTX_STATS.values())
                                                    / max(1, len(_CTX_STATS)), 1))}
            return _http_json(self, 200, {"ok": True, "sid": _qsid, "context": _row})
        if path == "/checkpoint":  # CHECKPOINT_V1: pregled sacuvanog stanja (za UI/CLI)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            try:
                _qs = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                _qsid = (_qs.get("sid") or [""])[0]
            except Exception:
                _qsid = ""
            if not _sid_ok(_qsid):
                return _http_json(self, 400, {"ok": False, "err": "invalid sid"})
            if not _sess_guard(_qsid, self._client_token()):
                return _http_json(self, 403, {"ok": False, "err": "session access denied"})
            _ckq = _ck_load(_qsid)
            return _http_json(self, 200, {"ok": True, "checkpoint": _ckq})
        if path in ("/jobs", "/bgjobs"):  # BACKGROUND_JOBS_V1 + BGJOBS_ALIAS_V1 (gateway /jobs goes to JOBS service)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            _qj = ""
            try:
                if "?" in self.path:
                    _qj = (urllib.parse.parse_qs(self.path.split("?", 1)[1]).get("id") or [""])[0]
            except Exception:
                _qj = ""
            # JOBS_OWNER_FILTER_V1 (2026-12-01): ne pokazuj tudje jobove/say obicnim tokenima
            def _job_mine(_s):
                try:
                    if not str(_s or "").strip():  # JOB_EMPTY_SID_ADMIN_V1
                        return bool(self._is_loopback_client() or _token_admin_ok(self._client_token()))
                    return _sess_can_access(str(_s or ""), self._client_token(), self._is_loopback_client())
                except Exception:
                    return False
            if not _qj:
                with _BG_LOCK:
                    _lj = [{"job_id": k, "sid": v.get("sid"), "state": v.get("state"), "ts": v.get("ts")}
                           for k, v in _BG_JOBS.items() if _job_mine(v.get("sid"))]
                return _http_json(self, 200, {"ok": True, "jobs": _lj[-50:]})
            _jj = _bg_get(_qj)
            if not _jj:   # JOBS_ONE_REGISTRY_V1 (2026-11-30): /job/<id> i /jobs?id= moraju vidjeti isto
                try:
                    _jj = job_get(_qj)
                except Exception:
                    _jj = None
            if not _jj:
                return _http_json(self, 404, {"ok": False, "err": "no job"})
            if not _job_mine(_jj.get("sid")):
                return _http_json(self, 403, {"ok": False, "denied": "owner",
                                              "err": "JOB: job belongs to another session"})
            _jr = _jj.get("result") or {}
            return _http_json(self, 200, {"ok": True, "job_id": _qj, "state": _jj.get("state"),
                                          "sid": _jj.get("sid"), "err": _jj.get("err"),
                                          "say": str(_jr.get("say") or ""),
                                          "steps": _jr.get("steps"), "engine": _jr.get("engine")})
        if path == "/status":  # STATUS_V1 (2026-10-11): mozgovi (sestre) + kes + gate, jedan pogled
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                _bm = brain_map()
            except Exception:
                _bm = {}
            return _http_json(self, 200, {
                "ok": True, **_health_ident(), "harness": "up",
                "profile": _profile(), "profile_header": str(self.headers.get("X-Gama-Profile") or ""),
                "profile_requested": (_profile_norm(self.headers.get("X-Gama-Profile")) or _profile_norm(self.headers.get("X-Gama-Source")) or _profile_default()),
                "sisters": _bm.get("sisters"), "chat_pool": _bm.get("chat_pool"),
                "cli_agents": (_bm.get("brains") or {}).get("cli_agents"),
                "tool_cache": len(_TOOL_CACHE),
                "gate": "ACTION_GATE_V1 on"})
        if path == "/mcp/tools":  # mcp_bridge_TOOLS_V1: all tools per backend (remote1/stdio/native)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            if _external_profile():
                _nat = sorted({((t.get("function") or {}).get("name") or "") for t in all_tools()} - {""})
                return _http_json(self, 200, {"ok": True, "native": _nat,
                                              "count": len(_nat), "aliases": 0,
                                              "backends": {"native": len(_nat)}})
            if _mcp_bridge is None:
                return _http_json(self, 200, {"ok": False, "err": "gateway unavailable"})
            try:
                _tres = _mcp_bridge.tools()
                try:
                    _alln = set()
                    for _k in ("remote1", "native"):
                        _alln.update(str(x) for x in (_tres.get(_k) or []))
                    for _sv, _lst in (_tres.get("stdio") or {}).items():
                        _alln.update(str(x) for x in (_lst or []))
                    _nat = list(_tres.get("native") or [])
                    _add = 0
                    for _a in _ALIAS_TOOLS.keys():
                        if _a not in _alln:
                            _nat.append(_a); _alln.add(_a); _add += 1
                    if _add:
                        _tres["native"] = _nat
                        _tres["aliases"] = int(_tres.get("aliases") or 0) + _add
                        _bc = dict(_tres.get("backends") or {})
                        _bc["native"] = len(_nat)
                        _tres["backends"] = _bc
                        _tres["count"] = len(_tres.get("remote1") or []) + len(_nat) + sum(len(v) for v in (_tres.get("stdio") or {}).values())
                except Exception as _ae:
                    log("MCP_ALIAS_EXPOSE_V1: %s" % str(_ae)[:120], "error")
            except Exception as _gte:
                return _http_json(self, 200, {"ok": False, "err": "mcp/tools: %s" % str(_gte)[:150]})
            try:
                from urllib.parse import urlparse as _utp, parse_qs as _pqp
                _qp = _pqp(_utp(self.path).query)
                _qprof = _profile_norm((_qp.get("profile") or [""])[0] or self.headers.get("X-Gama-Profile"))
                if _qprof in ("code", "general"):
                    _drop0 = 0
                    def _keep(n, _qp=_qprof):
                        if _qp == "general":
                            return _tool_canon(str(n or "")) not in _GENERAL_BLOCK_TOOLS
                        return not _profile_tool_blocked(n)
                    for _k in ("remote1", "native"):
                        _lst = list(_tres.get(_k) or [])
                        _kl = [n for n in _lst if _keep(n)]
                        _drop0 += len(_lst) - len(_kl)
                        _tres[_k] = _kl
                    _sd = {}
                    for _srv, _lst in (_tres.get("stdio") or {}).items():
                        _kl = [n for n in (_lst or []) if _keep(n)]
                        _drop0 += len(_lst or []) - len(_kl)
                        _sd[_srv] = _kl
                    _tres["stdio"] = _sd
                    _tres["count"] = len(_tres.get("remote1") or []) + len(_tres.get("native") or []) + sum(len(v) for v in _sd.values())
                    _tres["backends"] = {"remote1": len(_tres.get("remote1") or []),
                                         "native": len(_tres.get("native") or []),
                                         "stdio": sum(len(v) for v in _sd.values())}
                    _tres["profile"] = _qprof
                    _tres["profile_filtered"] = _drop0
            except Exception as _pfe:
                log("PROFILE_TOOL_FILTER_V1 greska (mcp/tools): %s" % str(_pfe)[:160], "error")
            return _http_json(self, 200, _tres)
        if path in ("/mcp/resources", "/mcp/resource", "/mcp/prompts", "/mcp/prompt", "/mcp/skills", "/mcp/skill"):  # MCP_RESOURCES_HTTP_V1 + MCP_SKILLS_HTTP_V1
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _mcpbtok = self._client_token()
            if not (_token_admin_ok(_mcpbtok) or _is_owner_token(_mcpbtok)):
                return _http_json(self, 403, {"ok": False, "err": "MCP resources/prompts are admin/owner only"})
            if _external_profile():
                if path == "/mcp/resources":
                    return _http_json(self, 200, {"ok": True, "count": 0, "resources": []})
                if path == "/mcp/prompts":
                    return _http_json(self, 200, {"ok": True, "count": 0, "prompts": []})
                if path == "/mcp/skills":
                    return _http_json(self, 200, {"ok": True, "count": 0, "skills": []})
                return _http_json(self, 200, {"ok": False, "err": "MCP resources/prompts/skills are unavailable in the public external profile"})
            if _mcp_bridge is None:
                return _http_json(self, 200, {"ok": False, "err": "gateway unavailable"})
            try:
                import urllib.parse as _upq
                _qs = _upq.parse_qs(_upq.urlparse(getattr(self, "path", "") or "").query)
                def _q1(k, d=""):
                    v = _qs.get(k) or []
                    return str(v[0]) if v else d
                _to = None
                if _q1("timeout"):
                    try:
                        _to = max(0.1, min(120.0, float(_q1("timeout"))))
                    except Exception:
                        _to = None
                if path == "/mcp/resources":
                    return _http_json(self, 200, _mcp_bridge.resources_list(timeout=_to))
                if path == "/mcp/resource":
                    return _http_json(self, 200, _mcp_bridge.resource_read(_q1("uri"), server=_q1("server"), timeout=_to))
                if path == "/mcp/prompts":
                    return _http_json(self, 200, _mcp_bridge.prompts_list(timeout=_to))
                if path == "/mcp/skills":
                    return _http_json(self, 200, _mcp_bridge.skills_list(timeout=_to))
                _args = {}
                if _q1("args"):
                    try:
                        _args = json.loads(_q1("args"))
                    except Exception:
                        _args = {}
                if path == "/mcp/skill":
                    return _http_json(self, 200, _mcp_bridge.skill_get(_q1("name"), args=_args, timeout=_to))
                return _http_json(self, 200, _mcp_bridge.prompt_get(_q1("name"), args=_args, server=_q1("server"), timeout=_to))
            except Exception as _hre:
                return _http_json(self, 200, {"ok": False, "err": "mcp resources/prompts: %s" % str(_hre)[:150]})
        if path == "/mcp/servers":  # mcp_bridge_SERVERS_V1: status backendova (stdio manager + remote1)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            if _external_profile():
                return _http_json(self, 200, {"ok": True, "backends_total": 0, "disabled": [],
                                              "native": {"tools": len(all_tools())},
                                              "stdio": {"servers": {}, "alive": 0, "count": 0}})
            if _mcp_bridge is None:
                return _http_json(self, 200, {"ok": False, "err": "gateway unavailable"})
            try:
                _svo = _mcp_bridge.servers()
                if isinstance(_svo, dict):  # MCP_TOGGLE_STATE_V1: expose persistent disabled list + per-server flag
                    try:
                        _pdis2 = list(_nt4_mcp_disabled() or [])
                    except Exception:
                        _pdis2 = []
                    _svo["disabled"] = _pdis2
                    _sdv = (_svo.get("stdio") or {}).get("servers")
                    if isinstance(_sdv, dict):
                        for _snv, _svv in _sdv.items():
                            if isinstance(_svv, dict):
                                _svv["disabled"] = (_snv in _pdis2)
                return _http_json(self, 200, _svo)
            except Exception as _gse:
                return _http_json(self, 200, {"ok": False, "err": "mcp/servers: %s" % str(_gse)[:150]})
        if path == "/brain":  # BRAIN_MAP_V1: ujedinjeni mozak — svi mozgovi/sestre/endpointi na jednom mjestu
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                return _http_json(self, 200, brain_map())
            except Exception as _bme:
                return _http_json(self, 200, {"ok": False, "err": "brain: %s" % str(_bme)[:150]})
        if path == "/engines":  # ENGINES_ROUTE_V1: pregled engine sloja (cap+chain) iz gama_engines
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                import gama_engines as _GE
                _src = getattr(_GE, "ENGINES", None) or _GE.E
                _eng = {k: {"cap": v.get("cap"), "chain": v.get("chain")} for k, v in _src.items()}
                return _http_json(self, 200, {"count": len(_eng), "engines": _eng})
            except Exception as _ee:
                return _http_json(self, 200, {"ok": False, "err": "engines: %s" % str(_ee)[:150]})
        if path == "/catalog":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                _cp = os.path.join(WORKDIR, "cli_catalog.json")
                _cat = json.load(open(_cp, encoding="utf-8")) if os.path.exists(_cp) else {}
                try:
                    _cat["mcp_live"] = (sorted((_mcp_mgr().status() or {}).keys()) if _mcp_mgr() else [])
                except Exception:
                    pass
                return _http_json(self, 200, _cat)
            except Exception as _ce:
                return _http_json(self, 200, {"ok": False, "err": "catalog: %s" % str(_ce)[:150]})
        if path == "/mcp/stats":  # mcp_bridge_STATS_V1: kes hit/miss + statistika po backendu/alatu/pozivaocu
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            if _mcp_bridge is None:
                return _http_json(self, 200, {"ok": False, "err": "gateway unavailable"})
            try:
                return _http_json(self, 200, _mcp_bridge.stats())
            except Exception as _gse2:
                return _http_json(self, 200, {"ok": False, "err": "mcp/stats: %s" % str(_gse2)[:150]})
        if path == "/research":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            from urllib.parse import urlparse as _urq, parse_qs as _pqq
            _qq = _pqq(_urq(self.path).query)
            _question = (_qq.get("q") or _qq.get("question") or [""])[0]
            try:
                return _http_json(self, 200, tool_research(_question))
            except Exception as _re_:
                return _http_json(self, 200, {"ok": False, "err": "research: %s" % str(_re_)[:150]})
        if path == "/sessions":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            out = _sessions_rows(self._is_loopback_client(), self._client_token())
            try:
                _qb = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                _show_bench = str((_qb.get("bench") or ["1"])[0]).strip() not in ("0", "false", "no", "off")
                if not _show_bench:
                    out = [x for x in out if not x.get("bench")]
            except Exception:
                pass
            try:  # SESSIONS_LIMIT_V1: postuj ?limit= (default 300, max 1000)
                _qs_l = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                _n_l = int((_qs_l.get("limit") or ["300"])[0])
            except Exception:
                _n_l = 300
            _n_l = max(1, min(1000, _n_l))
            _lim = out[:_n_l]
            return _http_json(self, 200, {"ok": True, "count": len(_lim), "total": len(out), "sessions": _lim})
        if path == "/sessions/search":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _ssq = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            _ssr = _sessions_search((_ssq.get("q") or [""])[0],
                                    self._is_loopback_client(), self._client_token())
            return _http_json(self, 200, _ssr)
        if path == "/files/search":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _fsq = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            _fsres = _files_search((_fsq.get("q") or [""])[0], (_fsq.get("limit") or ["50"])[0])
            return _http_json(self, 200, _fsres)
        if path == "/update/check":  # UPDATE_CHECK_V1: our update manifest (GitHub fallback)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _uq = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            _force = str((_uq.get("force") or ["0"])[0]).strip().lower() in ("1", "true", "yes", "on")
            return _http_json(self, 200, _update_check(force=_force))
        if path == "/update/status":  # UPDATE_APPLY_V1
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            return _http_json(self, 200, _update_job_get())
        if path == "/files/list":  # DESKTOP_FILES_V1: directory browser for the Files panel
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _flq = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            _root = _files_workspace_root()
            _reqp = str((_flq.get("path") or [""])[0]).strip()
            _q = str((_flq.get("q") or [""])[0]).strip().lower()
            try:
                _cur = os.path.realpath(_reqp or _root)
            except Exception:
                _cur = ""
            if (not _cur) or (not os.path.isdir(_cur)) or (not _fs_ok(_cur)):
                return _http_json(self, 403 if _cur and not _fs_ok(_cur) else 404,
                                  {"ok": False, "err": "folder not allowed or does not exist", "path": _reqp})
            _dirs = []; _files = []; _trunc = False
            try:
                _entries = list(os.scandir(_cur))
            except Exception as _fle:
                return _http_json(self, 500, {"ok": False, "err": "cannot read folder: %s" % str(_fle)[:160]})
            for _e in _entries:
                try:
                    _nm = _e.name
                    if _nm.startswith("."):
                        continue
                    _full = _e.path
                    if _e.is_dir(follow_symlinks=False):
                        if _nm in _FILES_SEARCH_IGNORE:
                            continue
                        if _q and _q not in _nm.lower():
                            continue
                        _dirs.append({"name": _nm, "path": os.path.realpath(_full)})
                    elif _e.is_file(follow_symlinks=False):
                        if _FILES_RUNTIME_RE.search(_nm) or _fs_deny_name(_full):
                            continue
                        if _q and _q not in _nm.lower():
                            continue
                        try:
                            _st = _e.stat(follow_symlinks=False)
                            _size, _mtime = int(_st.st_size), int(_st.st_mtime)
                        except Exception:
                            _size, _mtime = 0, 0
                        _files.append({"name": _nm, "path": os.path.realpath(_full),
                                       "size": _size, "mtime": _mtime})
                except Exception:
                    continue
            _dirs.sort(key=lambda x: x["name"].lower())
            _files.sort(key=lambda x: x["name"].lower())
            if len(_dirs) + len(_files) > 600:
                _trunc = True
            _par = os.path.dirname(_cur)
            if _par == _cur:
                _par = ""
            return _http_json(self, 200, {"ok": True, "root": _root, "path": _cur, "parent": _par,
                                          "dirs": _dirs[:400], "files": _files[:400], "truncated": _trunc,
                                          "count": len(_dirs) + len(_files)})
        if path == "/repo/files":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _rfq = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            _rfsid = (_rfq.get("sid") or [""])[0]
            _rfroot = (str(os.environ.get("GAMA_PROJECT_DIR") or "").strip()
                       or _repo_from_text(_rfsid) or _code_project_dir(_rfsid))
            if not _rfroot or not os.path.isdir(_rfroot):
                return _http_json(self, 200, {"ok": False, "err": "no repo root", "root": "",
                                              "fallback": "files/search", "files": []})
            _rfres = _repo_files_search(_rfroot, (_rfq.get("q") or [""])[0],
                                        (_rfq.get("limit") or [str(_REPO_FILES_CAP)])[0])
            return _http_json(self, 200, _rfres)
        if path == "/todos":  # TODO_API_V1: GET /todos?sid=
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _tdq = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            _tdsid = (_tdq.get("sid") or [""])[0]
            if not _sess_guard(_tdsid, self._client_token()):  # SESS_ISOLATION_V1
                return _http_json(self, 403, {"ok": False, "err": "sid pripada drugom vlasniku", "sid": _tdsid})
            _tdr = _todo_read(_tdsid)
            return _http_json(self, 200 if _tdr.get("ok") else 400, _tdr)
        if path == "/session/events":  # DURABLE_EVENT_LOG_V1
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            from urllib.parse import urlparse as _usp_ev, parse_qs as _psq_ev
            _eq = _psq_ev(_usp_ev(self.path).query)
            _esid = (_eq.get("sid") or [""])[0]
            if not _esid or not _sid_ok(_esid):
                return _http_json(self, 400, {"ok": False, "err": "invalid sid"})
            if not _sess_can_access(_esid, self._client_token(), self._is_loopback_client()):
                return _http_json(self, 403, {"ok": False, "err": "sid pripada drugom vlasniku", "sid": _esid})
            try:
                _esince = int((_eq.get("since") or ["0"])[0] or 0)
            except Exception:
                _esince = 0
            try:
                _elim = int((_eq.get("limit") or ["200"])[0] or 200)
            except Exception:
                _elim = 200
            _eev, _elast, _etot = _evlog_read(_esid, since=_esince, limit=_elim)
            return _http_json(self, 200, {"ok": True, "sid": _esid, "events": _eev,
                                          "count": len(_eev), "last_seq": _elast, "total": _etot})
        if path == "/session":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            from urllib.parse import urlparse as _usp, parse_qs as _psq
            _sq = _psq(_usp(self.path).query)
            _sidq = (_sq.get("sid") or [""])[0]
            # SESS_ACCESS_V1: owner/admin/owner; non-loopback without owner -> 403 (do not claim someone else's sid)
            if not _sess_can_access(_sidq, self._client_token(), self._is_loopback_client()):
                return _http_json(self, 403, {"ok": False, "err": "sid pripada drugom vlasniku", "sid": _sidq})
            with SESSIONS_LOCK:
                _sv = list(SESSIONS.get(_sidq) or [])
            _actq = False
            try:
                _actq = bool(_running_has(_sidq))
            except Exception:
                _actq = False
            try:
                _lq = _live_get(_sidq) if _actq else None
            except Exception:
                _lq = None
            _sub_info = None
            if str(_sidq).startswith("sub-"):
                try:
                    with _ACTIVE_SUBS_LOCK:
                        _ar = dict(_ACTIVE_SUBS.get(_sidq) or {})
                    if not _ar:
                        try:
                            with _BG_SUBS_LOCK:
                                for _bv in _BG_SUBS.values():
                                    if isinstance(_bv, dict) and _bv.get("sub_sid") == _sidq:
                                        _ar = dict(_bv); break
                        except Exception:
                            pass
                    _sub_info = {"sub": True, "sub_sid": _sidq,
                                 "parent_sid": str(_ar.get("parent_sid") or ""),
                                 "role": str(_ar.get("role") or "general"),
                                 "description": str(_ar.get("description") or ""),
                                 "task": str(_ar.get("task") or "")[:400],
                                 "status": str(_ar.get("status") or ("running" if _actq else "done")),
                                 "model": str(_ar.get("model") or "")}
                except Exception:
                    _sub_info = {"sub": True, "sub_sid": _sidq, "status": "running" if _actq else "done", "model": ""}
                try:  # BATCH 183: durable child session metadata survives restart
                    with SESSIONS_LOCK:
                        _sm_child = dict((SESS_META.get(_sidq) or {}))
                    if isinstance(_sub_info, dict) and _sm_child:
                        for _sk in ("parent_sid", "role", "description", "model",
                                    "agent_mode", "agent_permission", "temperature"):
                            if _sm_child.get(_sk) not in (None, "") and not _sub_info.get(_sk):
                                _sub_info[_sk] = _sm_child.get(_sk)
                        if not _sub_info.get("parent_sid"):
                            _sub_info["parent_sid"] = str(_sm_child.get("parent_sid") or "")
                except Exception:
                    pass
                try:  # SUB_FAILED_STATUS_V1
                    if _sub_info and str(_sub_info.get("status") or "") == "done":
                        with _BG_SUBS_LOCK:
                            for _bv in _BG_SUBS.values():
                                if isinstance(_bv, dict) and _bv.get("sub_sid") == _sidq:
                                    if _bv.get("status") == "cancelled":
                                        _sub_info["status"] = "cancelled"
                                    elif _bv.get("ok") is False:
                                        _sub_info["status"] = "failed"
                                    break
                except Exception:
                    pass
            try:  # PENDING_EDITS_SESSION_V1: surface unresolved approvals on reload
                with _PENDING_LOCK:
                    _pend_n = sum(1 for _pv in _PENDING_EDITS.values()
                                  if str(_pv.get("sid") or "") == _sidq)
            except Exception:
                _pend_n = 0
            try:
                with _SID_MODEL_LOCK:
                    _sv_mdl = _SID_MODEL_OVERRIDE.get(_sidq) or ""
            except Exception:
                _sv_mdl = ""
            try:
                _rws_list = [{"turn_index": int(_rr.get("turn_index") or 0),
                              "messages_len": int(_rr.get("messages_len") or 0),
                              "ts": _rr.get("ts")} for _rr in _rewind_load(_sidq)]
            except Exception:
                _rws_list = []
            return _http_json(self, 200, {"ok": True, "sid": _sidq,
                                          "pending_edits": _pend_n, "model_override": _sv_mdl,
                                          "worktree": _sid_worktree_get(_sidq),
                                          "name": _session_name_get(_sidq),
                                          "subagent": _sub_info,
                                          "subagents": _subagent_hist_list(_sidq, limit=40),
                                          "owner": ("loopback" if self._is_loopback_client() else "self"),
                                          "active": _actq, "live": _lq, "rewind": _rws_list,
                                          "msgs": [{"role": m.get("role"), "content": m.get("content"),
                                                    "reasoning": str(m.get("reasoning") or "")[:HIST_REASON_MAX],
                                                    "notes": [str(x)[:1500] for x in (m.get("notes") or []) if str(x).strip()][:24],
                                                    "model": str(m.get("model") or "")[:120],
                                                    "compact": bool(m.get("compact")),
                                                    "compact_info": (m.get("compact_info") if isinstance(m.get("compact_info"), dict) else None),
                                                    "receipts": [dict(x) for x in (m.get("receipts") or []) if isinstance(x, dict)][:60],
                                                    "attachments": [{"filename": str(a.get("filename") or "")[:200],
                                                                     "path": str(a.get("path") or "")[:500],
                                                                     "is_image": bool(a.get("is_image")),
                                                                     "is_audio": bool(a.get("is_audio")),
                                                                     "mime": str(a.get("mime") or "")[:100]}
                                                                    for a in (m.get("attachments") or []) if isinstance(a, dict)][:8],
                                                    "steps": _hist_steps_compact(m.get("steps") or [])} for m in _sv]})
        if path == "/pending_edits":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "bad token"})
            _qsid = ""
            try:
                if "?" in self.path:
                    _qsid = (urllib.parse.parse_qs(self.path.split("?", 1)[1]).get("sid") or [""])[0]
            except Exception:
                _qsid = ""
            _p_tok = self._client_token()
            _p_admin = _token_admin_ok(_p_tok)
            if not _p_admin:
                if not _qsid or not _sess_can_access(_qsid, _p_tok, self._is_loopback_client()):
                    return _http_json(self, 403, {"ok": False, "err": "sid pripada drugoj sesiji"})
            with _PENDING_LOCK:
                _items = []
                for k, v in _PENDING_EDITS.items():
                    _vsid = str(v.get("sid") or "")
                    if _qsid and not _p_admin and _vsid and _vsid != _qsid:
                        continue
                    if _vsid and not _p_admin and not _sess_can_access(_vsid, _p_tok, self._is_loopback_client()):
                        continue
                    _dif = v.get("diff")
                    if not _dif and v.get("before") is not None and v.get("after") is not None:
                        try:
                            import difflib as _dfl
                            _dif = "".join(_dfl.unified_diff(str(v.get("before") or "").splitlines(True),
                                                             str(v.get("after") or "").splitlines(True),
                                                             fromfile="before", tofile="after"))[:6000]
                        except Exception:
                            _dif = ""
                    _items.append({"id": k, "path": v.get("path"), "cmd": v.get("cmd"),
                                   "ts": v.get("ts"), "label": v.get("label"), "diff": _dif,
                                   "kind": v.get("kind") or "edit"})
            return _http_json(self, 200, {"ok": True, "count": len(_items), "items": _items[:50]})
        if path == "/session/queue":  # SERVER_QUEUE_SYNC_V1
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            from urllib.parse import urlparse as _usp_q, parse_qs as _psq_q
            _q_sid = (_psq_q(_usp_q(self.path).query).get("sid") or [""])[0]
            if not _q_sid:
                return _http_json(self, 400, {"ok": False, "err": "sid is required"})
            if not _sid_ok(_q_sid):
                return _http_json(self, 400, {"ok": False, "err": "invalid sid"})
            if not _sess_can_access(_q_sid, self._client_token(), self._is_loopback_client()):
                return _http_json(self, 403, {"ok": False, "err": "sid pripada drugoj sesiji"})
            return _http_json(self, 200, {"ok": True, "sid": _q_sid, "items": _queue_get(_q_sid)})
        if path == "/steer":  # STEER_LIST_V1: pending ordered steer queue
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            from urllib.parse import urlparse as _usp_st, parse_qs as _psq_st
            _st_sid = (_psq_st(_usp_st(self.path).query).get("sid") or [""])[0]
            if not _st_sid or not _sess_can_access(_st_sid, self._client_token(), self._is_loopback_client()):
                return _http_json(self, 403, {"ok": False, "err": "sid pripada drugoj sesiji"})
            with _STEER_LOCK:
                _sit = _steer_items(_st_sid)
            return _http_json(self, 200, {"ok": True, "sid": _st_sid, "items": _sit})
        if path == "/session/shares":  # SHARE_LIST_V1: active share links for session
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _shq = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            _shsid = ((_shq.get("sid") or [""])[0] or "").strip()
            if not _shsid:
                return _http_json(self, 400, {"ok": False, "err": "sid is required"})
            if not _sess_guard(_shsid, self._client_token()):  # SESS_ISOLATION_V1
                return _http_json(self, 403, {"ok": False, "err": "sid pripada drugom vlasniku", "sid": _shsid})
            _shl = _share_list(_shsid, self._client_token())
            return _http_json(self, 200 if _shl.get("ok") else 403, _shl)
        if path == "/session/tree":  # SESSION_TREE_V1: branch/fork tree
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                import gama_session_tree as _ST2
                _tokt = self._client_token()
                _recs = []
                with SESSIONS_LOCK:
                    _items = list(SESS_META.items())
                for _sid_t, _mt in _items:
                    if not isinstance(_mt, dict):
                        continue
                    if not self._is_loopback_client() and not _sess_can_access(_sid_t, _tokt, False):
                        continue
                    _recs.append({"sid": _sid_t, "parent_sid": _mt.get("parent_sid"),
                                  "ts": _mt.get("ts"), "title": str(_mt.get("title") or "")[:80]})
                _inc = {str(_r.get("sid")) for _r in _recs}
                for _r in _recs:
                    if _r.get("parent_sid") is not None and str(_r.get("parent_sid")) not in _inc:
                        _r["parent_sid"] = None  # SESSION_TREE_PARENT_SCOPE_V1: never leak inaccessible parent sid
                return _http_json(self, 200, _ST2.build_tree(_recs))
            except Exception as _te:
                return _http_json(self, 200, {"ok": False, "err": "session/tree: %s" % str(_te)[:160]})
        if path == "/session/export":  # SESSION_EXPORT_V1: JSON export + redakcija tajni
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            from urllib.parse import urlparse as _uex, parse_qs as _qex
            _eq = _qex(_uex(self.path).query)
            _esid = (_eq.get("sid") or [""])[0]
            if not _sess_can_access(_esid, self._client_token(), self._is_loopback_client()):
                return _http_json(self, 403, {"ok": False, "err": "sid pripada drugom vlasniku", "sid": _esid})
            _efmt = str((_eq.get("format") or _eq.get("fmt") or ["json"])[0] or "json").lower()
            _eraw = str((_eq.get("raw") or ["0"])[0] or "0").strip().lower() in ("1", "true", "yes", "on")
            if _eraw and not (self._is_loopback_client() or _token_admin_ok(self._client_token())):
                return _http_json(self, 403, {"ok": False, "err": "raw export requires owner/admin or loopback"})
            if _efmt in ("md", "markdown"):
                _ex = _sess_export_md(_esid)
            elif _efmt in ("html", "htm"):
                _ex = _sess_export_html(_esid)
            else:
                _ex = _sess_export(_esid, raw=_eraw)
            return _http_json(self, 200 if _ex.get("ok") else 404, _ex)
        if path.startswith("/plan/"):
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _pid = path[len("/plan/"):].strip("/")
            if not _plan_id_ok(_pid):
                return _http_json(self, 400, {"ok": False, "err": "invalid plan id"})
            _ptxt = _plan_read(_pid)
            if _ptxt is None:
                return _http_json(self, 404, {"ok": False, "err": "plan does not exist", "plan_id": _pid})
            return _http_json(self, 200, {"ok": True, "plan_id": _pid, "path": _plan_path(_pid), "plan": _ptxt})
        if path == "/oc_sessions":  # OC_SESSIONS_V1: opencode sessions (read-only from opencode.db)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            from urllib.parse import urlparse as _uoc, parse_qs as _qoc
            _qo = _qoc(_uoc(self.path).query)
            try:
                _hrs = float((_qo.get("hours") or ["24"])[0])
                _lim = int((_qo.get("limit") or ["60"])[0])
            except Exception:
                _hrs, _lim = 24.0, 60
            try:
                import gama_oc_sessions as _OCS
                return _http_json(self, 200, {"ok": True, "sessions": _OCS.list_sessions(_hrs, _lim)})
            except Exception as _oe:
                return _http_json(self, 200, {"ok": False, "err": "oc_sessions: %s" % str(_oe)[:150]})
        if path == "/oc_session":  # OC_SESSION_V1: history of a single opencode session
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            from urllib.parse import urlparse as _uoc2, parse_qs as _qoc2
            _qo2 = _qoc2(_uoc2(self.path).query)
            _oid = (_qo2.get("id") or [""])[0]
            try:
                import gama_oc_sessions as _OCS2
                return _http_json(self, 200, {"ok": True, "id": _oid, "msgs": _OCS2.get_session(_oid)})
            except Exception as _oe2:
                return _http_json(self, 200, {"ok": False, "err": "oc_session: %s" % str(_oe2)[:150]})
        if path == "/models/health":  # MODEL_HEALTH_V1: ?limit=N&probe=0|1 (kes TTL 300s)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                from urllib.parse import urlparse as _uht, parse_qs as _qht
                _qh = _qht(_uht(self.path).query)
                _lh = int((_qh.get("limit") or ["30"])[0])
                _ph = str((_qh.get("probe") or ["0"])[0]).strip().lower() in ("1", "true", "on", "yes")
                if _external_profile():
                    _ms = []; _seenm = set()
                    for _p in (PROVIDERS or []):
                        _pm = str((_p or {}).get("model") or "").strip()
                        if _pm and _pm not in _seenm:
                            _seenm.add(_pm)
                            _ms.append({"id": _pm, "ok": True, "provider": str((_p or {}).get("name") or "provider"), "latency_ms": 0})
                    _cm0 = str(CONFIG.get("model") or "").strip()
                    if _cm0 and _cm0 not in _seenm:
                        _ms.append({"id": _cm0, "ok": True, "provider": "configured", "latency_ms": 0})
                    return _http_json(self, 200, {"ok": True, "models": _ms[:_lh], "count": len(_ms), "public": True})
                return _http_json(self, 200, _models_health(_lh, _ph))
            except Exception as _mhe:
                return _http_json(self, 200, {"ok": False, "err": "models/health: %s" % str(_mhe)[:160],
                                              "models": []})
        if path == "/models/rich":  # MODELS_RICH_V1: {id,provider,context,reasoning[]} za UI model picker
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            if _external_profile():
                _out = []
                _seen = set()
                try:
                    for _p in (PROVIDERS or []):
                        _pm = str((_p or {}).get("model") or "").strip()
                        _pn = str((_p or {}).get("name") or "provider").strip()
                        if _pm and _pm not in _seen:
                            _out.append({"id": _pm, "provider": _pn,
                                         "context": _context_window(_pm), "reasoning": _infer_reasoning_levels(_pm)})
                            _seen.add(_pm)
                    _cm = str(CONFIG.get("model") or "").strip()
                    if _cm and _cm not in _seen:
                        _out.append({"id": _cm, "provider": "configured",
                                     "context": _context_window(_cm), "reasoning": _infer_reasoning_levels(_cm)})
                        _seen.add(_cm)
                except Exception:
                    pass
                return _http_json(self, 200, {"ok": bool(_out), "count": len(_out),
                                              "models": _models_with_health(_out)})
            try:
                return _http_json(self, 200, _models_rich())
            except Exception as _mre:
                return _http_json(self, 200, {"ok": False, "err": "models/rich: %s" % str(_mre)[:160],
                                              "models": []})
        if path == "/tool-modes":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                _tm_adm_g = _tool_mode_admin(self._client_token())
                _tm_cur = _tool_mode_resolve(self.headers.get("X-Gama-Tool-Mode") or "", model=CONFIG.get("model"),
                                             admin=_tm_adm_g)
                return _http_json(self, 200, {"ok": True, "default": _tool_mode_default(),
                                              "current": _tm_cur, "admin": bool(_tm_adm_g),
                                              "modes": _tool_mode_catalog(_tm_adm_g)})
            except Exception as _tmg:
                return _http_json(self, 500, {"ok": False, "err": str(_tmg)[:160]})
        if path == "/models":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            if _external_profile():
                _mm = []
                _seen = set()
                try:
                    for _p in (PROVIDERS or []):
                        _pm = str((_p or {}).get("model") or "").strip()
                        _pn = str((_p or {}).get("name") or "provider").strip()
                        if _pm and _pm not in _seen:
                            _mm.append({"id": _pm, "provider": _pn, "ok": True})
                            _seen.add(_pm)
                    _cm = str(CONFIG.get("model") or "").strip()
                    if _cm and _cm not in _seen:
                        _mm.append({"id": _cm, "provider": "configured", "ok": True})
                except Exception:
                    pass
                return _http_json(self, 200, {"ok": True, "count": len(_mm), "presets": [], "models": _mm})
            return _http_json(self, 200, list_models())
        if path == "/repomap":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _q = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            _rm_path = (_q.get("path") or [None])[0]
            if _rm_path and not _fs_ok(_rm_path):
                return _http_json(self, 403, {"ok": False, "err": "path not allowed"})
            try:
                _rm_mf = int((_q.get("max_files") or ["20"])[0])
            except Exception:
                _rm_mf = 20
            _rm_mf = max(1, min(_rm_mf, 64))
            return _http_json(self, 200, repomap(_rm_path, (_q.get("query") or [""])[0], _rm_mf))
        if path == "/checkpoints":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            return _http_json(self, 200, checkpoint_list())
        if path == "/metrics/behavior":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _rows = []
            _p = _runs_path()
            try:
                with open(_p, "r", encoding="utf-8", errors="replace") as f:
                    for _ln in f.readlines()[-1000:]:
                        try:
                            _rows.append(json.loads(_ln))
                        except Exception:
                            continue
            except Exception:
                pass
            _steps = sorted(int(r.get("steps") or 0) for r in _rows)
            _lat = []
            _ctx = []
            _dsml = 0
            _rre = __import__("re")
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "harness.log"),
                          "r", encoding="utf-8", errors="replace") as _lf:
                    for _ln in _lf.readlines()[-4000:]:
                        if "LLM_CALL_V1" in _ln:
                            _m = _rre.search(r"ctx_chars=(\d+)", _ln)
                            if _m:
                                _ctx.append(int(_m.group(1)))
                        if "DSML_LEAK_V1" in _ln:
                            _dsml += 1
                        if "SLOW_REQ POST /chat" in _ln:
                            _m = _rre.search(r"(\d+)ms", _ln)
                            if _m:
                                _lat.append(int(_m.group(1)))
            except Exception as _bex:
                log("BEHAVIOR_V1 parse greska: %s" % str(_bex)[:120], "warn")
            def _pct(_v, _q):
                if not _v:
                    return 0
                _v = sorted(_v)
                return _v[min(len(_v) - 1, int(round(_q / 100.0 * (len(_v) - 1))))]
            return _http_json(self, 200, {
                "ok": True, "runs": len(_rows),
                "steps_p50": _pct(_steps, 50), "steps_p95": _pct(_steps, 95), "steps_max": (_steps[-1] if _steps else 0),
                "slow_runs_gt12": sum(1 for x in _steps if x > 12),
                "latency_ms_p50": _pct(_lat, 50), "latency_ms_p95": _pct(_lat, 95),
                "ctx_p50": _pct(_ctx, 50), "ctx_p95": _pct(_ctx, 95), "ctx_max": max(_ctx) if _ctx else 0,
                "dsml_leaks": _dsml,
                "note": "ponasanje: koraci/latencija/kontekst/DSML; ctx>60000 = rizik"})
        if path == "/metrics/gate":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _p = _runs_path()
            _rows = []
            try:
                with open(_p, "r", encoding="utf-8", errors="replace") as f:
                    for _ln in f.readlines()[-5000:]:
                        try:
                            _rows.append(json.loads(_ln))
                        except Exception:
                            continue
            except Exception:
                pass
            _n = len(_rows)
            _ok = sum(1 for r in _rows if r.get("ok"))
            _ver = sum(1 for r in _rows if r.get("verified"))
            _zero = sum(1 for r in _rows if not r.get("ok"))
            _code = [r for r in _rows if str(r.get("cause") or "").startswith(("max_steps", "tools_failed", "no_tool", "unverified"))]
            return _http_json(self, 200, {
                "ok": True, "runs": _n,
                "gate_fraction": round(100.0 * _ver / max(1, _n), 1),
                "ok_share": round(100.0 * _ok / max(1, _n), 1),
                "zeros": _zero, "zeros_share": round(100.0 * _zero / max(1, _n), 1),
                "zero_classes": {k: sum(1 for r in _code if str(r.get("cause")) == k)
                                 for k in sorted({str(r.get("cause")) for r in _code})},
                "note": "primary metric: gate_fraction (verified) and zeros; a single-run average is not a metric"})
        if path == "/metrics/runs":  # RUN_LABEL_V1: distribucija uzroka (trend pouzdanosti)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _p = _runs_path()
            _rows = []
            try:
                with open(_p, "r", encoding="utf-8", errors="replace") as f:
                    for _ln in f.readlines()[-2000:]:
                        try:
                            _rows.append(json.loads(_ln))
                        except Exception:
                            continue
            except Exception:
                pass
            _by = {}
            for _r in _rows:
                _c = str(_r.get("cause") or "?")
                _v = _by.setdefault(_c, {"n": 0, "ok": 0, "verified": 0})
                _v["n"] += 1
                _v["ok"] += 1 if _r.get("ok") else 0
                _v["verified"] += 1 if _r.get("verified") else 0
            for _c, _v in _by.items():
                _v["share"] = round(100.0 * _v["n"] / max(1, len(_rows)), 1)
            return _http_json(self, 200, {"ok": True, "runs": len(_rows), "causes": _by,
                                          "last": _rows[-5:]})
        if path == "/metrics/tools":  # TOOL_ERR_TELEMETRY_V1: greske po alatu (unknown = bug)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            try:
                with _TOOL_ERR_LOCK:
                    _snap = {k: dict(v) for k, v in _TOOL_ERR_STATS.items()}
            except Exception:
                _snap = {}
            _rows = []
            try:
                with _TOOL_LAT_LOCK:
                    _lat = {k: dict(v) for k, v in _TOOL_LAT.items()}
                    _slowev = list(_TOOL_SLOW_EVENTS)
            except Exception:
                _lat, _slowev = {}, []
            for _t, _c in _snap.items():
                _tot = sum(int(v) for k, v in _c.items() if k != "last_ts") or 1
                _errs = _tot - int(_c.get("ok") or 0)
                _l = _lat.get(_t) or {}
                _rows.append({"tool": _t, "calls": _tot, "errors": _errs,
                              "err_rate": round(100.0 * _errs / _tot, 1),
                              "avg_ms": int(1000.0 * (_l.get("sum") or 0) / max(1, _l.get("n") or 1)) if _l else None,
                              "max_ms": int(1000.0 * (_l.get("max") or 0)) if _l else None,
                              "slow_n": _l.get("slow"), "timeouts": _l.get("timeouts"),
                              "cats": {k: v for k, v in _c.items() if k != "last_ts"}})
            _seen_t = {r["tool"] for r in _rows}
            for _t, _l in _lat.items():  # TOOL_LAT_V1: tools without a single error must not disappear from the metric
                if _t in _seen_t:
                    continue
                _rows.append({"tool": _t, "calls": _l.get("n") or 0, "errors": _l.get("err") or 0,
                              "err_rate": 0.0,
                              "avg_ms": int(1000.0 * (_l.get("sum") or 0) / max(1, _l.get("n") or 1)),
                              "max_ms": int(1000.0 * (_l.get("max") or 0)),
                              "slow_n": _l.get("slow"), "timeouts": _l.get("timeouts"), "cats": {}})
            _rows.sort(key=lambda r: (-r["errors"], -r["calls"]))
            _slowest = sorted([r for r in _rows if (r.get("calls") or 0) > 0],
                              key=lambda r: -(r.get("avg_ms") or 0))[:10]
            return _http_json(self, 200, {"ok": True, "tools": len(_rows), "rows": _rows[:40],
                                          "slowest": _slowest, "slow_events": _slowev[-10:],
                                          "slow_threshold_s": _TOOL_SLOW_S})
        if path == "/fastpaths":
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _g = vars(harness)
            _all = sorted([k for k in _g if k.startswith("try_fast_")])
            _off = set(vars(harness).get("_FASTPATH_DISABLED") or [])
            _act = [k for k in _all if k not in _off]
            return _http_json(self, 200, {
                "ok": True, "core": sorted(_FASTPATH_CORE),
                "active": _act, "active_n": len(_act),
                "disabled": sorted(_off), "disabled_n": len(_off),
                "note": "disabled = try_fast_* outside _FASTPATH_CORE (gate); enable by adding to _FASTPATH_CORE"})
        if path == "/metrics/agent":  # RUN_MANIFEST stats (success rate, steps, models, tools)
            if not self._auth_ok():
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            _q = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            try:
                _dd = int((_q.get("days") or ["7"])[0])
            except Exception:
                _dd = 7
            return _http_json(self, 200, _manifest_stats(days=_dd))
        if path in ("/stream", "/sse"):
            _tok = str(CONFIG.get("token") or "")
            _tok_old = str(CONFIG.get("token_old") or "")  # DUAL_TOKEN_V1
            _qtok = ""
            _qticket = ""
            _qsid = ""
            _qlast = ""
            try:
                if "?" in self.path:
                    _q = urllib.parse.parse_qs(self.path.split("?", 1)[1])
                    _qticket = (_q.get("ticket") or [""])[0]  # STREAM_TICKET_V1 (preporuceno)
                    _qlast = str((_q.get("last_event_id") or _q.get("last_id") or [""])[0] or "").strip()
                    if str(os.environ.get("GAMA_STREAM_ALLOW_QTOKEN", "0")).lower() in (
                            "1", "true", "on", "yes"):
                        _qtok = (_q.get("token") or _q.get("t") or [""])[0]
                        if _qtok and not _query_token_allowed(self._is_loopback_client(), _qtok):
                            _qtok = ""
                    _qsid = (_q.get("sid") or [""])[0]  # STREAM_SID_SCOPE_V1
            except Exception:
                _qtok = ""
                _qticket = ""
            _ticket_ok = False
            _ticket_sid = None
            _qtok_val = str(self._client_token() or "")
            if _qticket:
                _ticket_sid = _stream_ticket_consume(_qticket, _qsid, token=_qtok_val)
                _ticket_ok = _ticket_sid is not None
                if _ticket_ok and _ticket_sid:
                    _qsid = _ticket_sid
            _h = self.headers.get("X-Token") or ""
            _hdr_ok = bool(_tok) and _hmac_eq(_h, _tok)
            _hdr_old_ok = bool(_tok_old) and _hmac_eq(_h, _tok_old)
            _qtok_ok = bool(_qtok) and (_hmac_eq(_qtok, _tok)
                                        or (bool(_tok_old) and _hmac_eq(_qtok, _tok_old)))
            if not (_ticket_ok or _hdr_ok or _hdr_old_ok or _qtok_ok):
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            if _qsid and not (_ticket_ok and _ticket_sid):
                # TICKET_CAPABILITY_MODEL_V1: ticket is a short-lived bearer capability (TTL 60-300s,
                _stok = _qtok_val or _h or ""
                if not _sess_can_access(_qsid, _stok, self._is_loopback_client()):
                    return _http_json(self, 403, {"ok": False, "err": "sid pripada drugom vlasniku", "sid": _qsid})
            try:  # SSE_QUEUE_MAX_CFG_V1 (2026-11-10)
                _q = _queue.Queue(maxsize=int(os.environ.get("GAMA_SSE_MAXQ") or 2000))
            except Exception:
                _q = _queue.Queue(maxsize=2000)
            # SSE_REPLAY_V1: support Last-Event-ID header or ?last_event_id= query
            if not _qlast:
                try:
                    _qlast = str(self.headers.get("Last-Event-ID") or "").strip()
                except Exception:
                    _qlast = ""
            # STREAM_REG_BEFORE_REPLAY_V1: register the subscriber BEFORE taking the replay snapshot.
            # Previously events emitted between _sse_ring_since() and _stream_register() were in
            # neither the snapshot nor the queue and were lost forever.
            _stream_register(_q, _qsid)
            _replay = []
            _replay_max = 0
            try:
                if _qlast and _qsid:
                    _replay = _sse_ring_since(_qsid, int(float(_qlast)))
                    if _replay:
                        _replay_max = max(x[0] for x in _replay)
            except Exception:
                _replay = []
                _replay_max = 0
            # STREAM_REG_BEFORE_OPEN_V1: EventSource fires `open` as soon as headers arrive;
            # subscriber is already registered so the first gama_text chunks are never missed.
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                try:
                    self.connection.settimeout(20)  # CRITICAL_SSE_TIMEOUT_V1 (2026-11-11)
                except Exception:
                    pass
                self.wfile.write(b": gama-stream\n\n")
                if _replay:
                    for _rseq, _rev in _replay:
                        try:
                            self.wfile.write(("id: %d\ndata: %s\n\n" % (
                                int(_rseq), json.dumps(_rev, ensure_ascii=False))).encode("utf-8"))
                        except Exception:
                            break
                    self.wfile.flush()
                    try:
                        log("SSE_REPLAY_V1: sid=%s last=%s replayed=%d" % (_qsid[:30], _qlast, len(_replay)))
                    except Exception:
                        pass
                self.wfile.flush()
            except (BrokenPipeError, OSError):
                _stream_unregister(_q)
                return
            except Exception:
                _stream_unregister(_q)
                return
            try:
                _last_ping = time.time()
                _stream_t0 = time.time()
                try:
                    _stream_max = float(os.environ.get("GAMA_STREAM_MAX_S", "3600") or 3600)
                except Exception:
                    _stream_max = 900.0
                while True:
                    if _stream_max > 0 and (time.time() - _stream_t0) > _stream_max:
                        try:  # STREAM_RECONNECT_NOTICE_V1: tell client to reopen quietly
                            self.wfile.write(b'data: {"type":"reconnect"}\n\n')
                            self.wfile.flush()
                        except Exception:
                            pass
                        break  # STREAM_MAX_DEADLINE_V1
                    try:
                        d = _q.get(timeout=1.0)  # CRITICAL_SSE_TICK_V1: brza detekcija prekida
                    except _queue.Empty:
                        # CRITICAL_SSE_DISCONNECT_V1 (2026-11-11): klijent zatvorio vezu -> izadji odmah
                        try:
                            import select as _sel
                            import socket as _sock
                            _rr, _, _ = _sel.select([self.connection], [], [], 0)
                            if _rr:
                                _peek = self.connection.recv(1, _sock.MSG_PEEK)
                                if not _peek:
                                    break
                        except Exception:
                            break
                        if (time.time() - _last_ping) >= 15:  # ping svakih 15s
                            try:
                                self.wfile.write(b": ping\n\n")
                                self.wfile.flush()
                                _last_ping = time.time()
                            except (BrokenPipeError, OSError):
                                break
                            except Exception:
                                break
                        continue
                    try:
                        if _replay_max:
                            try:
                                _sq = int((d or {}).get("_sse_seq") or 0)
                                if _sq and _sq <= _replay_max:
                                    continue  # already sent in replay snapshot
                            except Exception:
                                pass
                        _ev = _stream_event(d, _qsid or None)  # STR01_STREAM_SCOPE_V1
                        if _ev is None:
                            continue
                        _sse_ring_add(_qsid, _ev)
                        _sid_line = ""
                        try:
                            if _ev.get("_sse_seq") is not None:
                                _sid_line = "id: %d\n" % int(_ev["_sse_seq"])
                        except Exception:
                            _sid_line = ""
                        try:
                            _js_ev = json.dumps(_ev, ensure_ascii=False, default=str)
                        except Exception:
                            continue
                        _line = _sid_line + "data: " + _js_ev + "\n\n"
                        self.wfile.write(_line.encode("utf-8"))
                        self.wfile.flush()
                    except (BrokenPipeError, OSError):
                        break
                    except Exception:
                        continue
            finally:
                _stream_unregister(_q)  # CRITICAL_SSE_CLEANUP_V1
            return
        if path in ("/nodes", "/ruke", "/cvorovi"):
            if not self._auth_ok():  # SENSITIVE_GET_AUTH_V1
                return _http_json(self, 401, {"ok": False, "err": "unauthorized"})
            if _NODES_CACHE[0] + 60 < time.time():
                try:
                    r = fleet_all("who", timeout=40)
                    res = r.get("results") or {}
                    _NODES_CACHE[0] = time.time()

                    def _nd(n, v):
                        cl = v.get("caps") or []
                        src = "advertised"
                        os_ = v.get("os") or NODE_OS.get(n)
                        if not cl:
                            cl = node_caps_static(n)
                            src = "static"
                        return {"os": os_, "host": v.get("host"), "caps": len(cl),
                                "cap_list": cl, "caps_source": src}

                    _NODES_CACHE[1] = {n: _nd(n, v) for n, v in res.items()}
                except Exception as e:
                    return _http_json(self, 200, {"ok": False, "err": str(e)[:150]})
            return _http_json(self, 200, {"ok": True, "nodes": _NODES_CACHE[1]})
        # PWA_STATIC_V1
        _STATIC = {
            "/manifest.json": ("manifest.json", "application/manifest+json; charset=utf-8"),
            "/manifest.webmanifest": ("manifest.json", "application/manifest+json; charset=utf-8"),
            "/sw.js": ("sw.js", "application/javascript; charset=utf-8"),
            "/icon-192.png": ("icon-192.png", "image/png"),
            "/icon-512.png": ("icon-512.png", "image/png"),
            "/icon-maskable-512.png": ("icon-maskable-512.png", "image/png"),
            "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
            "/favicon.ico": ("favicon.ico", "image/x-icon"),
        }
        if path in _STATIC:
            _fn, _ct = _STATIC[path]
            try:
                _asset_path = _static_asset_path(_fn)
                if not _asset_path:
                    raise FileNotFoundError(_fn)
                with open(_asset_path, "rb") as _sf:
                    _sb = _sf.read()
                self.send_response(200)
                self.send_header("Content-Type", _ct)
                self.send_header("Cache-Control", "no-cache" if _fn in ("sw.js", "manifest.json") else "public, max-age=86400")
                if path == "/sw.js":
                    self.send_header("Service-Worker-Allowed", "/")
                for _hk, _hv in _security_headers().items():
                    self.send_header(_hk, _hv)
                self.send_header("Content-Length", str(len(_sb)))
                self.end_headers()
                self.wfile.write(_sb)
            except Exception as _se:
                _http_json(self, 404, {"ok": False, "err": str(_se)})
            return
        if path in ("/", "/app", "/legacy"):
            if path == "/":
                try:
                    self.send_response(302)
                    self.send_header("Location", "/ui")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                except Exception:
                    pass
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui.html"), "r", encoding="utf-8") as _f:
                    _html = _f.read()
                _b = _html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(_b)))
                self.end_headers()
                self.wfile.write(_b)
            except Exception as _e:
                _http_json(self, 500, {"ok": False, "err": str(_e)})
            return
        return _http_json(self, 404, {"ok": False, "err": "not found"})


_do_GET_impl = _ExtractedHarnessHandlerMethods._do_GET_impl
