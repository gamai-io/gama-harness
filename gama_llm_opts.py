"""Extracted from gama_harness (gama_llm_opts); live harness context resolved at call time."""


def hmac_eq(harness, a, b):
    """HMAC_EQ_V1: compare_digest that survives non-ASCII str tokens (bytes compare)."""
    h = harness
    try:
        import hmac as _hm
        _ab = a.encode("utf-8", "surrogatepass") if isinstance(a, str) else a
        _bb = b.encode("utf-8", "surrogatepass") if isinstance(b, str) else b
        return _hm.compare_digest(_ab, _bb)
    except Exception:
        return False


def llm_effort_norm(harness, v):
    h = harness
    try:
        e = str(v or "").strip().lower()
        return e if e in ("low", "medium", "high", "xhigh", "max") else ""
    except Exception:
        return ""


def llm_effort_set(harness, v):
    h = harness
    _LLM_EFFORT_LAST = h._LLM_EFFORT_LAST
    _llm_effort_norm = h._llm_effort_norm
    try:
        _LLM_EFFORT_LAST["v"] = _llm_effort_norm(v)
    except Exception:
        pass


def llm_opts_set(harness, request_id, temperature=None, seed=None, effort=None):
    h = harness
    _LLM_OPTS = h._LLM_OPTS
    _LLM_OPTS_LOCK = h._LLM_OPTS_LOCK
    _LLM_OPTS_MAX = h._LLM_OPTS_MAX
    _LLM_OPTS_TTL = h._LLM_OPTS_TTL
    _llm_effort_norm = h._llm_effort_norm
    time = h.time
    rid = str(request_id or "").strip()
    if not rid:
        return False
    try:
        with _LLM_OPTS_LOCK:
            now = time.time()
            if len(_LLM_OPTS) >= _LLM_OPTS_MAX:
                for _k in [k for k, v in _LLM_OPTS.items() if now - float(v.get("ts") or 0) > _LLM_OPTS_TTL]:
                    _LLM_OPTS.pop(_k, None)
                while len(_LLM_OPTS) >= _LLM_OPTS_MAX:
                    try:
                        _LLM_OPTS.pop(next(iter(_LLM_OPTS)))
                    except Exception:
                        break
            _LLM_OPTS[rid] = {"temperature": temperature, "seed": seed,
                              "effort": _llm_effort_norm(effort), "ts": now}
        return True
    except Exception:
        return False


def llm_opts_clear(harness, request_id):
    h = harness
    _LLM_OPTS = h._LLM_OPTS
    _LLM_OPTS_LOCK = h._LLM_OPTS_LOCK
    try:
        with _LLM_OPTS_LOCK:
            _LLM_OPTS.pop(str(request_id or ""), None)
    except Exception:
        pass


def llm_opts_get(harness, request_id=None):
    h = harness
    _LLM_OPTS = h._LLM_OPTS
    _LLM_OPTS_LOCK = h._LLM_OPTS_LOCK
    _LLM_OPTS_TTL = h._LLM_OPTS_TTL
    _llm_ctx_get = h._llm_ctx_get
    time = h.time
    rid = str(request_id if request_id is not None else (_llm_ctx_get("request_id") or ""))
    if not rid:
        return None
    try:
        with _LLM_OPTS_LOCK:
            _v = _LLM_OPTS.get(rid)
            if not _v:
                return None
            if time.time() - float(_v.get("ts") or 0) > _LLM_OPTS_TTL:
                _LLM_OPTS.pop(rid, None)
                return None
            return {"temperature": _v.get("temperature"), "seed": _v.get("seed"),
                    "effort": _v.get("effort") or ""}
    except Exception:
        return None


def llm_effective_opts(harness, temperature=None, seed=None):
    """Explicit args win; otherwise per-request options; otherwise defaults."""
    h = harness
    _llm_opts_get = h._llm_opts_get
    _o = _llm_opts_get() or {}
    _t = temperature if temperature is not None else _o.get("temperature")
    _s = seed if seed is not None else _o.get("seed")
    return (_t, _s)


def llm_effective_effort(harness, ):
    """EFFORT_CTX_V1: per-request effort only; never leak the previous request's value."""
    h = harness
    _llm_effort_norm = h._llm_effort_norm
    _llm_opts_get = h._llm_opts_get
    try:
        _o = _llm_opts_get()
        if _o is not None:
            return _llm_effort_norm(_o.get("effort"))
        return ""
    except Exception:
        return ""


def llm_apply_effort(harness, body, base="", model=""):
    """REASONING_EFFORT_V1: forward low/medium/high effort from the model menu to the provider."""
    h = harness
    _llm_effective_effort = h._llm_effective_effort
    try:
        eff = _llm_effective_effort()
        if not eff or not isinstance(body, dict):
            return ""
        _b = str(base or "").lower()
        if "openrouter.ai" in _b:
            body["reasoning"] = {"effort": eff}
        else:
            body["reasoning_effort"] = eff
        return eff
    except Exception:
        return ""


def llm_apply_opts(harness, body, temperature=None, seed=None, default_temp=None):
    """Put validated temperature/seed into an OpenAI-compatible body."""
    h = harness
    _llm_effective_opts = h._llm_effective_opts
    _t, _s = _llm_effective_opts(temperature, seed)
    if _t is not None:
        try:
            body["temperature"] = float(_t)
        except Exception:
            pass
    elif default_temp is not None:
        body["temperature"] = default_temp
    if _s is not None:
        try:
            body["seed"] = int(_s)
        except Exception:
            pass
    return (_t, _s)


def chat_llm_opts_validate(harness, body):
    """CHAT_OPTS_VALIDATE_V1: (temperature, seed, error). None means not requested."""
    h = harness
    if not isinstance(body, dict):
        return (None, None, None)
    _t = body.get("temperature")
    if _t is not None:
        if isinstance(_t, bool) or not isinstance(_t, (int, float)):
            return (None, None, "temperature mora biti broj u opsegu 0..1.5")
        _t = float(_t)
        if _t != _t or _t < 0.0 or _t > 1.5:
            return (None, None, "temperature van opsega 0..1.5")
    _s = body.get("seed")
    if _s is not None:
        if isinstance(_s, bool) or not isinstance(_s, int):
            return (None, None, "seed mora biti cijeli broj")
        if _s < -2147483648 or _s > 4294967295:
            return (None, None, "seed van opsega -2147483648..4294967295")
    return (_t, _s, None)


