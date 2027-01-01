# -*- coding: utf-8 -*-
"""Extracted from gama_harness: /health payload builder.

All harness globals/callables are resolved at call time through the passed
harness module so monkeypatch seams on gama_harness keep working.
"""
import threading as _threading_mod
import time as _time_mod

from gama_core.security.sandbox_status import sandbox_status as _sandbox_status


def _safe_sandbox_status(harness):
    try:
        return _sandbox_status(harness)
    except Exception:
        return {
            "engine": None,
            "available": False,
            "required": False,
            "exec_mode": "auto",
            "bypassed": False,
            "scope": "all",
            "status": "unavailable",
            "warning": "sandbox status check failed",
        }


def health_payload(harness, auth_ok=False, full=False):
    """HEALTH_FAST_CACHE_V1 (1.2.0): always <100ms (cache TTL 2s, no locks/network/SQL/HC; ?full=1 with token)."""
    os = harness.os
    time = getattr(harness, "time", _time_mod)
    threading = getattr(harness, "threading", _threading_mod)
    _health_cache_ttl = harness._health_cache_ttl
    _HEALTH_CACHE = harness._HEALTH_CACHE
    _health_ident = harness._health_ident
    log = harness.log
    _stop_age = harness._stop_age
    STOP_PATH = harness.STOP_PATH
    _stop_ttl = harness._stop_ttl
    _health_mcp_probe = harness._health_mcp_probe
    _MCPM = harness._MCPM
    _mcp_is_mgr = harness._mcp_is_mgr
    _model_canonical = harness._model_canonical
    _MODEL_STATE = harness._MODEL_STATE
    _run_ver = harness._run_ver
    _profile = harness._profile
    MODEL_ALIASES = harness.MODEL_ALIASES
    CONFIG = harness.CONFIG
    BUSY = harness.BUSY
    all_tools = harness.all_tools
    _external_profile = harness._external_profile
    TOOLS = harness.TOOLS
    MCP_TOOLS = harness.MCP_TOOLS
    _MCP_FLEETS = harness._MCP_FLEETS
    PLUGIN_TOOLS = harness.PLUGIN_TOOLS
    PLUGINS = harness.PLUGINS
    PLUGIN_SKIPPED = harness.PLUGIN_SKIPPED
    _budget_health = harness._budget_health
    _sc_counter_snapshot = harness._sc_counter_snapshot
    _token_metrics_values = harness._token_metrics_values
    DEAD_UNTIL = harness.DEAD_UNTIL
    _now = time.time()
    _ttl = _health_cache_ttl()
    if not auth_ok:
        _c_pub = _HEALTH_CACHE.get("pub")
        if isinstance(_c_pub, dict) and (_now - float(_HEALTH_CACHE.get("pub_ts") or 0.0)) < _ttl:
            return dict(_c_pub)
        try:
            _thn = int(threading.active_count())
            if _thn > 200:
                log("HEALTH_BUSY_V1: threads=%d" % _thn)
        except Exception:
            pass
        _pub = {"ok": True, **_health_ident(), "ts": int(_now)}
        _HEALTH_CACHE["pub_ts"] = _now
        _HEALTH_CACHE["pub"] = _pub
        return dict(_pub)
    if not full:
        _c_auth = _HEALTH_CACHE.get("auth")
        if isinstance(_c_auth, dict) and (_now - float(_HEALTH_CACHE.get("auth_ts") or 0.0)) < _ttl:
            return dict(_c_auth)
    _deg = []
    try:
        _tc = int(threading.active_count())
        if _tc > 200:
            _deg.append("threads=%d" % _tc)
    except Exception:
        pass
    try:
        if not MCP_TOOLS and str(os.environ.get("GAMA_REQUIRE_TOOLS", "0")) in ("1", "true", "on"):
            _deg.append("mcp_tools=0")
    except Exception:
        pass
    try:
        _dl = len([k for k, v in list(DEAD_UNTIL.items()) if v > _now])
        if _dl >= 3:
            _deg.append("dead_providers=%d" % _dl)
    except Exception:
        pass
    _st_age = _stop_age(STOP_PATH) if os.path.exists(STOP_PATH) else None
    _st_ttl = _stop_ttl()
    _st_flag = bool(_st_age is not None and (_st_ttl <= 0 or _st_age <= _st_ttl))
    _ms_cnt, _ma_cnt, _mcp_timed_out = _health_mcp_probe()
    if full:
        try:
            _mg = _MCPM[0]
            if _mcp_is_mgr(_mg) and hasattr(_mg, "status"):
                _box = {}
                def _run_st():
                    try:
                        _box["st"] = _mg.status(deep=False)
                    except TypeError:
                        _box["st"] = _mg.status()
                    except Exception:
                        pass
                _t = threading.Thread(target=_run_st, daemon=True)
                _t.start()
                _t.join(0.05)
                _mst = _box.get("st")
                if isinstance(_mst, dict) and _mst:
                    _ms_cnt = len(_mst)
                    _ma_cnt = sum(1 for _v in _mst.values() if isinstance(_v, dict) and _v.get("alive"))
        except Exception:
            pass
    _canon = _model_canonical()
    _mst0 = _MODEL_STATE if isinstance(_MODEL_STATE, dict) else {}
    _mh = {"model_actual": str(_mst0.get("actual") or "") or _canon}
    _out = {
        "ok": not _deg,
        "service": "gama-harness",
        **_health_ident(),
        "version": _run_ver(),
        "profile": _profile(),
        "rootless": (os.geteuid() != 0),
        "model": _canon,
        "model_actual": _mh.get("model_actual"),
        "model_alias": bool(_mh.get("model_actual") and _mh.get("model_actual") != _canon),
        "model_alias_map": dict(MODEL_ALIASES),
        "model_calls": int(_mst0.get("calls") or 0),
        "hc": "%s:%s" % (CONFIG.get("hc_host"), CONFIG.get("hc_port")),
        "stop": _st_flag,
        "stop_age_s": (round(_st_age, 1) if _st_age is not None else None),
        "stop_ttl_s": _st_ttl,
        "busy": BUSY[0],
        "tools": (len(all_tools()) if _external_profile() else (len(TOOLS) + len(MCP_TOOLS))),
        "mcp_fleets": int(_MCP_FLEETS[0]),
        "plugins": {"tools": len(PLUGIN_TOOLS), "plugins": len(PLUGINS), "skipped": len(PLUGIN_SKIPPED)},
        "mcp_servers": _ms_cnt,
        "mcp_alive": _ma_cnt,
        "mcp_probe_timed_out": bool(_mcp_timed_out),
        "budget": _budget_health(),
        "shortcircuit": _sc_counter_snapshot(),
        "tokens": _token_metrics_values(),
        "sandbox": _safe_sandbox_status(harness),
        "degraded": _deg,
        "ts": int(_now),
    }
    if full:
        _out["full"] = True
    else:
        _HEALTH_CACHE["auth_ts"] = _now
        _HEALTH_CACHE["auth"] = _out
    return dict(_out)
