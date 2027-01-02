"""ROUTE_TRACE_V1: pure-stdlib, context-safe provider routing trace.

Collects sanitized per-attempt metadata for a single LLM request (sync, stream and
models_map paths) using contextvars copy-on-write state so concurrent threads/tasks
do not bleed into each other.  No external dependencies and no secrets/URL query/
userinfo are ever retained.
"""
import contextvars
import json
import re
import threading
from urllib.parse import urlsplit, urlunsplit

_MAX_ATTEMPTS = 20
_MAX_PROVIDER = 120
_MAX_MODEL = 100
_MAX_REASON = 160
_MAX_STAGE = 24

_TRACE = contextvars.ContextVar("gama_llm_route_trace", default=None)
_DEPTH = contextvars.ContextVar("gama_llm_route_trace_depth", default=0)
_LAST_LOCK = threading.Lock()
_LAST_SUMMARY = None

_SECRET_KV_RE = re.compile(
    r"(?i)((?:api[_-]?key|apikey|access[_-]?token|token|secret|password|passwd|authorization|auth|key)[\"']?\s*[:=]\s*[\"']?)([^&\s\"',;]+)")
_BEARER_RE = re.compile(r"(?i)\b(bearer)\s+[^\s,;]+")
_KEYLIKE_RE = re.compile(r"(?i)\b(?:sk|ak|pk|rk|ghp|gho|ghs|ghu|xoxb|xoxp|xoxa|re)[-_][A-Za-z0-9_\-]{6,}\b")


def _clean_text(value, max_len=200):
    try:
        s = "" if value is None else str(value)
    except Exception:
        s = ""
    s = s.replace("\x00", "")
    s = "".join(ch if (ch >= " " or ch in "\t") else " " for ch in s)
    s = " ".join(s.split())
    try:
        s = _BEARER_RE.sub(lambda m: m.group(1) + " <redacted>", s)
        s = _SECRET_KV_RE.sub(lambda m: m.group(1) + "<redacted>", s)
        s = _KEYLIKE_RE.sub("<redacted>", s)
    except Exception:
        pass
    if len(s) > max_len:
        s = s[:max_len]
    return s


def _sanitize_endpoint(value, max_len=_MAX_PROVIDER):
    """Sanitize provider name/base URL: drop credentials, userinfo, query, fragment and tokens."""
    try:
        s = "" if value is None else str(value)
    except Exception:
        s = ""
    s = s.replace("\x00", "").strip()
    if not s:
        return ""
    if "://" in s:
        try:
            p = urlsplit(s)
            if p.scheme and p.netloc:
                host = p.hostname or ""
                port = ""
                try:
                    if p.port:
                        port = ":%d" % int(p.port)
                except Exception:
                    port = ""
                if ":" in host and not host.startswith("["):
                    host = "[" + host + "]"
                path = p.path or ""
                s = urlunsplit((p.scheme, host + port, path, "", ""))
        except Exception:
            try:
                s = re.sub(r"(?i)(://)[^/@\s]+@", r"\1", s)
                s = s.split("?", 1)[0].split("#", 1)[0]
            except Exception:
                pass
    else:
        # Non-URL label: never keep key=value / bearer-looking fragments.
        try:
            s = s.split("?", 1)[0]
        except Exception:
            pass
    s = _clean_text(s, max_len)
    # Never leak anything that still looks like a key assignment.
    s = s.replace(" ", "_")
    return s[:max_len]


def _sanitize_model(value):
    try:
        s = "" if value is None else str(value)
    except Exception:
        s = ""
    s = _clean_text(s, _MAX_MODEL)
    return s


def _sanitize_stage(value):
    try:
        s = "" if value is None else str(value)
    except Exception:
        s = ""
    s = re.sub(r"[^A-Za-z0-9_.:-]", "_", s)[:_MAX_STAGE]
    return s


def _sanitize_reason(value):
    return _clean_text(value, _MAX_REASON)


def _sanitize_status(value):
    if value is None:
        return None
    try:
        if isinstance(value, bool):
            return int(value)
        return int(value)
    except Exception:
        return None


