# -*- coding: utf-8 -*-
"""GAMA budget/usage/prices helpers (MODULARIZATION PHASE 4, 2026-11-11).

Extracted 1:1 from gama_harness.py. The module does not import gama_harness (no cycles).
After import, gama_harness calls set_namespace(globals()) so that patches and
state (H._budget_limits, H._BUDGET_TLS, H._budget_prices...) remain authoritative;
without the hook, the module works standalone over its own globals.
"""
import contextlib
import json
import logging
import os
import threading
from collections import deque

# BUDGET_CAP_V1 (2026-10-21): tvrdi budzet po zahtjevu (env GAMA_MAX_COST_USD / GAMA_MAX_TOKENS).
# 0 = iskljuceno. Header X-Gama-Max-Cost / X-Gama-Max-Tokens = per-request override.
_BUDGET_TLS = threading.local()
_BUDGET_PRICES = [None]
_BUDGET_DEFAULT = {"in_per_1m": 0.28, "out_per_1m": 0.42}

# USAGE_PER_CALL_V1 (2026-10-22): po LLM pozivu — request_id/sid/model/cost iz prices.json.
_REQ_USAGE = {}                       # request_id -> agregat za /chat odgovor
_REQ_USAGE_ORDER = deque()
_REQ_USAGE_LOCK = threading.Lock()

# BUDGET_PRECHECK_V1 (2026-10-22).
_BUDGET_EST_CPT = 3.5

_NS = None
_PRICE_WARN_LOCK = threading.Lock()
_PRICE_WARNED = set()


def set_namespace(ns):
    """Gama-harness passes its module dict; without it, the module uses its own globals."""
    global _NS
    _NS = ns


def _g(name, default):
    """Lookup through the harness namespace when connected (so patches on H work)."""
    ns = _NS
    if ns is not None:
        try:
            if isinstance(ns, dict):
                if name in ns:
                    return ns[name]
            else:
                return getattr(ns, name)
        except Exception:
            pass
    return default


def _budget_prices():
    """{model: {in_per_1m,out_per_1m}} iz prices.json (fallback 0.28/0.42)."""
    _cache = _g("_BUDGET_PRICES", _BUDGET_PRICES)
    if _cache[0] is None:
        _p = {}
        try:
            _wd = _g("WORKDIR", None) or "~/.gamacode"
            with open(os.path.join(str(_wd), "prices.json"), encoding="utf-8") as _f:
                _j = json.load(_f) or {}
            if isinstance(_j, dict):
                for _k, _v in _j.items():
                    if isinstance(_v, dict) and ("in_per_1m" in _v or "out_per_1m" in _v):
                        _p[str(_k)] = _v
        except Exception:
            _p = {}
        _cache[0] = _p
    return _cache[0]


def _is_free_price(model):
    """FREE_MODELS_V1 (2026-11-11): ':free' / '/free' / openrouter_free* => cijena 0."""
    _m = str(model or "").strip().lower()
    return bool(_m) and (_m.endswith(":free") or _m.endswith("/free")
                         or _m.startswith("openrouter_free"))


def _price_for(model=None):
    """(in_per_1m, out_per_1m, src) from prices.json; src='default' only when the model is not in the table."""
    try:
        _p = _g("_budget_prices", _budget_prices)()
    except Exception:
        _p = {}
    _m = str(model or "")
    if _is_free_price(_m):
        return (0.0, 0.0, "free")
    for _k in (_m, _m.split("/")[-1], _m.split(":")[0]):
        _v = _p.get(_k)
        if isinstance(_v, dict):
            try:
                return (float(_v.get("in_per_1m") or 0.0), float(_v.get("out_per_1m") or 0.0), "prices.json")
            except Exception:
                continue
    try:
        _bd = _g("_BUDGET_DEFAULT", _BUDGET_DEFAULT)
        _i_d, _o_d = float(_bd["in_per_1m"]), float(_bd["out_per_1m"])
        _warn_unknown_price(_m, _i_d, _o_d)
        return (_i_d, _o_d, "default")
    except Exception:
        _warn_unknown_price(_m, 0.28, 0.42)
        return (0.28, 0.42, "default")


def _warn_unknown_price(model, in_per_1m, out_per_1m):
    """PRICE_UNKNOWN_MODEL_V1: explicit warning once per unknown model per process."""
    try:
        _m = str(model or "").strip()
        if not _m:
            return
        _mk = _m.lower()
        with _PRICE_WARN_LOCK:
            if _mk in _PRICE_WARNED:
                return
            _PRICE_WARNED.add(_mk)
        _msg = "PRICE_UNKNOWN_MODEL_V1 model=%s using estimate in_per_1m=%s out_per_1m=%s" % (
            _m[:80].replace("\n", " "), in_per_1m, out_per_1m)
        _lf = _g("log", None)
        if callable(_lf):
            try:
                _lf(_msg, "warn")
                return
            except Exception:
                pass
        try:
            logging.getLogger("gama").warning(_msg)
        except Exception:
            pass
    except Exception:
        pass


def price_is_estimated(model=None):
    """True when the model has no explicit price entry and the default estimate is used."""
    try:
        _i, _o, _src = _g("_price_for", _price_for)(model)
        return str(_src or "").lower() in ("default", "default_estimate", "estimate", "unknown")
    except Exception:
        return True


_price_is_estimated = price_is_estimated


