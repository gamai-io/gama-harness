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
import signal
import queue
import threading
import subprocess
from concurrent.futures import ThreadPoolExecutor


class MCPError(RuntimeError):
    pass


class MCPTimeout(MCPError):
    pass


class MCPDead(MCPError):
    pass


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
        self._q = None
        self._pending = {}
        self._pending_lock = threading.RLock()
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

    def _read_loop(self, q, stream):
        """Reader thread: route JSON-RPC responses by id to per-call queues (multiplexed)."""
        try:
            while True:
                line = stream.readline()
                if not line:
                    break
                _routed = False
                try:
                    _d = json.loads(line)
                    if isinstance(_d, dict) and _d.get("id") is not None:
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
        env = dict(os.environ)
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
            self._rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                     "clientInfo": {"name": "gamacode", "version": "1.0"}})
            self._notify("notifications/initialized")
            res = self._rpc("tools/list", {}) or {}
            self.tools = (res.get("result") or {}).get("tools") or []
            self.by_name = {t.get("name"): t for t in self.tools if isinstance(t, dict)}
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
        res = r.get("result") or {}
        txt = ""
        for c in (res.get("content") or []):
            if c.get("type") == "text":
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

    def _mcp_req(self, method, params=None, timeout=None):
        try:
            with self.lock:
                self._spawn()
            r = self._rpc(method, params or {}, timeout=timeout or self.timeout)
            return {"ok": not r.get("error"), "result": r.get("result") or {}, "error": r.get("error")}
        except Exception as e:
            return {"ok": False, "result": {}, "error": str(e)[:200]}

    def resources_list(self, timeout=None):
        return self._mcp_req("resources/list", {}, timeout)

    def prompts_list(self, timeout=None):
        return self._mcp_req("prompts/list", {}, timeout)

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
        while attempt < 2:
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


def default_servers():
    """Public release: no hardcoded internal MCP servers or credentials.
    Users can register optional servers via GAMA_EXTRA_MCP JSON."""
    w = os.environ.get("GAMA_HARNESS_WORKDIR", os.getcwd())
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
    return srv


class MCPManager:
    def __init__(self, servers=None):
        self.servers = {}
        self.tool_map = {}   # tool -> server name
        self._spec = {}
        self._given = servers
        self.started = False
        self.lock = threading.Lock()
        self._stopped = False
        self.procs = []

    def _servers(self):
        return self._given if self._given is not None else default_servers()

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
                c._spawn()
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

        # MCP_PARALLEL_V1 (B7 2026-10-10): uvijek PARALELNO (spawn+initialize po serveru u svojoj niti);
        _threads = []
        for name, (cmd, env) in self._servers().items():
            _t = threading.Thread(target=_one, args=(name, cmd, env), daemon=True)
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
            spec = self._spec.get(name)
            if spec is None and c is not None:
                spec = (c.command, c.env)
            if spec is None:
                return False
            self._unregister(name)
        try:
            if c is not None:
                c._teardown_locked()
            nc = MCPStdio(name, spec[0], spec[1])
            nc._spawn()
            with self.lock:
                if self._stopped:
                    nc._teardown_locked()
                    return False
                self._spec[name] = spec
                self._register(name, nc)
            return True
        except Exception:
            return False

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
            return n, {"tools": len(c.tools), "alive": bool(alive)}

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
        for _n, _c in list(self.servers.items()):
            try:
                r = _c.resources_list(timeout=timeout)
                for x in ((r.get("result") or {}).get("resources") or []):
                    if isinstance(x, dict):
                        out.append(dict(x, server=_n))
            except Exception:
                continue
        return {"ok": True, "count": len(out), "resources": out}

    def resource_read(self, uri, server="", timeout=None):
        _srv = str(server or "")
        _items = [(n, c) for n, c in list(self.servers.items()) if (not _srv or n == _srv)]
        for _n, _c in _items:
            try:
                r = _c.resource_read(uri, timeout=timeout)
                if r.get("ok"):
                    return {"ok": True, "server": _n, "uri": uri, "result": r.get("result") or {}}
            except Exception:
                continue
        return {"ok": False, "err": "resource not found or server does not expose resources", "uri": uri}

    def prompts_list(self, timeout=None):
        out = []
        for _n, _c in list(self.servers.items()):
            try:
                r = _c.prompts_list(timeout=timeout)
                for x in ((r.get("result") or {}).get("prompts") or []):
                    if isinstance(x, dict):
                        out.append(dict(x, server=_n))
            except Exception:
                continue
        return {"ok": True, "count": len(out), "prompts": out}

    def prompt_get(self, name, args=None, server="", timeout=None):
        _srv = str(server or "")
        _items = [(n, c) for n, c in list(self.servers.items()) if (not _srv or n == _srv)]
        for _n, _c in _items:
            try:
                r = _c.prompt_get(name, args=args, timeout=timeout)
                if r.get("ok"):
                    return {"ok": True, "server": _n, "name": name, "result": r.get("result") or {}}
            except Exception:
                continue
        return {"ok": False, "err": "prompt not found or server does not expose prompts", "name": name}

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
            self.servers = {}
            self.tool_map = {}
            self.started = False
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
