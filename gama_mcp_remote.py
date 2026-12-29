#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_mcp_remote.py - MCP Streamable HTTP remote client (MCP_HTTP_CLIENT_V1).

Provides `MCPHttp`, a duck-type compatible remote counterpart of `MCPStdio`
(gama_mcp_stdio.py). It talks JSON-RPC 2.0 over a single POST endpoint
(Streamable HTTP transport), accepts JSON or SSE replies, keeps
Mcp-Session-Id, and sends a best-effort DELETE on teardown.

Security model:
  * disabled unless GAMA_MCP_REMOTE=1
  * refused in external/empty GAMA_PROFILE unless GAMA_ALLOW_OPERATOR=1
  * only streamable-http transport (SSE transport is rejected)
  * every request goes through gama_ssrf._ssrf_check with DNS pinning
    (resolve -> _ssrf_pin_enter -> request -> _ssrf_pin_clear), no redirects
  * plain http is accepted only for loopback hosts with GAMA_MCP_ALLOW_LOOPBACK=1
  * headers are stored as env:/vault: references and resolved per request via
    gama_mcp_oauth._resolve_ref; resolved values are never stored/logged
  * OAuth bearer token is fetched per request; on 401 invalidate + retry once
  * tools/call is never retried after timeout/5xx (no mutating retries)
  * response body is capped (4 MiB) and every request has a wall deadline