def _new_state():
    return {
        "attempts": (),
        "attempts_total": 0,
        "failures": 0,
        "fallbacks": 0,
        "total_ms": 0,
        "models": frozenset(),
        "providers": frozenset(),
    }


def _summary_from_state(st):
    attempts = [dict(a) for a in (st.get("attempts") or ())]
    totals = {
        "attempts": int(st.get("attempts_total") or 0),
        "failures": int(st.get("failures") or 0),
        "fallbacks": int(st.get("fallbacks") or 0),
        "total_ms": int(st.get("total_ms") or 0),
        "models": sorted(st.get("models") or ()),
        "providers": sorted(st.get("providers") or ()),
    }
    return {
        "attempts": attempts,
        "totals": totals,
        "failures": totals["failures"],
        "fallbacks": totals["fallbacks"],
        "total_ms": totals["total_ms"],
        "models": list(totals["models"]),
        "providers": list(totals["providers"]),
    }


def _empty_summary():
    return _summary_from_state(_new_state())


def _store_last(sm):
    global _LAST_SUMMARY
    try:
        with _LAST_LOCK:
            _LAST_SUMMARY = json.loads(json.dumps(sm, ensure_ascii=False))
    except Exception:
        try:
            with _LAST_LOCK:
                _LAST_SUMMARY = sm
        except Exception:
            pass


def reset_trace():
    """Start a fresh trace for the current context/request."""
    try:
        _TRACE.set(_new_state())
        _DEPTH.set(0)
        _store_last(_empty_summary())
    except Exception:
        pass


def begin_request():
    """Nested-request aware reset. Returns current depth (1 = outermost)."""
    try:
        d = int(_DEPTH.get() or 0)
        if d <= 0:
            try:
                _TRACE.set(_new_state())
            except Exception:
                pass
        _DEPTH.set(d + 1)
        return d + 1
    except Exception:
        return 0


def record_attempt(provider, model, ok, status=None, reason="", latency_ms=0,
                   fallback_from=None, stage=""):
    """Append one sanitized provider attempt. Never raises, caps stored attempts."""
    try:
        prev = _TRACE.get()
        if not isinstance(prev, dict):
            prev = _new_state()
        try:
            lat = int(float(latency_ms or 0))
        except Exception:
            lat = 0
        if lat < 0:
            lat = 0
        prov_s = _sanitize_endpoint(provider)
        model_s = _sanitize_model(model)
        fb_s = _sanitize_endpoint(fallback_from) if fallback_from not in (None, "") else None
        total_n = int(prev.get("attempts_total") or 0) + 1
        rec = {
            "attempt": total_n,
            "provider": prov_s,
            "model": model_s,
            "ok": bool(ok),
            "status": _sanitize_status(status),
            "reason": _sanitize_reason(reason),
            "latency_ms": lat,
            "fallback_from": fb_s,
            "stage": _sanitize_stage(stage),
        }
        attempts = list(prev.get("attempts") or ())
        attempts.append(rec)
        if len(attempts) > _MAX_ATTEMPTS:
            attempts = attempts[-_MAX_ATTEMPTS:]
        models = set(prev.get("models") or ())
        if model_s:
            models.add(model_s)
        providers = set(prev.get("providers") or ())
        if prov_s:
            providers.add(prov_s)
        new_st = {
            "attempts": tuple(attempts),
            "attempts_total": total_n,
            "failures": int(prev.get("failures") or 0) + (0 if ok else 1),
            "fallbacks": int(prev.get("fallbacks") or 0) + (1 if fb_s else 0),
            "total_ms": int(prev.get("total_ms") or 0) + lat,
            "models": frozenset(models),
            "providers": frozenset(providers),
        }
        _TRACE.set(new_st)
        _store_last(_summary_from_state(new_st))
    except Exception:
        pass



