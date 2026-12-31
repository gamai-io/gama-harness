#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_mcp_stdio.py — GAMA MCP stdio client (GAMA_MCP_STDIO_V2).

Connects the harness to MULTIPLE MCP servers (stdio JSON-RPC) and merges their tools.
Allows GAMACODE itself to have ALL MCP tools + memory, without opencode.

MCP_TIMEOUT_V2 (2026-10-22):
  * readline() NEVER blocks indefinitely anymore: a reader thread pushes lines into a queue,
    and the call waits on queue.get(timeout=deadline).
  * On timeout/EOF/safe crash the ENTIRE process group is killed
    (start_new_session=True + os.killpg) and EXACTLY ONE retry is performed.
  * A single server's error restarts ONLY that server (MCPManager.restart(name)).
  * status().alive = process is alive AND responds to ping; hung -> respawn.
"""
import os
import json
import time
import hashlib
import signal
import queue
import shlex
import threading
import subprocess
from concurrent.futures import ThreadPoolExecutor


class MCPError(RuntimeError):
    pass


class MCPTimeout(MCPError):
    pass


class MCPDead(MCPError):
    pass


class MCPRemoteError(MCPError):
    def __init__(self, message="", code=None, data=None):
        super().__init__(message)
        self.code = code
        self.data = data


# MCP_V2_NEGOTIATION_V1: client offers a supported version list; legacy servers can answer 2024-11-05.
MCP_PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_TOOL_CACHE_LOCK = threading.RLock()
_MCP_SAFE_ENV = {
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TMP", "TEMP",
    "PYTHONIOENCODING", "SYSTEMROOT", "COMSPEC", "PATHEXT", "WINDIR", "APPDATA", "LOCALAPPDATA",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy",
    "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE",
    "NODE_EXTRA_CA_CERTS", "UV_CACHE_DIR", "UV_OFFLINE",
}


def _safe_env_map(env):
    out = {}
    for k, v in (env or {}).items():
        ks = str(k)
        if (ks in _MCP_SAFE_ENV or ks.startswith(("npm_config_", "XDG_", "NPM_CONFIG_"))
                or ks.endswith(("_PROXY", "_proxy"))):
            out[ks] = v
    return out


def _protocol_versions():
    env = str(os.environ.get("GAMA_MCP_PROTOCOL_VERSION") or "").strip()
    if env:
        return tuple([env] + [v for v in MCP_PROTOCOL_VERSIONS if v != env])
    return MCP_PROTOCOL_VERSIONS


def _spec_key(name, command, env=None):
    raw = json.dumps([str(name), command, env or {}], sort_keys=True, default=str)
    return str(name) + "|" + hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:16]


def _retry_cap():
    try:
        return max(1.0, float(os.environ.get("GAMA_MCP_RETRY_CAP", "4") or 4))
    except Exception:
        return 10.0


class MCPStdio:
    def __init__(self, name, command, env=None, timeout=40, ping_timeout=None):
        self.name = name
        self.command = command
        self.env = env or {}
        self.timeout = timeout
        self.ping_timeout = float(ping_timeout or os.environ.get("GAMA_MCP_PING_TIMEOUT", "3") or 4)
        self.proc = None
        self.lock = threading.RLock()
        self._id = 0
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
        self._q = None
        self._pending = {}
        self._pending_lock = threading.RLock()
        self.notifications = []   # server->client notifications (max 200)
        self._write_lock = threading.RLock()
        self._reader = None
        self._last_ping = 0.0
        self._last_ping_ok = False
        self._killed = False      # manager.stop() -> bg respawn se ne smije desiti

    # ------------------------------------------------------------------ proc
    def _teardown_locked(self):
        """Kill the entire process group and clean up handles/queue. No raise."""
        p = self.proc
        self.proc = None
        self._q = None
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
        try:
            with self._pending_lock:
                for _wq in list(self._pending.values()):
                    try:
                        _wq.put(None)
                    except Exception:
                        pass
                self._pending.clear()
        except Exception:
            pass
        if p is None:
            return
        try:
            if p.poll() is None:
                if os.name == "posix":
                    try:
                        os.killpg(os.getpgid(p.pid), signal.SIGKILL)
                    except Exception:
                        try:
                            p.kill()
                        except Exception:
                            pass
                else:
                    try:
                        p.kill()
                    except Exception:
                        pass
        except Exception:
            pass
        try:
            p.wait(timeout=2)
        except Exception:
            pass
        for _f in ("stdin", "stdout", "stderr"):
            try:
                _h = getattr(p, _f, None)
                if _h:
                    _h.close()
            except Exception:
                pass

    def drain_notifications(self):
        """Return and clear collected MCP notifications (thread-safe)."""
        with self._pending_lock:
            out = list(self.notifications)
            self.notifications.clear()
        return out

    def _read_loop(self, q, stream):
        """Reader thread: route JSON-RPC responses by id to per-call queues (multiplexed)."""
        try:
            while True:
                line = stream.readline(4 * 1024 * 1024)
                if not line:
                    break
                if not line.endswith("\n") and len(line) >= 4 * 1024 * 1024:
                    # discard the rest of an oversized line; it is not valid JSON anyway
                    while True:
                        _rest = stream.readline(1024 * 1024)
                        if not _rest or _rest.endswith("\n"):
                            break
                    continue
                _routed = False
                try:
                    _d = json.loads(line)
                    if isinstance(_d, dict) and "method" in _d:
                        if _d.get("id") is not None:
                            # SERVER_REQUEST_V1: server->client JSON-RPC request (ping/roots/etc)
                            try:
                                if str(_d.get("method") or "").lower() in ("ping", "health"):
                                    _resp = {"jsonrpc": "2.0", "id": _d.get("id"), "result": {}}
                                else:
                                    _resp = {"jsonrpc": "2.0", "id": _d.get("id"),
                                             "error": {"code": -32601, "message": "Method not found"}}
                                self._write_locked(_resp)
                            except Exception:
                                pass
                            _routed = True
                        else:
                            with self._pending_lock:
                                self.notifications.append({"method": _d.get("method"), "params": _d.get("params"),
                                                           "ts": time.time(), "server": self.name})
                                if len(self.notifications) > 200:
                                    del self.notifications[:len(self.notifications) - 200]
                    elif isinstance(_d, dict) and _d.get("id") is not None:
                        with self._pending_lock:
                            _wq = self._pending.get(_d.get("id"))
                        if _wq is not None:
                            _wq.put(line)
                            _routed = True
                except Exception:
                    pass
                if not _routed:
                    # notifications/progress/unmatched lines: keep legacy queue only when no waiters
                    pass
        except Exception:
            pass
        finally:
            try:
                q.put(None)
            except Exception:
                pass
            try:
                with self._pending_lock:
                    for _wq in list(self._pending.values()):
                        try:
                            _wq.put(None)
                        except Exception:
                            pass
            except Exception:
                pass

    def _spawn(self):
        """Start the process (if already alive, return True). Called under self.lock."""
        if self._killed:
            raise MCPDead("mcp %s: zaustavljen" % self.name)
        if self.proc and self.proc.poll() is None and self._q is not None:
            return True
        self._teardown_locked()
        env = _safe_env_map(os.environ)
        env.update(self.env or {})
        _kw = {}
        if os.name == "posix":
            _kw["start_new_session"] = True   # cijela grupa -> killpg ubija i djecu (node/python)
        self.proc = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, bufsize=1, env=env, **_kw)
        self._q = queue.Queue()
        with self._pending_lock:
            self._pending = {}
        self._reader = threading.Thread(target=self._read_loop, args=(self._q, self.proc.stdout),
                                        name="mcp-read-%s" % self.name, daemon=True)
        self._reader.start()
        try:
            _init_out = None
            _init_err = None
            for _ver in _protocol_versions():
                _r = self._rpc("initialize", {"protocolVersion": _ver, "capabilities": {},
                                              "clientInfo": {"name": "gamacode", "version": "2.2.0"}})
                _out = self._rpc_result(_r)
                if _out.get("ok"):
                    _init_out = _out
                    self.protocol_requested = _ver
                    break
                _init_err = _out
                _emsg = str(_out.get("err") or "").lower()
                _ecode = (_out.get("error") or {}).get("code") if isinstance(_out.get("error"), dict) else None
                if _ecode == -32602 or "protocol" in _emsg or "version" in _emsg:
                    continue
                break
            if not _init_out:
                _e = _init_err or {}
                _ed = _e.get("error") if isinstance(_e.get("error"), dict) else {}
                raise MCPRemoteError(str(_e.get("err") or "initialize failed")[:240],
                                     code=_ed.get("code"), data=_ed.get("data"))
            _ires = _init_out.get("result") if isinstance(_init_out.get("result"), dict) else {}
            self.protocol_version = str(_ires.get("protocolVersion") or self.protocol_requested or "2024-11-05")
            self.server_capabilities = _ires.get("capabilities") if isinstance(_ires.get("capabilities"), dict) else {}
            self.server_info = _ires.get("serverInfo") if isinstance(_ires.get("serverInfo"), dict) else {}
            self.instructions = str(_ires.get("instructions") or "")
            self._notify("notifications/initialized")
            _caps = self.server_capabilities
            if (not _caps) or ("tools" in _caps):
                _tr = self._rpc_result(self._rpc("tools/list", {}))
                if _tr.get("ok"):
                    _tres = _tr.get("result") if isinstance(_tr.get("result"), dict) else {}
                    self.tools = _tres.get("tools") or []
                else:
                    self.tools = []
            else:
                self.tools = []
            self.by_name = {t.get("name"): t for t in self.tools if isinstance(t, dict)}
            # best-effort discovery when the server advertises resources/prompts
            if "resources" in _caps:
                try:
                    _rr = self._mcp_req("resources/list", {}, timeout=min(self.timeout, 8))
                    if _rr.get("ok"):
                        self.resources_cache = ((_rr.get("result") or {}).get("resources") or [])
                except Exception:
                    pass
            if "prompts" in _caps:
                try:
                    _pr = self._mcp_req("prompts/list", {}, timeout=min(self.timeout, 8))
                    if _pr.get("ok"):
                        self.prompts_cache = ((_pr.get("result") or {}).get("prompts") or [])
                except Exception:
                    pass
            self.cached_tools = False
            self.offline = False
        except Exception:
            self._teardown_locked()
            raise
        return True

    # ------------------------------------------------------------------- rpc
    def _write_locked(self, payload):
        with self._write_lock:
            if not self.proc or self.proc.stdin is None:
                raise MCPDead("mcp %s: nema stdin" % self.name)
            try:
                self.proc.stdin.write(json.dumps(payload) + "\n")
                self.proc.stdin.flush()
            except (BrokenPipeError, ValueError, OSError) as e:
                raise MCPDead("mcp %s: write %s" % (self.name, type(e).__name__))

    def _rpc(self, method, params, timeout=None):
        """Multiplexed JSON-RPC call: each id has its own queue; lock only around id/write."""
        if not self.proc or self._q is None:
            raise MCPDead("mcp %s: proces nije pokrenut" % self.name)
        with self._write_lock:
            self._id += 1
            rid = self._id
        _wq = queue.Queue()
        with self._pending_lock:
            self._pending[rid] = _wq
        try:
            self._write_locked({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
            _to = float(timeout if timeout is not None else self.timeout)
            end = time.time() + max(0.1, _to)
            while True:
                rem = end - time.time()
                if rem <= 0:
                    raise MCPTimeout("mcp %s: %s timeout" % (self.name, method))
                try:
                    line = _wq.get(timeout=rem)
                except queue.Empty:
                    raise MCPTimeout("mcp %s: %s timeout" % (self.name, method))
                if line is None:
                    raise MCPDead("mcp %s: EOF" % self.name)
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                if isinstance(d, dict) and d.get("id") == rid:
                    return d
        finally:
            with self._pending_lock:
                self._pending.pop(rid, None)

    def _notify(self, method, params=None):
        try:
            self._write_locked({"jsonrpc": "2.0", "method": method, "params": params or {}})
        except Exception:
            pass

    # ------------------------------------------------------------------ call
    @staticmethod
    def _parse_result(r):
        res = r.get("result") if isinstance(r.get("result"), dict) else {}
        txt = ""
        for c in (res.get("content") or []):
            if isinstance(c, dict) and c.get("type") == "text":
                txt += c.get("text") or ""
        try:
            d = json.loads(txt)
            if isinstance(d, dict):
                try:
                    _st = int(d.get("status") or 0)
                except Exception:
                    _st = 0
                _bad = (bool(res.get("isError")) or _st >= 400
                        or bool(d.get("detail")) or bool(d.get("error")))
                _ok = d.get("ok", None)
                d["ok"] = (not _bad) if _ok is None else (bool(_ok) and not _bad)
                return d
        except Exception:
            pass
        return {"ok": not res.get("isError"), "text": txt[:6000]}

    def _bg_respawn(self):
        """After a failed call, bring the server back to life in the background (don't block the call)."""
        if not self.lock.acquire(timeout=5.0):
            return
        try:
            if self._killed:
                return
            if self.proc and self.proc.poll() is None:
                return
            self._spawn()
        except Exception:
            pass
        finally:
            self.lock.release()

    @staticmethod
    def _rpc_result(r):
        """Central JSON-RPC envelope parser: always {ok, result, error, err, kind}."""
        if not isinstance(r, dict):
            return {"ok": False, "result": {}, "error": {"code": None, "message": "invalid response"},
                    "err": "invalid response", "kind": "rpc_error"}
        if r.get("error") is not None:
            _e = r.get("error")
            if isinstance(_e, dict):
                _err = {"code": _e.get("code"), "message": str(_e.get("message") or "")[:400]}
                if "data" in _e:
                    _err["data"] = _e.get("data")
            else:
                _err = {"code": None, "message": str(_e)[:400]}
            _kind = "unsupported" if _err.get("code") == -32601 else (
                "invalid_params" if _err.get("code") == -32602 else "rpc_error")
            return {"ok": False, "result": {}, "error": _err,
                    "err": _err.get("message") or "rpc error", "kind": _kind}
        _res = r.get("result")
        if _res is None:
            _res = {}
        return {"ok": True, "result": _res, "error": None, "err": "", "kind": "ok"}

    @staticmethod
    def _method_cap(method):
        _m = str(method or "")
        if _m.startswith("resources/"):
            return "resources"
        if _m.startswith("prompts/"):
            return "prompts"
        if _m.startswith("tools/"):
            return "tools"
        return None

    def supports(self, cap):
        """True/False when server advertised capabilities; None for legacy unknown ({})."""
        _c = self.server_capabilities if isinstance(self.server_capabilities, dict) else {}
        if not _c:
            return None
        return cap in _c

    def info(self):
        return {"protocol_version": self.protocol_version,
                "protocol_requested": self.protocol_requested,
                "capabilities": sorted((self.server_capabilities or {}).keys()),
                "server_info": dict(self.server_info or {}),
                "instructions_chars": len(self.instructions or ""),
                "cached_tools": bool(self.cached_tools),
                "offline": bool(self.offline)}

    def _mcp_req(self, method, params=None, timeout=None):
        _cap = self._method_cap(method)
        try:
            with self.lock:
                self._spawn()
                if _cap:
                    _sup = self.supports(_cap)
                    if _sup is False:
                        return {"ok": False, "result": {},
                                "error": {"code": None, "message": "server does not advertise %s capability" % _cap},
                                "err": "unsupported capability: %s" % _cap, "kind": "unsupported"}
            r = self._rpc(method, params or {}, timeout=timeout if timeout is not None else self.timeout)
            return self._rpc_result(r)
        except MCPTimeout as e:
            return {"ok": False, "result": {}, "error": {"code": None, "message": str(e)[:200]},
                    "err": str(e)[:200], "kind": "timeout"}
        except MCPDead as e:
            return {"ok": False, "result": {}, "error": {"code": None, "message": str(e)[:200]},
                    "err": str(e)[:200], "kind": "dead"}
        except Exception as e:
            return {"ok": False, "result": {}, "error": {"code": None, "message": str(e)[:200]},
                    "err": str(e)[:200], "kind": "error"}

    def resources_list(self, timeout=None):
        out = self._mcp_req("resources/list", {}, timeout)
        if out.get("ok") and isinstance(out.get("result"), dict):
            self.resources_cache = out["result"].get("resources") or []
        return out

    def prompts_list(self, timeout=None):
        out = self._mcp_req("prompts/list", {}, timeout)
        if out.get("ok") and isinstance(out.get("result"), dict):
            self.prompts_cache = out["result"].get("prompts") or []
        return out

    def resource_read(self, uri, timeout=None):
        return self._mcp_req("resources/read", {"uri": str(uri or "")}, timeout)

    def prompt_get(self, name, args=None, timeout=None):
        return self._mcp_req("prompts/get", {"name": str(name or ""), "arguments": args or {}}, timeout)

    def call(self, tool, args, timeout=180):
        """Call a tool. On timeout/EOF: killpg the entire group + EXACTLY ONE retry.

        The first attempt gets the full `timeout`; the retry gets the full timeout if the first failed quickly
        (crash/EOF), otherwise a short cap (GAMA_MCP_RETRY_CAP, default 4s) so a hung server
        doesn't double the wait. Total <= timeout + cap.
        """
        try:
            budget = float(timeout or 180)
        except Exception:
            budget = 180.0
        budget = max(0.5, budget)
        start = time.time()
        attempt = 0
        last = None
        # NO_MUTATING_RETRY_V1: a timed-out tools/call may already have side effects -> never auto-retry it
        _max_attempts = 1
        while attempt < _max_attempts:
            attempt += 1
            if attempt == 1:
                step_to = budget
            else:
                _fast = (time.time() - start) < max(0.5, 0.2 * budget)
                step_to = budget if _fast else min(budget, _retry_cap())
            try:
                with self.lock:
                    self._spawn()
                r = self._rpc("tools/call", {"name": tool, "arguments": args or {}}, timeout=step_to)
                _out = self._rpc_result(r)
                if not _out.get("ok"):
                    _err = _out.get("err") or "rpc error"
                    return {"ok": False, "err": str(_err)[:200], "tool": tool,
                            "backend": self.name, "error": _out.get("error"),
                            "kind": _out.get("kind"), "timeout": _out.get("kind") == "timeout"}
                return self._parse_result(r)
            except (MCPTimeout, MCPDead, OSError, ValueError, RuntimeError) as e:
                last = e
                with self.lock:
                    self._teardown_locked()      # killpg cijele grupe (i djeca)
                if attempt >= 2:
                    break
        err = last or MCPTimeout("mcp %s: nepoznata greska" % self.name)
        if not self._killed:
            try:
                threading.Thread(target=self._bg_respawn, name="mcp-respawn-%s" % self.name,
                                 daemon=True).start()
            except Exception:
                pass
        return {"ok": False, "err": str(err)[:200], "tool": tool,
                "backend": self.name, "timeout": isinstance(err, MCPTimeout)}

    # ------------------------------------------------------------------ ping
    def ping(self, timeout=None):
        """Pravi MCP ping; na neuspjeh respawn + jedan pokusaj."""
        _to = float(timeout if timeout is not None else self.ping_timeout)
        with self.lock:
            for attempt in (0, 1):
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
            if not self.proc or self.proc.poll() is not None:
                return False
            if not deep:
                return True
            _ttl = float(ttl if ttl is not None else os.environ.get("GAMA_MCP_STATUS_TTL", "30") or 30)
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


def _shared_mcp_path(rel, legacy):
    """ROOTLESS_SHARED_V1: under GAMA_SHARED_ROOT use copied MCP scripts (gama doesn't read ~)."""
    sr = str(os.environ.get("GAMA_SHARED_ROOT") or "").strip()
    if sr:
        cand = os.path.join(sr, rel)
        if os.path.exists(cand):
            return cand
    return legacy


def _registry_path():
    try:
        envp = str(os.environ.get("GAMA_MCP_SERVERS_PATH") or "").strip()
        if envp:
            return os.path.expanduser(envp)
        if os.environ.get("GAMA_DATA_DIR"):
            return os.path.join(os.path.abspath(os.path.expanduser(os.environ["GAMA_DATA_DIR"])), "mcp_servers.json")
        wd = os.path.expanduser(os.environ.get("GAMA_HARNESS_WORKDIR") or "~/.gamacode")
        return os.path.join(wd, "mcp_servers.json")
    except Exception:
        return ""


def _registry_entries():
    """Read native MCP registry (servers/mcpServers/mcp) + opt-in Claude/Codex/OpenCode compat."""
    entries = {}
    native_bad = False
    try:
        path = _registry_path()
        if path and os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    doc = json.load(fh)
                if not isinstance(doc, dict):
                    native_bad = True
                else:
                    for k in ("servers", "mcpServers", "mcp"):
                        if isinstance(doc.get(k), dict):
                            entries = {str(n): e for n, e in doc[k].items() if isinstance(e, dict)}
                            break
            except Exception:
                native_bad = True
                entries = {}
    except Exception:
        entries = {}
    if not native_bad:
        try:
            import gama_mcp_compat as _mc
            if _mc.ecosystem_enabled():
                for name, ent in _mc.runtime_entries().items():
                    if name not in entries:  # native registry wins on conflicts
                        entries[name] = ent
        except Exception:
            pass
    return entries


def remote_servers():
    """Enabled remote registry entries (streamable-http/sse); empty if disabled."""
    out = {}
    for name, ent in _registry_entries().items():
        try:
            if not bool(ent.get("enabled", True)):
                continue
            typ = str(ent.get("type") or "").strip().lower()
            if typ not in ("remote", "http", "https", "sse", "streamable-http", "streamable_http"):
                continue
            if not ent.get("url"):
                continue
            out[name] = dict(ent)
        except Exception:
            continue
    return out


def default_servers():
    """Public release: no hardcoded internal MCP servers or credentials.
    Users can register optional servers via GAMA_EXTRA_MCP JSON or the native registry
    (enabled local entries; GAMA_EXTRA_MCP wins on name conflicts)."""
    srv = {}
    try:
        import json as _json
        extra = os.environ.get("GAMA_EXTRA_MCP") or ""
        if extra and extra.strip().startswith("["):
            for it in _json.loads(extra):
                nm = it.get("name"); cmd = it.get("command")
                if nm and cmd:
                    srv[nm] = (cmd, it.get("environment") or {})
    except Exception:
        pass
    try:
        for nm, ent in _registry_entries().items():
            if nm in srv or not bool(ent.get("enabled", True)):
                continue
            typ = str(ent.get("type") or "local").strip().lower()
            if typ not in ("", "local", "stdio"):
                continue
            cmd = ent.get("command")
            if isinstance(cmd, str) and cmd.strip():
                cmd = shlex.split(cmd)
            if isinstance(cmd, (list, tuple)) and cmd:
                srv[nm] = ([str(x) for x in cmd], ent.get("environment") or ent.get("env") or {})
    except Exception:
        pass
    return srv


def _remote_cache_key(entry):
    try:
        return "remote|%s|%s" % (str(entry.get("url") or ""), str(entry.get("transport") or "streamable-http"))
    except Exception:
        return "remote|?"


def _make_remote_client(name, entry, registry_path=None):
    import gama_mcp_remote as _mr
    _typ = str((entry or {}).get("type") or "").strip().lower()
    _tr = (entry or {}).get("transport")
    if _tr is None and _typ == "sse":
        _tr = "sse"
    return _mr.MCPHttp(
        name, (entry or {}).get("url"),
        transport=_tr or "streamable-http",
        headers=(entry or {}).get("headers") or {},
        oauth=(entry or {}).get("oauth"),
        timeout=float(os.environ.get("GAMA_MCP_REMOTE_TIMEOUT", "40") or 40),
        oauth_path=registry_path or _registry_path(),
    )


class MCPManager:
    def __init__(self, servers=None):
        self.servers = {}
        self.tool_map = {}   # tool -> server name
        self._spec = {}
        self._remote_spec = {}
        self._given = servers
        self.started = False
        self.lock = threading.Lock()
        self._stopped = False
        self.procs = []

    def drain_notifications(self):
        """Collect and clear notifications from all servers."""
        out = []
        for _c in list(self.servers.values()):
            try:
                out.extend(_c.drain_notifications())
            except Exception:
                pass
        return out

    def _servers(self):
        return self._given if self._given is not None else default_servers()

    def _remote_entries(self):
        if self._given is not None:
            return {}
        try:
            return remote_servers()
        except Exception:
            return {}

    def _register(self, name, c):
        self.servers[name] = c
        if c.proc is not None:
            self.procs.append(c.proc)
        for t in c.tools:
            tn = t.get("name")
            if tn and tn not in self.tool_map:
                self.tool_map[tn] = name

    def _unregister(self, name):
        self.servers.pop(name, None)
        for _tn, _srv in list(self.tool_map.items()):
            if _srv == name:
                self.tool_map.pop(_tn, None)

    @staticmethod
    def _tool_cache_path():
        p = str(os.environ.get("GAMA_MCP_TOOL_CACHE") or "").strip()
        if p:
            return p
        base = str(os.environ.get("GAMA_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".gamacode"))
        return os.path.join(base, "mcp_stdio_tools.json")

    @classmethod
    def _tool_cache_load(cls):
        try:
            with open(cls._tool_cache_path(), "r", encoding="utf-8", errors="replace") as _f:
                _d = json.load(_f)
            return _d if isinstance(_d, dict) else {}
        except Exception:
            return {}

    @classmethod
    def _tool_cache_put(cls, name, tools, command=None, env=None):
        try:
            _path = cls._tool_cache_path()
            _dir = os.path.dirname(_path) or "."
            os.makedirs(_dir, exist_ok=True)
            _clean = []
            for _t in (tools or []):
                if isinstance(_t, dict) and _t.get("name"):
                    _clean.append({"name": _t.get("name"),
                                   "description": str(_t.get("description") or "")[:1000],
                                   "inputSchema": _t.get("inputSchema") if isinstance(_t.get("inputSchema"), dict)
                                   else {"type": "object", "properties": {}}})
            _key = _spec_key(name, command, env) if command is not None else str(name)
            with _TOOL_CACHE_LOCK:
                _d = cls._tool_cache_load()
                _ex = _d.get(_key)
                if isinstance(_ex, dict) and _ex.get("tools") == _clean:
                    return True
                _d[_key] = {"name": str(name), "tools": _clean, "ts": time.time()}
                if len(_d) > 100:
                    _ord = sorted(_d.items(), key=lambda kv: float((kv[1] or {}).get("ts") or 0))
                    for _k, _v in _ord[:max(0, len(_d) - 100)]:
                        _d.pop(_k, None)
                _tmp = _path + ".tmp.%d" % os.getpid()
                _fd = os.open(_tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(_fd, "w", encoding="utf-8") as _f:
                    json.dump(_d, _f, ensure_ascii=False)
                os.replace(_tmp, _path)
            return True
        except Exception:
            return False

    @classmethod
    def _tool_cache_for(cls, name, command=None, env=None):
        _key = _spec_key(name, command, env) if command is not None else str(name)
        _ent = cls._tool_cache_load().get(_key)
        _tools = (_ent or {}).get("tools") if isinstance(_ent, dict) else []
        return list(_tools) if isinstance(_tools, list) else []

    def start(self, blocking=False):
        with self.lock:
            if self._stopped:
                return self
            if self.started and self.servers:
                return self
            self.started = True

        def _one(name, cmd, env):
            try:
                if self._stopped:               # MCP_STOP_V1
                    return
                c = MCPStdio(name, cmd, env)
                try:
                    c._spawn()
                except Exception:
                    # MCP_OFFLINE_CACHE_V1: keep saved tool catalog when a server is down;
                    # call() reconnects lazily on the next invocation.
                    _cached = self._tool_cache_for(name, cmd, env)
                    if not _cached:
                        raise
                    c.tools = _cached
                    c.by_name = {t.get("name"): t for t in c.tools if isinstance(t, dict)}
                    c.cached_tools = True
                    c.offline = True
                if not c.cached_tools:
                    self._tool_cache_put(name, c.tools, cmd, env)
                with self.lock:
                    if self._stopped:           # MCP_STOP_V1: stop() was called in the meantime
                        try:
                            c._teardown_locked()
                        except Exception:
                            pass
                        return
                    self._spec[name] = (cmd, env)
                    self._register(name, c)
            except Exception:
                pass

        def _one_remote(name, entry):
            try:
                if self._stopped:               # MCP_STOP_V1
                    return
                c = _make_remote_client(name, entry)
                _ck = _remote_cache_key(entry)
                try:
                    c._spawn()
                except Exception:
                    _cached = self._tool_cache_for(name, _ck, {})
                    if not _cached:
                        raise
                    c.tools = _cached
                    c.by_name = {t.get("name"): t for t in c.tools if isinstance(t, dict)}
                    c.cached_tools = True
                    c.offline = True
                if not c.cached_tools:
                    self._tool_cache_put(name, c.tools, _ck, {})
                with self.lock:
                    if self._stopped:           # MCP_STOP_V1
                        try:
                            c._teardown_locked()
                        except Exception:
                            pass
                        return
                    self._remote_spec[name] = dict(entry)
                    self._register(name, c)
            except Exception:
                pass

        # MCP_PARALLEL_V1 (B7 2026-10-10): uvijek PARALELNO (spawn+initialize po serveru u svojoj niti);
        _threads = []
        for name, (cmd, env) in self._servers().items():
            _t = threading.Thread(target=_one, args=(name, cmd, env), daemon=True)
            _t.start(); _threads.append(_t)
        for name, entry in self._remote_entries().items():
            _t = threading.Thread(target=_one_remote, args=(name, entry), daemon=True)
            _t.start(); _threads.append(_t)
        if blocking:
            for _t in _threads:
                _t.join()
        return self

    def restart(self, name):
        """Restart ONLY one server (others untouched)."""
        name = str(name or "")
        with self.lock:
            if self._stopped or not name:
                return False
            c = self.servers.get(name)
            rem = self._remote_spec.get(name)
            spec = self._spec.get(name)
            if rem is None and spec is None and c is not None:
                spec = (c.command, c.env)
            if rem is None and spec is None:
                return False
            self._unregister(name)
        try:
            if c is not None:
                c._teardown_locked()
            if rem is not None:
                nc = _make_remote_client(name, rem)
                _ck = _remote_cache_key(rem)
                nc._spawn()
                self._tool_cache_put(name, nc.tools, _ck, {})
                with self.lock:
                    if self._stopped:
                        nc._teardown_locked()
                        return False
                    self._remote_spec[name] = rem
                    self._register(name, nc)
                return True
            nc = MCPStdio(name, spec[0], spec[1])
            nc._spawn()
            self._tool_cache_put(name, nc.tools, spec[0], spec[1])
            with self.lock:
                if self._stopped:
                    nc._teardown_locked()
                    return False
                self._spec[name] = spec
                self._register(name, nc)
            return True
        except Exception:
            return False

    def disconnect(self, name):
        """OPENCODE_API_V1: disconnect one server (kill client) while keeping its spec for restart()."""
        name = str(name or "")
        with self.lock:
            if not name:
                return False
            c = self.servers.get(name)
            known = c is not None or name in self._spec or name in self._remote_spec
            self._unregister(name)
        if c is not None:
            try:
                c._killed = True
            except Exception:
                pass
            try:
                c._teardown_locked()
            except Exception:
                pass
        return bool(known)

    def defs(self):
        out = []
        with self.lock:
            _snap = list(self.servers.items())
        for name, c in _snap:
            for t in c.tools:
                sch = t.get("inputSchema") or {"type": "object", "properties": {}}
                out.append({"type": "function", "function": {
                    "name": t.get("name"), "description": (t.get("description") or "")[:300], "parameters": sch}})
        return out

    def _find(self, tool):
        name = self.tool_map.get(tool)
        if name:
            return name
        # TOOLMAP_LAZY_FIX_V1: tool_map is populated on spawn, tools may arrive later
        with self.lock:
            for _sn, _c in self.servers.items():
                for _t in (_c.tools or []):
                    if _t.get("name") == tool:
                        self.tool_map[tool] = _sn
                        return _sn
        return None

    def call(self, tool, args, timeout=180):
        tool = str(tool or "")
        name = self._find(tool)
        if not name:
            _srv = ""
            for _sep in (".", ":", "/"):
                if _sep in tool:
                    _srv = tool.split(_sep, 1)[0]
                    break
            if _srv and self.restart(_srv):
                name = self._find(tool)
            if not name:
                return {"ok": False, "err": "tool '%s' nije registrovan u stdio serverima" % tool,
                        "tool": tool, "unknown_tool": True}
        try:
            return self.servers[name].call(tool, args, timeout=timeout)
        except Exception as e:
            try:
                self.restart(name)
            except Exception:
                pass
            return {"ok": False, "err": "stdio %s: %s" % (name, str(e)[:180]),
                    "tool": tool, "backend": name}

    def status(self, deep=True):
        """Status: alive = proces ziv I odgovara na ping (hung -> respawn)."""
        with self.lock:
            _snap = list(self.servers.items())

        def _one(item):
            n, c = item
            try:
                alive = c.alive(deep=deep)
            except Exception:
                alive = False
            _meta = {"tools": len(c.tools), "alive": bool(alive)}
            try:
                _meta.update(c.info())
            except Exception:
                pass
            if c.cached_tools:
                _meta["cached_tools"] = True
            return n, _meta

        out = {}
        if not _snap:
            return out
        if deep:
            with ThreadPoolExecutor(max_workers=min(8, len(_snap))) as ex:
                for n, v in ex.map(_one, _snap):
                    out[n] = v
        else:
            for it in _snap:
                n, v = _one(it)
                out[n] = v
        return out

    def resources_list(self, timeout=None):
        out = []
        errors = []
        skipped = []
        answered = 0
        with self.lock:
            _snap = list(self.servers.items())
        def _one(item):
            n, c = item
            try:
                r = c.resources_list(timeout=timeout)
                if r.get("ok"):
                    res = r.get("result") or {}
                    return (n, True, (res.get("resources") if isinstance(res, dict) else []) or [], None, "")
                if r.get("kind") == "unsupported":
                    return (n, False, [], "unsupported", str(r.get("err") or "unsupported")[:200])
                return (n, False, [], r.get("kind") or "error",
                        str(r.get("err") or r.get("error") or "error")[:200])
            except Exception as e:
                return (n, False, [], "exception", str(e)[:200])
        if _snap:
            with ThreadPoolExecutor(max_workers=min(8, len(_snap))) as ex:
                _rows = list(ex.map(_one, _snap))
        else:
            _rows = []
        for _n, _ok, _items, _kind, _msg in _rows:
            if _ok:
                answered += 1
                for x in _items or []:
                    if isinstance(x, dict):
                        out.append(dict(x, server=_n))
            elif _kind == "unsupported":
                skipped.append(_n)
            else:
                errors.append({"server": _n, "kind": _kind, "message": _msg})
        _ok = (len(_snap) == 0) or (answered > 0)
        _out = {"ok": _ok, "count": len(out), "resources": out, "servers": len(_snap),
                "answered": answered, "errors": errors, "skipped": skipped}
        if not _ok:
            _out["err"] = (errors[0]["message"] if errors else "no server supports resources")
        return _out

    def resource_read(self, uri, server="", timeout=None):
        _srv = str(server or "")
        with self.lock:
            _snap = list(self.servers.items())
        _items = [(n, c) for n, c in _snap if (not _srv or n == _srv)]
        _errors = []
        if _srv and not _items:
            return {"ok": False, "err": "unknown server: %s" % _srv, "uri": uri, "kind": "not_found",
                    "errors": [{"server": _srv, "kind": "not_found", "message": "unknown server"}]}
        for _n, _c in _items:
            try:
                r = _c.resource_read(uri, timeout=timeout)
                if r.get("ok"):
                    return {"ok": True, "server": _n, "uri": uri,
                            "result": r.get("result") or {},
                            "protocol_version": getattr(_c, "protocol_version", None)}
                _errors.append({"server": _n, "kind": r.get("kind") or "error",
                                "message": str(r.get("err") or r.get("error") or "error")[:200]})
            except Exception as e:
                _errors.append({"server": _n, "kind": "exception", "message": str(e)[:200]})
        _last = _errors[-1] if _errors else {"kind": "not_found", "message": "resource not found"}
        return {"ok": False, "err": _last["message"] or "resource not found or server does not expose resources",
                "uri": uri, "kind": _last["kind"], "errors": _errors}

    def prompts_list(self, timeout=None):
        out = []
        errors = []
        skipped = []
        answered = 0
        with self.lock:
            _snap = list(self.servers.items())
        def _one(item):
            n, c = item
            try:
                r = c.prompts_list(timeout=timeout)
                if r.get("ok"):
                    res = r.get("result") or {}
                    return (n, True, (res.get("prompts") if isinstance(res, dict) else []) or [], None, "")
                if r.get("kind") == "unsupported":
                    return (n, False, [], "unsupported", str(r.get("err") or "unsupported")[:200])
                return (n, False, [], r.get("kind") or "error",
                        str(r.get("err") or r.get("error") or "error")[:200])
            except Exception as e:
                return (n, False, [], "exception", str(e)[:200])
        if _snap:
            with ThreadPoolExecutor(max_workers=min(8, len(_snap))) as ex:
                _rows = list(ex.map(_one, _snap))
        else:
            _rows = []
        for _n, _ok, _items, _kind, _msg in _rows:
            if _ok:
                answered += 1
                for x in _items or []:
                    if isinstance(x, dict):
                        out.append(dict(x, server=_n))
            elif _kind == "unsupported":
                skipped.append(_n)
            else:
                errors.append({"server": _n, "kind": _kind, "message": _msg})
        _ok = (len(_snap) == 0) or (answered > 0)
        _out = {"ok": _ok, "count": len(out), "prompts": out, "servers": len(_snap),
                "answered": answered, "errors": errors, "skipped": skipped}
        if not _ok:
            _out["err"] = (errors[0]["message"] if errors else "no server supports prompts")
        return _out

    def prompt_get(self, name, args=None, server="", timeout=None):
        _srv = str(server or "")
        _name = str(name or "")
        # MCP server skills: <server>:<prompt> (OpenCode <server>:<skill> parity)
        if not _srv and ":" in _name:
            _cand_srv, _cand_name = _name.split(":", 1)
            with self.lock:
                if _cand_srv in self.servers:
                    _srv, _name = _cand_srv, _cand_name
        with self.lock:
            _snap = list(self.servers.items())
        _items = [(n, c) for n, c in _snap if (not _srv or n == _srv)]
        _errors = []
        if _srv and not _items:
            return {"ok": False, "err": "unknown server: %s" % _srv, "name": _name, "kind": "not_found",
                    "errors": [{"server": _srv, "kind": "not_found", "message": "unknown server"}]}
        for _n, _c in _items:
            try:
                r = _c.prompt_get(_name, args=args, timeout=timeout)
                if r.get("ok"):
                    return {"ok": True, "server": _n, "name": _name,
                            "result": r.get("result") or {},
                            "protocol_version": getattr(_c, "protocol_version", None)}
                _errors.append({"server": _n, "kind": r.get("kind") or "error",
                                "message": str(r.get("err") or r.get("error") or "error")[:200]})
            except Exception as e:
                _errors.append({"server": _n, "kind": "exception", "message": str(e)[:200]})
        _last = _errors[-1] if _errors else {"kind": "not_found", "message": "prompt not found"}
        return {"ok": False, "err": _last["message"] or "prompt not found or server does not expose prompts",
                "name": _name, "kind": _last["kind"], "errors": _errors}

    def skills_list(self, timeout=None):
        _pr = self.prompts_list(timeout=timeout)
        _skills = []
        for _p in (_pr.get("prompts") or []):
            if not isinstance(_p, dict):
                continue
            _srv = str(_p.get("server") or "")
            _nm = str(_p.get("name") or "")
            if _srv and _nm:
                _skills.append({"name": "%s:%s" % (_srv, _nm), "server": _srv, "prompt": _nm,
                                "description": _p.get("description") or "",
                                "arguments": _p.get("arguments") or []})
        return {"ok": _pr.get("ok"), "count": len(_skills), "skills": _skills,
                "errors": _pr.get("errors") or [], "skipped": _pr.get("skipped") or []}

    def skill_get(self, name, args=None, timeout=None):
        _raw = str(name or "")
        if ":" in _raw:
            _srv, _pn = _raw.split(":", 1)
            return self.prompt_get(_pn, args=args, server=_srv, timeout=timeout)
        return self.prompt_get(_raw, args=args, timeout=timeout)

    def stop(self, timeout=3.0):
        """MCP_STOP_V1: shut down ALL child processes (killpg -> wait 3s -> kill) and clean up state.

        Idempotent: a second call returns 0. Processes from self.procs are killed even if
        initialize failed (otherwise they would remain orphans).
        """
        if self._stopped:
            return 0
        self._stopped = True
        with self.lock:
            _snap = list(self.servers.items())
            _procs = list(dict.fromkeys([p for p in self.procs if p is not None]
                                        + [c.proc for _n, c in _snap if getattr(c, "proc", None) is not None]))
            for _n, _c in _snap:
                try:
                    _c._killed = True
                except Exception:
                    pass
            _proc_less = [_c for _n, _c in _snap if getattr(_c, "proc", None) is None]
            self.servers = {}
            self.tool_map = {}
            self._remote_spec = {}
            self.started = False
        for _c in _proc_less:
            try:
                _c._teardown_locked()
            except Exception:
                pass
        def _sig(_p, _s):
            if os.name == "posix":
                try:
                    os.killpg(os.getpgid(_p.pid), _s)
                    return
                except Exception:
                    pass
            try:
                _p.send_signal(_s)
            except Exception:
                pass
        for p in _procs:
            try:
                if p.poll() is None:
                    _sig(p, signal.SIGTERM if hasattr(signal, "SIGTERM") else 15)
            except Exception:
                pass
        _deadline = time.time() + max(0.0, float(timeout))
        for p in _procs:
            try:
                if p.poll() is None:
                    p.wait(timeout=max(0.05, _deadline - time.time()))
            except Exception:
                pass
        for p in _procs:
            try:
                if p.poll() is None:
                    _sig(p, signal.SIGKILL if hasattr(signal, "SIGKILL") else 9)
            except Exception:
                pass
        for p in _procs:
            for _f in ("stdin", "stdout"):
                try:
                    _h = getattr(p, _f, None)
                    if _h:
                        _h.close()
                except Exception:
                    pass
        self.procs = []
        return len(_procs)


if __name__ == "__main__":
    m = MCPManager().start()
    print(json.dumps({"servers": m.status(), "tools": len(m.tool_map)}, ensure_ascii=False, indent=1))
