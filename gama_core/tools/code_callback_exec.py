"""Batch 197: server-side llm() callback for subprocess code_mode scripts (llm-only)."""
from __future__ import annotations

_ALLOWED = {"prompt", "system", "model", "timeout_s"}


def _bad(status, msg):
    return status, {"ok": False, "err": str(msg)[:240]}


def code_callback_exec(harness, tok, path="/callbacks/llm", body=None, info=None, method=None):
    """Execute an authorized code-mode script callback; returns (http_status, payload)."""
    h = harness
    try:
        if method is not None and str(method).upper() != "POST":
            return _bad(403, "callbacks require POST")
        if str(path or "") != "/callbacks/llm":
            return _bad(403, "callback not allowed: %s" % str(path or "")[:80])
        if not isinstance(body, dict):
            return _bad(400, "body must be a JSON object")
        extra = [k for k in body.keys() if k not in _ALLOWED]
        if extra:
            return _bad(400, "unexpected callback argument: %s" % str(extra[0])[:60])
        # Validate args before consuming callback quota.
        prompt = str(body.get("prompt") if body.get("prompt") is not None else "")
        if len(prompt) > 8000:
            return _bad(400, "prompt too long (max 8000)")
        sys_v = body.get("system")
        if sys_v is not None and len(str(sys_v)) > 4000:
            return _bad(400, "system too long (max 4000)")
        model_v = body.get("model")
        if model_v is not None and len(str(model_v)) > 80:
            return _bad(400, "model too long (max 80)")
        raw_to = body.get("timeout_s")
        try:
            tmo_in = float(raw_to) if raw_to is not None else 30.0
            if tmo_in <= 0 or tmo_in != tmo_in:
                return _bad(400, "invalid timeout_s")
        except Exception:
            return _bad(400, "invalid timeout_s")
        try:
            if bool(getattr(h, "_external_profile")()):
                return _bad(403, "callbacks not available in external profile")
        except Exception:
            return _bad(403, "callbacks profile check failed")
        _toks = h._NT3_CODE_TOKENS
        _lock = h._NT3_CODE_TOK_LOCK
        _t = str(tok or "").strip()
        if not _t:
            return _bad(403, "code_mode token invalid")
        try:
            _now = float(h.time.time())
        except Exception:
            import time as _time
            _now = _time.time()
        with _lock:
            rec = _toks.get(_t)
            if not isinstance(rec, dict):
                return _bad(403, "code_mode token invalid")
            try:
                if float(rec.get("exp") or 0) <= _now:
                    _toks.pop(_t, None)
                    return _bad(403, "code_mode token expired")
            except Exception:
                return _bad(403, "code_mode token invalid")
            if "llm" not in (rec.get("callbacks") or []):
                return _bad(403, "llm callback not enabled for this token")
            _rawmax = rec.get("cb_max", 8)
            try:
                cb_max = int(_rawmax if _rawmax is not None else 8)
            except Exception:
                cb_max = 8
            if cb_max < 0:
                cb_max = 0
            try:
                cb_used = int(rec.get("cb_used") or 0)
            except Exception:
                cb_used = 0
            if cb_used >= cb_max:
                return _bad(429, "code_mode callback limit reached (%d)" % cb_max)
            rec["cb_used"] = cb_used + 1
            sid = str(rec.get("sid") or "")
            owner_tok = str(rec.get("owner_tok") or "")
            exp = float(rec.get("exp") or _now)
        rem = max(0.05, exp - _now)
        tmo = max(0.05, min(120.0, tmo_in, max(0.05, rem - 0.5)))
        try:
            from gama_core.agent.code_mode_callbacks import make_llm_callback as _mk
            cb = _mk(h)
            _ctok_sid = None
            _ctok_own = None
            try:
                _v_sid = getattr(h, "_CUR_SID_V", None)
                if _v_sid is not None:
                    _ctok_sid = _v_sid.set(sid or "")
            except Exception:
                _ctok_sid = None
            try:
                _v_own = getattr(h, "_CUR_TOKEN_V", None)
                if _v_own is not None:
                    _ctok_own = _v_own.set(owner_tok or "")
            except Exception:
                _ctok_own = None
            try:
                res = cb(prompt=prompt, system=sys_v, model=model_v, timeout_s=tmo)
            finally:
                try:
                    if _ctok_sid is not None:
                        h._CUR_SID_V.reset(_ctok_sid)
                except Exception:
                    pass
                try:
                    if _ctok_own is not None:
                        h._CUR_TOKEN_V.reset(_ctok_own)
                except Exception:
                    pass
            if not isinstance(res, dict):
                res = {"ok": True, "result": res}
            return 200, res
        except Exception as e:
            return _bad(500, "llm callback: %s: %s" % (type(e).__name__, str(e)[:160]))
    except Exception as e:
        return _bad(500, "callback: %s: %s" % (type(e).__name__, str(e)[:160]))