def mark_last_failure(reason="", status=None):
    """Mark the most recent stored attempt as failed (e.g. HTTP 200 but empty/failed stream)."""
    try:
        prev = _TRACE.get()
        if not isinstance(prev, dict):
            return
        attempts = list(prev.get("attempts") or ())
        if not attempts:
            return
        last = dict(attempts[-1])
        if not last.get("ok"):
            return
        last["ok"] = False
        if status is not None:
            last["status"] = _sanitize_status(status)
        if reason:
            last["reason"] = _sanitize_reason(reason)
        attempts[-1] = last
        new_st = {
            "attempts": tuple(attempts),
            "attempts_total": int(prev.get("attempts_total") or 0),
            "failures": int(prev.get("failures") or 0) + 1,
            "fallbacks": int(prev.get("fallbacks") or 0),
            "total_ms": int(prev.get("total_ms") or 0),
            "models": prev.get("models") or frozenset(),
            "providers": prev.get("providers") or frozenset(),
        }
        _TRACE.set(new_st)
        _store_last(_summary_from_state(new_st))
    except Exception:
        pass


def snapshot():
    """Current context trace snapshot (sanitized attempts list + totals)."""
    try:
        st = _TRACE.get()
        if not isinstance(st, dict):
            st = _new_state()
        return _summary_from_state(st)
    except Exception:
        return _empty_summary()


def summary():
    """Sanitized summary of current trace: attempts list + totals."""
    try:
        return snapshot()
    except Exception:
        return _empty_summary()


def last_summary():
    """Last trace summary recorded anywhere in this process (for /telemetry)."""
    try:
        with _LAST_LOCK:
            sm = _LAST_SUMMARY
        if isinstance(sm, dict):
            return json.loads(json.dumps(sm, ensure_ascii=False))
        return summary()
    except Exception:
        try:
            return summary()
        except Exception:
            return _empty_summary()


def should_log(sm=None):
    try:
        t = (sm if isinstance(sm, dict) else summary()).get("totals") or {}
        return int(t.get("attempts") or 0) > 1 or int(t.get("failures") or 0) > 0
    except Exception:
        return False


def format_log(sm=None):
    """Single structured log line: LLM_ROUTE_TRACE_V1 attempts=.. failures=.. total_ms=.. path=.. summary=.."""
    try:
        sm = sm if isinstance(sm, dict) else summary()
        t = sm.get("totals") or {}
        attempts = sm.get("attempts") or []
        path_bits = []
        for a in attempts:
            prov = str(a.get("provider") or "?")
            mdl = str(a.get("model") or "?")
            st = a.get("status")
            tag = "ok" if a.get("ok") else ("http%s" % st if st is not None else "fail")
            bit = "%s/%s[%s]" % (prov, mdl, tag)
            if a.get("fallback_from"):
                bit = "from=%s->%s" % (a.get("fallback_from"), bit)
            path_bits.append(bit)
        path = "->".join(path_bits) if path_bits else "none"
        path = _clean_text(path, 400).replace(" ", "_")
        try:
            js = json.dumps(sm, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        except Exception:
            js = "{}"
        js = _clean_text(js, 3600)
        return "LLM_ROUTE_TRACE_V1 attempts=%d failures=%d total_ms=%d path=%s summary=%s" % (
            int(t.get("attempts") or 0), int(t.get("failures") or 0),
            int(t.get("total_ms") or 0), path, js)
    except Exception:
        return "LLM_ROUTE_TRACE_V1 attempts=0 failures=0 total_ms=0 path=none summary={}"


def publish(harness=None):
    """Persist the current trace as last trace and on harness._LLM_CTX.tl_route_trace if present."""
    sm = summary()
    _store_last(sm)
    try:
        if harness is not None:
            ctx = getattr(harness, "_LLM_CTX", None)
            if ctx is not None and hasattr(ctx, "tl_route_trace"):
                setattr(ctx, "tl_route_trace", json.loads(json.dumps(sm, ensure_ascii=False)))
    except Exception:
        pass
    return sm


def end_request(harness=None):
    """Close nested request; publish and log one structured line for outer request if needed."""
    try:
        d = int(_DEPTH.get() or 0)
        d2 = d - 1 if d > 0 else 0
        _DEPTH.set(d2)
        if d2 > 0:
            return summary()
        sm = publish(harness)
        if should_log(sm):
            try:
                lf = getattr(harness, "log", None) if harness is not None else None
                if callable(lf):
                    lf(format_log(sm))
            except Exception:
                pass
        return sm
    except Exception:
        try:
            return summary()
        except Exception:
            return _empty_summary()