"""
from __future__ import annotations

import http.client
import json
import os
import re
import socket
import ssl
import time
from urllib.parse import urlsplit

import gama_mcp_oauth
import gama_ssrf
from gama_mcp_stdio import (
    MCPDead,
    MCPError,
    MCPRemoteError,
    MCPStdio,
    MCPTimeout,
    _protocol_versions,
)

MAX_BODY_BYTES = 4 * 1024 * 1024
MAX_URL_LEN = 2048
MAX_HEADER_VALUE_LEN = 8192
MAX_NOTIFICATIONS = 200
DEFAULT_TIMEOUT = 40.0
DELETE_TIMEOUT = 2.0

HEADER_NAME_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")
REF_RE = re.compile(r"^(env:[A-Za-z_][A-Za-z0-9_]*|vault:[A-Za-z0-9_./-]{1,128})$")
CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_FORBIDDEN_HEADERS = {"host", "content-length", "transfer-encoding", "connection"}
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
# Methods that are safe to replay after a 404 (stale session) re-initialize.
_SAFE_REINIT_METHODS = {
    "ping", "tools/list", "resources/list", "resources/templates/list",
    "prompts/list", "resources/read", "prompts/get",
}


class MCPHttpStatusError(MCPRemoteError):
    """HTTP-level error (non-2xx) with the status code attached."""

    def __init__(self, message="", status=None):
        super().__init__(message)
        self.status = status


def _env_true(name):
    return str(os.environ.get(name, "") or "").strip().lower() in ("1", "true", "yes", "on")


def _is_loopback_host(host):
    h = str(host or "").strip().strip("[]").rstrip(".").lower()
    if not h:
        return False
    if h in _LOOPBACK_HOSTS:
        return True
    try:
        import ipaddress
        return bool(ipaddress.ip_address(h).is_loopback)
    except Exception:
        return False


class MCPHttp(MCPStdio):
    """Streamable HTTP MCP client compatible with MCPStdio's public surface."""

    def __init__(self, name, url, transport="streamable-http", headers=None,
                 oauth=None, timeout=DEFAULT_TIMEOUT, ping_timeout=None,
                 env=None, oauth_path=None, oauth_store=None):
        super().__init__(name, [], env=env, timeout=timeout, ping_timeout=ping_timeout)
        self._check_gate()
        self.url = self._validate_url(url)
        self.transport = self._validate_transport(transport)
        self.headers = self._validate_headers(headers)
        self.oauth = oauth if oauth is not None else None
        self.oauth_config = self.oauth
        self.oauth_path = oauth_path
        self.oauth_store = oauth_store
        self.proc = None
        self.session_id = ""
        self._initialized = False
        self._in_spawn = False
        self._reinit_depth = 0
        self._last_ping = 0.0
        self._last_ping_ok = False
        self.tools = []
        self.by_name = {}
        self.protocol_version = None
        self.protocol_requested = None
        self.server_capabilities = {}
        self.server_info = {}
        self.instructions = ""
        self.resources_cache = []
        self.prompts_cache = []
        self.cached_tools = False
        self.offline = False
        self.notifications = []
        self._killed = False
        self._id = 0

    def __repr__(self):
        # Never include headers/oauth/url query in repr (secret refs stay out of logs).
        return "<MCPHttp name=%r transport=%s initialized=%s>" % (
            self.name, self.transport, bool(self._initialized))

    # ------------------------------------------------------------- validation
    def _check_gate(self):
        if not _env_true("GAMA_MCP_REMOTE"):
            raise MCPRemoteError("remote MCP disabled: set GAMA_MCP_REMOTE=1")
        profile = str(os.environ.get("GAMA_PROFILE", "") or "").strip().lower()
        if profile in ("", "external") and not _env_true("GAMA_ALLOW_OPERATOR"):
            raise MCPRemoteError(
                "remote MCP refused in external/empty profile (GAMA_PROFILE=%r); "
                "set GAMA_PROFILE=code|business|full or GAMA_ALLOW_OPERATOR=1" % profile)

    @staticmethod
    def _validate_transport(transport):
        raw = transport
        tr = str(raw if raw is not None else "streamable-http").strip().lower()
        if tr in ("", "streamable-http", "streamable_http", "http", "https"):
            return "streamable-http"
        if tr == "sse":
            raise MCPRemoteError(
                "unsupported transport 'sse': only streamable-http is supported")
        raise MCPRemoteError(
            "unsupported transport %r: only streamable-http is supported" % (raw,))

    @staticmethod
    def _validate_url(url):
        if not isinstance(url, str):
            raise MCPRemoteError("remote MCP url must be a string")
        text = url.strip()
        if not text or len(text) > MAX_URL_LEN or CTRL_RE.search(text):
            raise MCPRemoteError("invalid remote MCP url")
        try:
            parts = urlsplit(text)
            port = parts.port  # noqa: F841 - validates port
        except Exception:
            raise MCPRemoteError("invalid remote MCP url")
        scheme = (parts.scheme or "").lower()
        host = (parts.hostname or "").strip()
        if not scheme or not parts.netloc or not host:
            raise MCPRemoteError("remote MCP url must be absolute")
        if parts.username or parts.password:
            raise MCPRemoteError("remote MCP url must not contain userinfo")
        if parts.fragment:
            raise MCPRemoteError("remote MCP url must not contain a fragment")
        if scheme == "https":
            return text
        if scheme == "http":
            if not _is_loopback_host(host):
                raise MCPRemoteError("remote MCP url must use https (http only for loopback)")
            if not _env_true("GAMA_MCP_ALLOW_LOOPBACK"):
                raise MCPRemoteError(
                    "loopback http remote MCP url requires GAMA_MCP_ALLOW_LOOPBACK=1")
            return text
        raise MCPRemoteError("remote MCP url must use https (got scheme %r)" % scheme)

    @staticmethod
    def _validate_headers(headers):
        if headers is None:
            return {}
        if not isinstance(headers, dict):
            raise MCPRemoteError("headers must be a dict of name -> env:/vault: reference")
        if len(headers) > 32:
            raise MCPRemoteError("too many header entries (max 32)")
        out = {}
        for key, value in headers.items():
            name = str(key)
            if not HEADER_NAME_RE.match(name):
                raise MCPRemoteError("invalid header name %r" % name[:80])
            if name.lower() in _FORBIDDEN_HEADERS:
                raise MCPRemoteError("header %r is not allowed" % name)
            if not isinstance(value, str):
                raise MCPRemoteError("header %s must be a reference string" % name)
            if not REF_RE.match(value):
                raise MCPRemoteError(
                    "header %s must be a reference (env:VAR or vault:<rel>)" % name)
            out[name] = value
        return out

    @staticmethod
    def _oauth_enabled(oauth):
        if isinstance(oauth, dict):
            return bool(oauth) and oauth.get("enabled") is not False
        return bool(oauth)

    def _oauth_paths(self):
        path = self.oauth_path or os.environ.get("GAMA_MCP_SERVERS_PATH") or None
        store = self.oauth_store or os.environ.get("GAMA_MCP_OAUTH_STORE") or None
        return path, store

    # ---------------------------------------------------------------- headers
    def _build_headers(self):
        """Resolve header refs and OAuth token NOW (values never stored)."""
        out = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "User-Agent": "gama-mcp-remote/1.0",
        }
        if self.protocol_version:
            out["MCP-Protocol-Version"] = str(self.protocol_version)
        if self.session_id:
            out["Mcp-Session-Id"] = str(self.session_id)
        for name, ref in (self.headers or {}).items():
            try:
                val = gama_mcp_oauth._resolve_ref(ref, "header %s" % name)
            except Exception as exc:
                raise MCPRemoteError("header %s reference error: %s" % (name, str(exc)[:160]))
            if not isinstance(val, str) or CTRL_RE.search(val) or len(val) > MAX_HEADER_VALUE_LEN:
                raise MCPRemoteError("header %s resolved value is invalid" % name)
            out[name] = val
        if self._oauth_enabled(self.oauth):
            path, store = self._oauth_paths()
            try:
                token = gama_mcp_oauth.access_token(self.name, path=path, store=store)
            except Exception as exc:
                raise MCPRemoteError("oauth token error for %s: %s" % (self.name, str(exc)[:160]))
            if not token or CTRL_RE.search(str(token)):
                raise MCPRemoteError("oauth token for %s is invalid" % self.name)
            out["Authorization"] = "Bearer %s" % token
        return out

    # --------------------------------------------------------------- transport
    def _ssrf_guard(self):
        """Validate URL/SSRF for one request; returns (host, ips_to_pin)."""
        self._validate_url(self.url)
        parts = urlsplit(self.url)
        host = (parts.hostname or "").strip()
        ok, reason, ips = gama_ssrf._ssrf_check(self.url)
        loopback = _is_loopback_host(host)
        allow_loop = loopback and _env_true("GAMA_MCP_ALLOW_LOOPBACK")
        if not ok and not allow_loop:
            raise MCPRemoteError("ssrf blocked: %s" % (reason or "denied"))
        if allow_loop:
            # Explicit loopback opt-in: never pin loopback to a resolved public IP.
            return host, []
        return host, list(ips or [])

    @staticmethod
    def _set_socket_timeout(conn, deadline):
        rem = deadline - time.time()
        if rem <= 0:
            raise MCPTimeout("deadline exceeded")
        try:
            if getattr(conn, "sock", None) is not None:
                conn.sock.settimeout(max(0.01, rem))
        except Exception:
            pass

    def _read_json_body(self, resp, conn, deadline):
        cl = resp.getheader("Content-Length")
        if cl:
            try:
                if int(cl) > MAX_BODY_BYTES:
                    raise MCPRemoteError("response body too large")
            except ValueError:
                pass
        chunks = []
        total = 0
        while True:
            rem = deadline - time.time()
            if rem <= 0:
                raise MCPTimeout("deadline exceeded")
            self._set_socket_timeout(conn, deadline)
            try:
                reader = getattr(resp, "read1", None)
                chunk = reader(65536) if callable(reader) else resp.read(65536)
            except (socket.timeout, TimeoutError):
                raise MCPTimeout("deadline exceeded")
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_BODY_BYTES:
                raise MCPRemoteError("response body too large")
            chunks.append(chunk)
        return b"".join(chunks)

    def _read_sse_body(self, resp, conn, deadline, expect_id):
        """Incrementally parse SSE; stop early once the matching response arrives."""
        messages = []
        data_lines = []
        total = 0
        stopped = False

        def _dispatch():
            nonlocal stopped
            if not data_lines:
                return False
            payload = "\n".join(data_lines)
            data_lines[:] = []
            try:
                obj = json.loads(payload)
            except Exception:
                return False
            items = obj if isinstance(obj, list) else [obj]
            for item in items:
                if not isinstance(item, dict):
                    continue
                messages.append(item)
                if (expect_id is not None and item.get("id") == expect_id
                        and "method" not in item):
                    stopped = True
            return stopped

        while not stopped:
            rem = deadline - time.time()
            if rem <= 0:
                raise MCPTimeout("deadline exceeded")
            self._set_socket_timeout(conn, deadline)
            try:
                line = resp.readline(MAX_BODY_BYTES + 1)
            except (socket.timeout, TimeoutError):
                raise MCPTimeout("deadline exceeded")
            if not line:
                break
            total += len(line)
            if total > MAX_BODY_BYTES or len(line) > MAX_BODY_BYTES:
                raise MCPRemoteError("response body too large")
            text = line.decode("utf-8", "replace").rstrip("\r\n")
            if text == "":
                if _dispatch():
                    break
            elif text.startswith(":"):
                continue
            elif text.startswith("data:"):
                val = text[5:]
                if val.startswith(" "):
                    val = val[1:]
                data_lines.append(val)
            elif text.startswith(("event:", "id:", "retry:")):
                continue
            else:
                # Non-conforming line: keep as data only if it looks like JSON.
                if text.strip().startswith(("{", "[")):
                    data_lines.append(text)
        if not stopped and data_lines:
            _dispatch()
        return messages

    @staticmethod
    def _messages_from_json(raw):
        if not raw:
            return []
        text = raw.decode("utf-8", "replace").strip()
        if not text:
            return []
        try:
            obj = json.loads(text)
        except Exception:
            # tolerate SSE body sent with a wrong content-type
            msgs = []
            data_lines = []
            for line in text.splitlines():
                if line.strip() == "":
                    if data_lines:
                        try:
                            blob = json.loads("\n".join(data_lines))
                            msgs.extend(blob if isinstance(blob, list) else [blob])
                        except Exception:
                            pass
                        data_lines = []
                    continue
                if line.startswith("data:"):
                    val = line[5:]
                    if val.startswith(" "):
                        val = val[1:]
                    data_lines.append(val)
            if data_lines:
                try:
                    blob = json.loads("\n".join(data_lines))
                    msgs.extend(blob if isinstance(blob, list) else [blob])
                except Exception:
                    pass
            if msgs:
                return [m for m in msgs if isinstance(m, dict)]
            raise MCPRemoteError("invalid JSON response from remote MCP server")
        items = obj if isinstance(obj, list) else [obj]
        return [x for x in items if isinstance(x, dict)]

    def _send_once(self, method, body, headers, deadline, expect_id):
        """One HTTP request with SSRF pinning; no redirects. Returns (status, headers, msgs)."""
        self._check_gate()
        host, ips = self._ssrf_guard()
        parts = urlsplit(self.url)
        scheme = (parts.scheme or "").lower()
        port = parts.port or (443 if scheme == "https" else 80)
        target = parts.path or "/"
        if parts.query:
            target += "?" + parts.query
        rem = deadline - time.time()
        if rem <= 0:
            raise MCPTimeout("mcp %s: deadline exceeded" % self.name)
        pinned = False
        if ips:
            gama_ssrf._ssrf_pin_enter(host, ips)
            pinned = True
        conn = None
        try:
            if scheme == "https":
                ctx = ssl.create_default_context()
                conn = http.client.HTTPSConnection(host, port, timeout=max(0.05, rem), context=ctx)
            else:
                conn = http.client.HTTPConnection(host, port, timeout=max(0.05, rem))
            try:
                conn.request(method, target, body=body, headers=headers)
                resp = conn.getresponse()
            except (socket.timeout, TimeoutError):
                raise MCPTimeout("mcp %s: timeout" % self.name)
            except (OSError, http.client.HTTPException) as exc:
                raise MCPDead("mcp %s: http %s" % (self.name, type(exc).__name__))
            status = int(resp.status)
            rheaders = {str(k).lower(): str(v) for k, v in resp.getheaders()}
            sid = rheaders.get("mcp-session-id")
            if sid:
                sid = sid.strip()
                if sid and len(sid) <= 256 and not CTRL_RE.search(sid):
                    self.session_id = sid
            if 300 <= status < 400:
                raise MCPRemoteError(
                    "mcp %s: redirect blocked (HTTP %d)" % (self.name, status))
            ctype = str(rheaders.get("content-type") or "").lower()
            if "text/event-stream" in ctype:
                msgs = self._read_sse_body(resp, conn, deadline, expect_id)
            else:
                raw = self._read_json_body(resp, conn, deadline)
                if 200 <= status < 300:
                    msgs = self._messages_from_json(raw)
                else:
                    msgs = []
            return status, rheaders, msgs
        finally:
            try:
                if conn is not None:
                    conn.close()
            except Exception:
                pass
            if pinned:
                try:
                    gama_ssrf._ssrf_pin_clear()
                except Exception:
                    pass

    def _request(self, payload, timeout, expect_id=None):
        deadline = time.time() + max(0.05, float(timeout))
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        oauth_on = self._oauth_enabled(self.oauth)
        last_status = None
        for attempt in (0, 1):
            rem = deadline - time.time()
            if rem <= 0:
                raise MCPTimeout("mcp %s: timeout" % self.name)
            headers = self._build_headers()
            status, rheaders, msgs = self._send_once(
                "POST", body, headers, deadline, expect_id)
            last_status = status
            if status == 401 and oauth_on and attempt == 0:
                path, store = self._oauth_paths()
                try:
                    gama_mcp_oauth.invalidate(self.name, path=path, store=store)
                except Exception:
                    pass
                continue
            if status == 401:
                raise MCPHttpStatusError(
                    "mcp %s: HTTP 401 unauthorized" % self.name, status=401)
            if status >= 400:
                raise MCPHttpStatusError(
                    "mcp %s: HTTP %d" % (self.name, status), status=status)
            return status, rheaders, msgs
        raise MCPHttpStatusError(
            "mcp %s: HTTP %s" % (self.name, last_status), status=last_status)

    # -------------------------------------------------------------- state/rpc
    def _reset_state_locked(self, clear_session=True):
        try:
            self.protocol_version = None
            self.protocol_requested = None
            self.server_capabilities = {}
            self.server_info = {}
            self.instructions = ""
            self.resources_cache = []
            self.prompts_cache = []
        except Exception:
            pass
        if clear_session:
            self.session_id = ""
        self._initialized = False

    def _add_notifications(self, msgs, server=None):
        if not msgs:
            return
        with self._pending_lock:
            for m in msgs:
                if not isinstance(m, dict):
                    continue
                if "method" in m and (m.get("id") is None):
                    self.notifications.append({
                        "method": m.get("method"),
                        "params": m.get("params"),
                        "ts": time.time(),
                        "server": server or self.name,
                    })
            if len(self.notifications) > MAX_NOTIFICATIONS:
                del self.notifications[:len(self.notifications) - MAX_NOTIFICATIONS]

    def _rpc(self, method, params, timeout=None):
        with self.lock:
            if not self._in_spawn and not self._initialized:
                raise MCPDead("mcp %s: nije povezan" % self.name)
            self._id += 1
            rid = self._id
            payload = {"jsonrpc": "2.0", "id": rid, "method": method,
                       "params": params if params is not None else {}}
            spec_timeout = float(timeout if timeout is not None else self.timeout)
            deadline = time.time() + max(0.1, spec_timeout)
            try:
                try:
                    _st, _hd, msgs = self._request(
                        payload, max(0.05, deadline - time.time()), expect_id=rid)
                except MCPHttpStatusError as exc:
                    if (getattr(exc, "status", None) == 404
                            and method in _SAFE_REINIT_METHODS
                            and not self._in_spawn and self._reinit_depth == 0):
                        self._reinit_depth = 1
                        try:
                            self._reset_state_locked()
                            self._spawn()
                            rem = deadline - time.time()
                            if rem <= 0:
                                raise MCPTimeout("mcp %s: timeout" % self.name)
                            return self._rpc(method, params, timeout=rem)
                        finally:
                            self._reinit_depth = 0
                    if getattr(exc, "status", None) == 404:
                        # stale session: allow next call to lazily reconnect
                        self._initialized = False
                        self.session_id = ""
                    raise
            except MCPTimeout:
                raise
            except MCPDead:
                raise
            msgs = msgs or []
            self._add_notifications(msgs, self.name)
            for m in msgs:
                if not isinstance(m, dict):
                    continue
                if "method" in m and m.get("id") is None:
                    continue
                if m.get("id") == rid and not isinstance(m.get("id"), bool):
                    return m
            raise MCPDead("mcp %s: no response for id %s" % (self.name, rid))

    def _notify(self, method, params=None):
        try:
            with self.lock:
                if not self._in_spawn and not self._initialized:
                    return
                payload = {"jsonrpc": "2.0", "method": method, "params": params or {}}
                _st, _hd, msgs = self._request(payload, self.timeout, expect_id=None)
                self._add_notifications(msgs or [], self.name)
        except Exception:
            pass

    def _spawn(self):
        with self.lock:
            self._check_gate()
            if self._killed:
                raise MCPDead("mcp %s: zaustavljen" % self.name)
            if self._initialized:
                return True
            self._reset_state_locked()
            self._in_spawn = True
            try:
                init_out = None
                init_err = None
                for ver in _protocol_versions():
                    r = self._rpc("initialize", {
                        "protocolVersion": ver,
                        "capabilities": {},
                        "clientInfo": {"name": "gamacode", "version": "2.2.0"},
                    }, timeout=self.timeout)
                    out = self._rpc_result(r)
                    if out.get("ok"):
                        init_out = out
                        self.protocol_requested = ver
                        break
                    init_err = out
                    emsg = str(out.get("err") or "").lower()
                    ecode = (out.get("error") or {}).get("code") if isinstance(
                        out.get("error"), dict) else None
                    if ecode == -32602 or "protocol" in emsg or "version" in emsg:
                        continue
                    break
                if not init_out:
                    e = init_err or {}
                    ed = e.get("error") if isinstance(e.get("error"), dict) else {}
                    raise MCPRemoteError(str(e.get("err") or "initialize failed")[:240],
                                         code=ed.get("code"), data=ed.get("data"))
                ires = init_out.get("result") if isinstance(init_out.get("result"), dict) else {}
                self.protocol_version = str(
                    ires.get("protocolVersion") or self.protocol_requested or "2024-11-05")
                self.server_capabilities = (
                    ires.get("capabilities") if isinstance(ires.get("capabilities"), dict) else {})
                self.server_info = (
                    ires.get("serverInfo") if isinstance(ires.get("serverInfo"), dict) else {})
                self.instructions = str(ires.get("instructions") or "")
                self._notify("notifications/initialized")
                caps = self.server_capabilities
                if (not caps) or ("tools" in caps):
                    tr = self._rpc_result(self._rpc("tools/list", {}, timeout=self.timeout))
                    if tr.get("ok"):
                        tres = tr.get("result") if isinstance(tr.get("result"), dict) else {}
                        self.tools = tres.get("tools") or []
                    else:
                        self.tools = []
                else:
                    self.tools = []
                self.by_name = {t.get("name"): t for t in self.tools if isinstance(t, dict)}
                if "resources" in caps:
                    try:
                        rr = self._rpc_result(self._rpc(
                            "resources/list", {}, timeout=min(self.timeout, 8)))
                        if rr.get("ok"):
                            self.resources_cache = (
                                (rr.get("result") or {}).get("resources") or [])
                    except Exception:
                        pass
                if "prompts" in caps:
                    try:
                        pr = self._rpc_result(self._rpc(
                            "prompts/list", {}, timeout=min(self.timeout, 8)))
                        if pr.get("ok"):
                            self.prompts_cache = (
                                (pr.get("result") or {}).get("prompts") or [])
                    except Exception:
                        pass
                self.cached_tools = False
                self.offline = False
                self._initialized = True
            except Exception:
                self._reset_state_locked()
                raise
            finally:
                self._in_spawn = False
            return True

    # --------------------------------------------------------------- teardown
    def _send_delete(self):
        sid = self.session_id
        if not sid:
            return
        deadline = time.time() + DELETE_TIMEOUT
        try:
            headers = self._build_headers()
            headers.pop("Content-Type", None)
            headers["Mcp-Session-Id"] = sid
            self._send_once("DELETE", None, headers, deadline, None)
        except Exception:
            pass

    def _teardown_locked(self):
        try:
            self._send_delete()
        except Exception:
            pass
        self._initialized = False
        self.session_id = ""
        self._reset_state_locked(clear_session=True)
        self.proc = None

    def call(self, tool, args, timeout=180):
        """Call a tool. Lazy reconnect only; never retries mutating call after timeout/5xx."""
        try:
            budget = max(0.5, float(timeout or 180))
        except Exception:
            budget = 180.0
        start = time.time()
        try:
            with self.lock:
                self._spawn()
            r = self._rpc("tools/call", {"name": tool, "arguments": args or {}},
                          timeout=budget)
            out = self._rpc_result(r)
            if not out.get("ok"):
                return {"ok": False, "err": str(out.get("err") or "rpc error")[:200],
                        "tool": tool, "backend": self.name, "error": out.get("error"),
                        "kind": out.get("kind"), "timeout": out.get("kind") == "timeout"}
            return self._parse_result(r)
        except MCPTimeout as exc:
            return {"ok": False, "err": str(exc)[:200], "tool": tool,
                    "backend": self.name, "kind": "timeout", "timeout": True}
        except (MCPDead, MCPRemoteError, OSError, ValueError, RuntimeError) as exc:
            return {"ok": False, "err": str(exc)[:200], "tool": tool,
                    "backend": self.name,
                    "kind": "dead" if isinstance(exc, MCPDead) else "error",
                    "timeout": False, "ms": int((time.time() - start) * 1000)}

    # --------------------------------------------------------- status/health
    def ping(self, timeout=None):
        _to = float(timeout if timeout is not None else self.ping_timeout)
        with self.lock:
            for _attempt in (0, 1):
                try:
                    self._spawn()
                    self._rpc("ping", {}, timeout=_to)
                    self._last_ping, self._last_ping_ok = time.time(), True
                    return True
                except Exception:
                    self._teardown_locked()
            self._last_ping, self._last_ping_ok = time.time(), False
            return False

    def alive(self, deep=True, ttl=None):
        got = self.lock.acquire(timeout=0.05)
        try:
            if not got:
                return True
            if not self._initialized:
                return False
            if not deep:
                return True
            _ttl = float(ttl if ttl is not None else os.environ.get(
                "GAMA_MCP_STATUS_TTL", "30") or 30)
            if self._last_ping and (time.time() - self._last_ping) < _ttl:
                return self._last_ping_ok
            try:
                self._spawn()
                self._rpc("ping", {}, timeout=self.ping_timeout)
                self._last_ping, self._last_ping_ok = time.time(), True
                return True
            except Exception:
                self._teardown_locked()
                try:
                    self._spawn()
                    self._rpc("ping", {}, timeout=self.ping_timeout)
                    self._last_ping, self._last_ping_ok = time.time(), True
                    return True
                except Exception:
                    self._last_ping, self._last_ping_ok = time.time(), False
                    return False
        finally:
            if got:
                self.lock.release()

    def info(self):
        out = super().info()
        out["transport"] = self.transport
        return out

    def restart(self):
        with self.lock:
            self._killed = False
            self._last_ping, self._last_ping_ok = 0.0, False
            self._teardown_locked()
            try:
                self._spawn()
                self._last_ping, self._last_ping_ok = time.time(), True
                return True
            except Exception:
                self._last_ping, self._last_ping_ok = time.time(), False
                return False
