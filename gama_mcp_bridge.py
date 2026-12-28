#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_mcp_bridge.py — GAMA MCP GATEWAY (mcp_bridge_V1)

Full MCP gateway: ONE entry point (POST /mcp/call) for ANY tool from any source:

  1. stdio MCP servers  (gama_mcp_stdio.py: serena, firecrawl, tavily, context7,
                          memory, filesystem, playwright, chrome-devtools, graphify,
                           scrapling, codebase-memory, sequential-thinking,
                          memory, gama-local)
  2. GAMA MCP HTTP bridge (remote1 :8079 -> our GAMA tools: sql/hc/fleet/ponuda/...)
  3. harness native tools (exec_tool: HC hands, ponuda, media, ponuda, doc, ...)

Features:
  - ROUTING : auto (remote1 -> stdio -> native) + explicit (route='native|remote1|stdio')
              + 'server.tool' / 'server:tool' form (e.g. 'serena.find_symbol')
  - CACHE   : TTL cache by (route,tool,args) hash; action/mutating tools are NOT cached;
              /mcp/cache/clear + /mcp/stats
  - AUTH    : X-Token (fail-closed in harness) + caller identity (X-Gama-Agent)
  - STATS   : hits/misses/errors, by backend/tool/caller

No external dependencies (stdlib only). Harness configures it via configure().
"""
import os
import re
import sys
import json
import time
import atexit
import copy
import hashlib
import threading

_CB = {}                       # callback-ovi iz harnessa (exec_tool, mcp_call, ...)
_LOCK = threading.RLock()
_CACHE = {}                    # key -> {"_ts": ts, "exp": ts, "val": result}
_ORDER = []
_STATS = {
    "calls": 0, "cache_hit": 0, "cache_miss": 0, "errors": 0,
    "by_backend": {}, "by_tool": {}, "by_caller": {},
    "since": int(time.time()), "first_seen": int(time.time()),
}

MAX_CACHE = int(os.environ.get("GAMA_MCP_CACHE_MAX", "1000"))
DEFAULT_TTL = int(os.environ.get("GAMA_MCP_CACHE_TTL", "300"))

# STATS_PERSIST_V1 (2026-10-22): {tool,backend,caller,err} prezivi restart.
STATS_PATH = os.path.expanduser(os.path.expanduser(os.environ.get("GAMA_MCP_STATS_PATH", "~/.gamacode/mcp_bridge_stats.json")))
_ERRLOG = []                   # zadnjih 200 gresaka: {ts,tool,backend,caller,err}
_PERSIST = {"last": 0.0, "path": STATS_PATH}
_PERSIST_LOCK = threading.Lock()
MAX_ERRLOG = 200

# Action / mutating / nondeterministic tools -> NEVER in cache.
_NO_CACHE_RE = re.compile(
    r"^(wa_send|wa_send_file|send_file|mail|ponuda|run|shell|bash|exec|gama_script|gama_run"
    r"|ssh|hc|fanout|fanout_smart|fanout_all|hands|sandbox|delete_\w+|file_\w+|write_file"
    r"|make_\w+|doc|excel|xlsx|media|image|img|video|qr|tts|say|notify|reminder|remind"
    r"|type_text|press_key|key_combo|click_text|uiact|paste_text|open_app_smart|run_program"
    r"|close_window|swarm|swarm_fast|dag|director|claude|codex|openhands|opencode|dsh|code"
    r"|checkpoint|rollback|stop|shutdown|reboot|kill"
    r"|structured_output|session_send|mcp_admin|hc_computer_bg|br_vault"  # NATIVE_TOOLS_4_V1
    r"|process|todo_write|office_edit|session_recall|chart|ask_user|code_mode|schedule|board|pdf_ops|pptx_create|docx_template|email_search|hc_mobile|sql_write|pdf_forms|calendar|contacts|image_gen"
    r"|hooks_admin|autofix"
    r"|cache_stats|cache_clear|mcp_oauth)$",  # CORE_E_V1: cache/OAuth state changes outside the gateway -> never cache
    re.IGNORECASE,
)

# TTL po alatu (sekunde) — default DEFAULT_TTL.
_TTL_OVERRIDE = {
    "sql": 60, "web_search": 300, "research": 900, "deep_search": 900,
    "skill": 3600, "help": 3600, "list_tools": 3600, "capability": 1800,
    "browser": 600, "rag": 600, "memory_search": 600,
}


def configure(exec_tool=None, mcp_call=None, mcp_names=None, native_names=None,
              native_first=None, mcp_mgr=None, mcp_url="", log=None,
              toolset=None, stats_path=None):
    """Povezi gateway na harness funkcije (poziva se jednom, na importu harnessa)."""
    if exec_tool is not None:
        _CB["exec_tool"] = exec_tool
    if mcp_call is not None:
        _CB["mcp_call"] = mcp_call
    if mcp_names is not None:
        _CB["mcp_names"] = mcp_names
    if native_names is not None:
        _CB["native_names"] = native_names
    if native_first is not None:
        _CB["native_first"] = native_first
    if mcp_mgr is not None:
        _CB["mcp_mgr"] = mcp_mgr
    if mcp_url:
        _CB["mcp_url"] = mcp_url
    if log is not None:
        _CB["log"] = log
    if toolset is not None:
        _CB["toolset"] = toolset
    if stats_path:
        _PERSIST["path"] = os.path.expanduser(str(stats_path))
        try:
            global STATS_PATH
            STATS_PATH = os.path.expanduser(str(stats_path))
        except Exception:
            pass
    return True


def _log(msg, lvl="info"):
    try:
        f = _CB.get("log")
        if f:
            f(msg, lvl)
    except Exception:
        pass


def _names():
    try:
        f = _CB.get("mcp_names")
        return set(f() or set()) if f else set()
    except Exception:
        return set()


def _native():
    try:
        f = _CB.get("native_names")
        return set(f() or set()) if f else set()
    except Exception:
        return set()


def _native_first_names():
    try:
        f = _CB.get("native_first")
        return set(f() or set()) if f else set()
    except Exception:
        return set()


def _mgr():
    try:
        f = _CB.get("mcp_mgr")
        return f() if f else None
    except Exception:
        return None


# ---------------------------------------------------------------- toolset
def _norm_ts(v):
    """Normalizuj toolset (lista/set/str) u stabilan string za kes kljuc."""
    if v is None:
        return ""
    if isinstance(v, (list, tuple, set)):
        return ",".join(sorted(str(x) for x in v))
    return str(v).strip()


def _toolset_active(explicit=None):
    """Return the active toolset ('' = none). Does not change core; reads harness contextvar."""
    if explicit:
        return _norm_ts(explicit)
    f = _CB.get("toolset")
    if f:
        try:
            v = f()
            if v:
                return _norm_ts(v)
        except Exception:
            pass
    for _nm in ("__main__", "gama_harness"):
        _m = sys.modules.get(_nm)
        _g = getattr(_m, "_toolset_current", None) if _m else None
        if callable(_g):
            try:
                _v = _g()
                if _v:
                    return _norm_ts(_v)
            except Exception:
                pass
    _env = os.environ.get("GAMA_TOOLSET") or ""
    return _norm_ts(_env) if _env else ""


# ---------------------------------------------------------------- stats persist
def _err_text(res):
    if not isinstance(res, dict):
        return "non-dict result"
    for _k in ("err", "error", "detail"):
        _v = res.get(_k)
        if _v:
            return str(_v)[:300]
    return "ok=false"


def _record_error(tool, backend, caller, res):
    ent = {"ts": int(time.time()), "tool": str(tool or ""), "backend": str(backend or ""),
           "caller": str(caller or "anon")[:60], "err": _err_text(res)}
    with _LOCK:
        _STATS["errors"] += 1
        _ERRLOG.append(ent)
        del _ERRLOG[:-MAX_ERRLOG]
    _persist_stats()


def _persist_stats(force=False):
    _now = time.time()
    with _PERSIST_LOCK:
        if not force and (_now - _PERSIST["last"]) < 2.0:
            return False
        _PERSIST["last"] = _now
        with _LOCK:
            _payload = {"v": 1, "saved": int(_now), "stats": dict(_STATS),
                        "recent_errors": list(_ERRLOG[-MAX_ERRLOG:])}
            _payload["stats"]["by_backend"] = dict(_STATS["by_backend"])
            _payload["stats"]["by_tool"] = dict(_STATS["by_tool"])
            _payload["stats"]["by_caller"] = dict(_STATS["by_caller"])
        _p = ""
        _tmp = ""
        try:
            _p = os.path.expanduser(str(_PERSIST["path"]))
            _d = os.path.dirname(_p)
            if _d and not os.path.isdir(_d):
                os.makedirs(_d, exist_ok=True)
            _tmp = "%s.%d.%s.tmp" % (_p, os.getpid(), os.urandom(4).hex())
            _fd = os.open(_tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(_fd, "w", encoding="utf-8") as _f:
                json.dump(_payload, _f, ensure_ascii=False)
            os.replace(_tmp, _p)
            try:
                os.chmod(_p, 0o600)
            except OSError:
                pass
            return True
        except Exception:
            if _tmp:
                try:
                    os.remove(_tmp)
                except OSError:
                    pass
            return False


def _load_stats():
    try:
        _p = _PERSIST["path"]
        if not os.path.exists(_p):
            return False
        with open(_p, encoding="utf-8") as _f:
            d = json.load(_f)
        _st = d.get("stats") or {}
        with _LOCK:
            for _k in ("calls", "cache_hit", "cache_miss", "errors"):
                try:
                    _STATS[_k] = int(_st.get(_k) or 0)
                except Exception:
                    pass
            for _k in ("by_backend", "by_tool", "by_caller"):
                if isinstance(_st.get(_k), dict):
                    _STATS[_k] = dict(_st[_k])
            if _st.get("since"):
                _STATS["first_seen"] = min(int(_st["since"]), _STATS.get("first_seen") or int(_st["since"]))
            _recent = d.get("recent_errors") or []
            if isinstance(_recent, list):
                _ERRLOG.extend([x for x in _recent[-MAX_ERRLOG:] if isinstance(x, dict)])
        return True
    except Exception:
        return False


try:
    _load_stats()
    atexit.register(lambda: _persist_stats(force=True))
except Exception:
    pass


def _call_remote1(name, args):
    f = _CB.get("mcp_call")
    if not f:
        return {"ok": False, "err": "remote1 mcp nedostupan"}
    return f(name, args)


def _call_native(name, args):
    f = _CB.get("exec_tool")
    if not f:
        return {"ok": False, "err": "native exec nedostupan"}
    return f(name, args)


def _call_stdio(name, args, timeout=None):
    m = _mgr()
    if not m:
        return {"ok": False, "err": "stdio MCP manager nedostupan"}
    if timeout is None:
        return m.call(name, args)
    return m.call(name, args, timeout=timeout)


# ---------------------------------------------------------------- routing
def resolve(name, route="auto"):
    """Return (backend, tool). backend = 'remote1' | 'stdio' | 'native'."""
    name = str(name or "").strip()
    if not name:
        return "native", name
    r = str(route or "auto").strip().lower()
    if r in ("native", "remote1", "stdio"):
        return r, name
    # server.tool / server:tool (npr. serena.find_symbol, memory.memory_search)
    if "." in name or ":" in name:
        sep = "." if "." in name else ":"
        srv, tool = name.split(sep, 1)
        m = _mgr()
        if m and tool in getattr(m, "tool_map", {}):
            return "stdio", tool
        if tool in _names():
            return "remote1", tool
        name = tool
    if name in _native_first_names() and name != "harness":   # TOOL01_NATIVE_FIRST_V1
        return "native", name
    if name in _names() and name != "harness":
        return "remote1", name
    m = _mgr()
    if m and name in getattr(m, "tool_map", {}):
        return "stdio", name
    if name in _native():
        return "native", name
    return "native", name


# ---------------------------------------------------------------- cache
# REPO_FLOW_NOCACHE_V1 (2026-10-21): the repo flow MUST see the current state of the file/repo. Caching
# proof "test sees the new version". These tools are NEVER cached.
_NO_CACHE_REPO = re.compile(
    r"^(test_run|apply_patch|worktree|multi_file_edit|git|fs_read|fs_write|fs_edit|fs_grep|fs_glob"
    r"|lsp_definition|lsp_symbols|lsp_references|lsp_overview)$", re.IGNORECASE)


_CACHE_ALLOW_RE = re.compile(
    r"^(sql|web_search|web_fetch|research|deep_search|skill|help|list_tools|capability|rag|"
    r"memory_search|fs_read|fs_grep|fs_glob|read_file|read_range|read_text|inspect_file|"
    r"pdf_read|xlsx_read|graph_query|repomap|code_search_hybrid)$", re.IGNORECASE)


def _cacheable(tool, backend):
    t = str(tool or "")
    if not t:
        return False
    # opaque stdio servers can have side effects for any tool name -> never cache by default
    if str(backend or "") == "stdio":
        return False
    if str(t).startswith("plugin__"):  # PLUGIN_NO_CACHE_V1 (F2): plugin tools may have side_effect
        return False
    if _NO_CACHE_REPO.match(t):  # REPO_FLOW_NOCACHE_V1
        return False
    if _NO_CACHE_RE.match(t):
        return False
    return bool(_CACHE_ALLOW_RE.match(t))


def _key(backend, tool, args, caller="", toolset=""):
    """Key includes backend, tool, args, CALLER and TOOLSET (prevent cross-tenant cache)."""
    try:
        payload = json.dumps(args or {}, sort_keys=True, ensure_ascii=False, default=str)
    except Exception:
        payload = str(args)
    _cid = hashlib.sha256(str(caller or "anon").encode("utf-8", "replace")).hexdigest()
    raw = "%s|%s|%s|%s|%s" % (backend, tool, payload, _cid, _norm_ts(toolset))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _ttl_for(tool, ttl=None):
    if ttl:
        try:
            return max(1, int(ttl))
        except Exception:
            pass
    return int(_TTL_OVERRIDE.get(str(tool).lower(), DEFAULT_TTL))


def _cache_get(key):
    """Return the FULL envelope ({_ts, exp, val}) so the call has the exact 'age'."""
    with _LOCK:
        ent = _CACHE.get(key)
        if not ent:
            return None
        if ent["exp"] < time.time():
            _CACHE.pop(key, None)
            try:
                _ORDER.remove(key)
            except ValueError:
                pass
            return None
        try:
            _ORDER.remove(key)
        except ValueError:
            pass
        _ORDER.append(key)
        return ent


def _cache_put(key, val, ttl):
    with _LOCK:
        _CACHE[key] = {"_ts": time.time(), "exp": time.time() + ttl, "val": copy.deepcopy(val)}
        try:
            _ORDER.remove(key)
        except ValueError:
            pass
        _ORDER.append(key)
        while len(_ORDER) > MAX_CACHE:
            old = _ORDER.pop(0)
            _CACHE.pop(old, None)


def cache_clear():
    with _LOCK:
        n = len(_CACHE)
        _CACHE.clear()
        _ORDER.clear()
    return {"ok": True, "cleared": n}


def cache_info():
    with _LOCK:
        live = sum(1 for e in _CACHE.values() if e["exp"] >= time.time())
    return {"ok": True, "entries": live, "max": MAX_CACHE, "default_ttl": DEFAULT_TTL,
            "overrides": _TTL_OVERRIDE}


# ---------------------------------------------------------------- stats
def _bump(bucket, k):
    if not k:
        return
    d = _STATS.setdefault(bucket, {})
    d[k] = d.get(k, 0) + 1
    if len(d) > 200:
        try:
            d.pop(next(iter(d)), None)
        except Exception:
            pass


def stats():
    with _LOCK:
        s = dict(_STATS)
        s["by_backend"] = dict(_STATS["by_backend"])
        s["by_tool"] = dict(sorted(_STATS["by_tool"].items(), key=lambda x: -x[1])[:40])
        s["by_caller"] = dict(sorted(_STATS["by_caller"].items(), key=lambda x: -x[1])[:40])
        s["cache_entries"] = sum(1 for e in _CACHE.values() if e["exp"] >= time.time())
        s["recent_errors"] = list(_ERRLOG[-40:])
        s["stats_file"] = _PERSIST["path"]
    s["ok"] = True
    s["uptime"] = int(time.time() - s.get("since", time.time()))
    return s


# ---------------------------------------------------------------- call
def call(name, args=None, route="auto", ttl=None, no_cache=False, caller="", toolset=None, timeout=None):
    """Full gateway call. Returns {ok, via, tool, cached, ms, result|err, name}.

    Cache: hit only with the same caller+toolset; when a toolset is active the cache is NOT used.
    """
    args = args if isinstance(args, dict) else {}
    caller = str(caller or "anon")[:300]
    _ts = _toolset_active(toolset)
    t0 = time.time()
    if _CB.get("exec_tool") is None:
        return {"ok": False, "err": "gateway nije konfigurisan"}
    backend, tool = resolve(name, route)
    # P0_GATEWAY_V1: same deterministic gate as native exec_tool, for ALL routes (fail-closed).
    _gate_err = None
    try:
        from gama_dsc.tool_gate import check as _tg_check
    except Exception as _tge:
        _gate_err = "p0_gate_unavailable:" + str(_tge)[:80]
    if _gate_err is None:
        try:
            _g = _tg_check(tool, args)
        except Exception as _tgex:
            _gate_err = "p0_gate_error:" + str(_tgex)[:80]
        else:
            if not isinstance(_g, dict):
                _gate_err = "p0_gate_invalid"
            else:
                if _g.get("blocked"):
                    _reason = _g.get("reason") or "blocked"
                    try:
                        with _LOCK:
                            _STATS["errors"] += 1
                        _record_error(tool, backend, caller, {"ok": False, "err": "p0_gate:" + _reason})
                    except Exception:
                        pass
                    return {"ok": False, "via": backend, "tool": tool, "name": tool,
                            "cached": False, "ms": int((time.time() - t0) * 1000),
                            "err": "p0_gate:" + _reason, "gate": "p0", "result": {"ok": False, "err": "p0_gate:" + _reason}}
                args = _g.get("args") if isinstance(_g.get("args"), dict) else args
    if _gate_err:
        try:
            with _LOCK:
                _STATS["errors"] += 1
            _record_error(tool, backend, caller, {"ok": False, "err": _gate_err})
        except Exception:
            pass
        return {"ok": False, "via": backend, "tool": tool, "name": tool,
                "cached": False, "ms": int((time.time() - t0) * 1000),
                "err": _gate_err, "gate": "p0", "result": {"ok": False, "err": _gate_err}}
    try:
        with _LOCK:
            _STATS["calls"] += 1
        _bump("by_backend", backend)
        _bump("by_tool", tool)
        _bump("by_caller", hashlib.sha256(str(caller or "anon").encode("utf-8", "replace")).hexdigest()[:16])
    except Exception:
        pass

    cacheable = (not no_cache) and (not _ts) and _cacheable(tool, backend)
    ckey = None
    if cacheable:
        ckey = _key(backend, tool, args, caller=caller, toolset=_ts)
        ent = _cache_get(ckey)
        if ent is not None:
            try:
                with _LOCK:
                    _STATS["cache_hit"] += 1
            except Exception:
                pass
            age = int(time.time() - ent.get("_ts", time.time()))
            _val = copy.deepcopy(ent.get("val"))
            return {"ok": (_val.get("ok") is not False) if isinstance(_val, dict) else True,
                    "via": backend, "tool": tool, "name": tool, "cached": True,
                    "age": age, "ttl_left": int(max(0, ent.get("exp", time.time()) - time.time())),
                    "ms": int((time.time() - t0) * 1000), "result": _val}

    try:
        if backend == "remote1":
            res = _call_remote1(tool, args)
        elif backend == "stdio":
            res = _call_stdio(tool, args, timeout=timeout)
        else:
            res = _call_native(tool, args)
    except Exception as e:
        res = {"ok": False, "err": "gateway: %s" % str(e)[:200]}
    if not isinstance(res, dict):
        res = {"ok": True, "result": res}

    ok = res.get("ok") is not False
    if cacheable and ok:
        try:
            with _LOCK:
                _STATS["cache_miss"] += 1
            _cache_put(ckey, res, _ttl_for(tool, ttl))
        except Exception:
            pass
    if not ok:
        _record_error(tool, backend, caller, res)
    else:
        _persist_stats()
    return {"ok": ok, "via": backend, "tool": tool, "name": tool, "cached": False,
            "ms": int((time.time() - t0) * 1000), "result": res}


def call_batch(calls, route="auto", caller="", toolset=None, parallel=None, max_workers=4):
    """Execute multiple gateway calls. parallel=True (or GAMA_MCP_BATCH_PARALLEL=1) runs
    independent items in a bounded ThreadPoolExecutor while preserving input order."""
    items = [c for c in (calls or []) if isinstance(c, dict)]
    if parallel is None:
        try:
            parallel = str(os.environ.get("GAMA_MCP_BATCH_PARALLEL", "0") or "0").strip().lower() in ("1", "true", "on", "yes")
        except Exception:
            parallel = False
    def _one(c):
        try:
            return call(c.get("name") or c.get("tool") or "",
                        c.get("arguments") or c.get("args") or {},
                        route=c.get("route") or route,
                        ttl=c.get("ttl"), no_cache=bool(c.get("no_cache")),
                        caller=caller, toolset=toolset, timeout=c.get("timeout"))
        except Exception as e:
            return {"ok": False, "err": "batch item: %s" % str(e)[:150]}
    if parallel and len(items) > 1:
        try:
            _mw = max(2, min(8, int(max_workers or 4)))
        except Exception:
            _mw = 4
        import concurrent.futures as _cf
        with _cf.ThreadPoolExecutor(max_workers=min(_mw, len(items))) as _ex:
            out = list(_ex.map(_one, items))
        return {"ok": True, "count": len(out), "parallel": True, "results": out}
    out = [_one(c) for c in items]
    return {"ok": True, "count": len(out), "parallel": False, "results": out}


# ---------------------------------------------------------------- resources / prompts / skills
def resources_list(route="auto", timeout=None):
    """MCP resources/list across configured stdio servers."""
    m = _mgr()
    if not m:
        return {"ok": False, "err": "stdio MCP manager unavailable", "resources": [], "count": 0}
    try:
        return m.resources_list(timeout=timeout)
    except Exception as e:
        return {"ok": False, "err": str(e)[:160], "resources": [], "count": 0}


def resource_read(uri, server="", route="auto", timeout=None):
    m = _mgr()
    if not m:
        return {"ok": False, "err": "stdio MCP manager unavailable"}
    try:
        return m.resource_read(uri, server=server, timeout=timeout)
    except Exception as e:
        return {"ok": False, "err": str(e)[:160]}


def prompts_list(route="auto", timeout=None):
    m = _mgr()
    if not m:
        return {"ok": False, "err": "stdio MCP manager unavailable", "prompts": [], "count": 0}
    try:
        return m.prompts_list(timeout=timeout)
    except Exception as e:
        return {"ok": False, "err": str(e)[:160], "prompts": [], "count": 0}


def prompt_get(name, args=None, server="", route="auto", timeout=None):
    m = _mgr()
    if not m:
        return {"ok": False, "err": "stdio MCP manager unavailable"}
    try:
        return m.prompt_get(name, args=args, server=server, timeout=timeout)
    except Exception as e:
        return {"ok": False, "err": str(e)[:160]}


def skills_list(route="auto", timeout=None):
    """MCP server skills (<server>:<prompt>) discovered from connected stdio servers."""
    m = _mgr()
    if not m:
        return {"ok": False, "err": "stdio MCP manager unavailable", "skills": [], "count": 0}
    try:
        return m.skills_list(timeout=timeout)
    except Exception as e:
        return {"ok": False, "err": str(e)[:160], "skills": [], "count": 0}


def skill_get(name, args=None, timeout=None):
    """Get/instantiate a prefixed MCP server skill (<server>:<prompt>) or plain prompt name."""
    m = _mgr()
    if not m:
        return {"ok": False, "err": "stdio MCP manager unavailable"}
    try:
        return m.skill_get(name, args=args, timeout=timeout)
    except Exception as e:
        return {"ok": False, "err": str(e)[:160]}


# ---------------------------------------------------------------- listing
def tools():
    """All tools by backend (no external schemas — just names + server)."""
    remote1 = sorted(_names())
    native = sorted(_native() - set(remote1))
    stdio = {}
    m = _mgr()
    if m:
        for tool, srv in getattr(m, "tool_map", {}).items():
            if tool in remote1:
                continue
            stdio.setdefault(srv, []).append(tool)
    for s in stdio:
        stdio[s] = sorted(set(stdio[s]))
    total = len(remote1) + len(native) + sum(len(v) for v in stdio.values())
    return {"ok": True, "count": total,
            "remote1": remote1, "native": native, "stdio": stdio,
            "backends": {"remote1": len(remote1), "native": len(native),
                         "stdio": sum(len(v) for v in stdio.values())}}


def servers():
    m = _mgr()
    st = {}
    try:
        st = m.status() if m else {}
    except Exception:
        st = {}
    up = sum(1 for v in st.values() if v.get("alive"))
    return {"ok": True,
            "remote1": {"url": _CB.get("mcp_url") or "", "tools": len(_names())},
            "native": {"tools": len(_native())},
            "stdio": {"servers": st, "count": len(st), "alive": up},
            "backends_total": (1 if _names() else 0) + len(st)}


if __name__ == "__main__":
    print(json.dumps({"module": "gama_mcp_bridge", "ver": "mcp_bridge_V1",
                      "configured": bool(_CB.get("exec_tool")),
                      "cache": cache_info()}, ensure_ascii=False, indent=1))