def _cost_usd_for(model, prompt_tokens=0, completion_tokens=0):
    """cost + price source; the same function used by budget (_budget_rate)."""
    _i, _o, _s = _g("_price_for", _price_for)(model)
    try:
        _c = (int(prompt_tokens or 0) / 1e6) * _i + (int(completion_tokens or 0) / 1e6) * _o
    except Exception:
        _c = 0.0
    return (float(_c), _s)


def _req_usage(rid):
    """Agregat potrosnje za JEDAN request_id (za /chat odgovor)."""
    _lock = _g("_REQ_USAGE_LOCK", _REQ_USAGE_LOCK)
    _store = _g("_REQ_USAGE", _REQ_USAGE)
    with _lock:
        _r = _store.get(str(rid or ""))
        if not _r:
            return {"prompt_tokens": 0, "completion_tokens": 0, "cache_hit_tokens": 0,
                    "cost_usd": 0.0, "llm_calls": 0, "models": {}}
        return {"prompt_tokens": int(_r["prompt_tokens"]), "completion_tokens": int(_r["completion_tokens"]),
                "cache_hit_tokens": int(_r["cache_hit_tokens"]), "cost_usd": round(float(_r["cost_usd"]), 8),
                "llm_calls": int(_r["llm_calls"]), "models": dict(_r["models"])}


def _budget_rate(model=None):
    # PRICE_SINGLE_SOURCE_V1 (2026-10-22): budget i usage koriste ISTU cijenu (prices.json).
    _i, _o, _src = _g("_price_for", _price_for)(model)
    return (_i, _o)


def _budget_override(usd=None, tokens=None):
    """Per-request limit (header/body); None or <=0 = no override (env applies)."""
    _tls = _g("_BUDGET_TLS", _BUDGET_TLS)
    for _k, _v in (("max_usd", usd), ("max_tokens", tokens)):
        _f = None
        try:
            if _v not in (None, "", 0, "0", 0.0, "0.0"):
                _f = float(_v)
                if _f <= 0:
                    _f = None
        except Exception:
            _f = None
        with contextlib.suppress(Exception):
            setattr(_tls, _k, _f)


def _budget_limits():
    """(max_usd, max_tokens): env po pozivu, pa per-request override."""
    _tls = _g("_BUDGET_TLS", _BUDGET_TLS)
    try:
        _mu = float(os.environ.get("GAMA_MAX_COST_USD", "0") or 0)
    except Exception:
        _mu = 0.0
    try:
        _mt = float(os.environ.get("GAMA_MAX_TOKENS", "0") or 0)
    except Exception:
        _mt = 0.0
    try:
        _o = getattr(_tls, "max_usd", None)
        if _o is not None:
            _ov = float(_o)
            _mu = min(_ov, _mu) if _mu > 0 else _ov  # BUDGET_CAP_NO_RAISE_V1
        _o = getattr(_tls, "max_tokens", None)
        if _o is not None:
            _ov = float(_o)
            _mt = min(_ov, _mt) if _mt > 0 else _ov
    except Exception:
        pass
    return _mu, _mt


def _budget_account(prompt_tokens=0, completion_tokens=0, model=None):
    """Akumuliraj cost/tokene po zahtjevu (zove se na kraju svakog LLM poziva)."""
    _tls = _g("_BUDGET_TLS", _BUDGET_TLS)
    try:
        _pt = int(prompt_tokens or 0)
        _ct = int(completion_tokens or 0)
        _in, _out = _g("_budget_rate", _budget_rate)(model)
        _add = (_pt / 1e6) * _in + (_ct / 1e6) * _out
        _tls.spent_usd = float(getattr(_tls, "spent_usd", 0.0) or 0.0) + _add
        _tls.tokens = int(getattr(_tls, "tokens", 0) or 0) + _pt + _ct
        _tls.calls = int(getattr(_tls, "calls", 0) or 0) + 1
    except Exception:
        pass


def _budget_state():
    _tls = _g("_BUDGET_TLS", _BUDGET_TLS)
    try:
        return (float(getattr(_tls, "spent_usd", 0.0) or 0.0),
                int(getattr(_tls, "tokens", 0) or 0),
                int(getattr(_tls, "calls", 0) or 0))
    except Exception:
        return (0.0, 0, 0)


def _budget_exceeded():
    """None = u granicama; dict = prekoracenje (spremno za odgovor)."""
    _mu, _mt = _g("_budget_limits", _budget_limits)()
    _sp, _tk, _cl = _g("_budget_state", _budget_state)()
    _over = None
    if _mu > 0 and _sp > _mu:
        _over = "cost"
    elif _mt > 0 and _tk > _mt:
        _over = "tokens"
    if not _over:
        return None
    return {"ok": False, "err": "budget", "budget": _over,
            "spent_usd": round(_sp, 6), "limit_usd": _mu,
            "tokens": _tk, "limit_tokens": _mt, "llm_calls": _cl}


def _budget_health():
    _mu, _mt = _g("_budget_limits", _budget_limits)()
    return {"max_cost_usd": _mu, "max_tokens": _mt, "enabled": bool(_mu > 0 or _mt > 0)}


def _budget_est_tokens(obj):
    try:
        if not isinstance(obj, str):
            obj = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        return max(1, int(len(obj) / _BUDGET_EST_CPT))
    except Exception:
        return 1


def _budget_est_out_tokens(model=None):
    try:
        _v = int(os.environ.get("GAMA_BUDGET_PRE_OUT_TOKENS", "4096") or 4096)
    except Exception:
        _v = 4096
    return max(256, min(32768, _v))


def _session_limit_usd():
    try:
        return float(os.environ.get("GAMA_SESSION_MAX_COST_USD", "0") or 0)
    except Exception:
        return 0.0
