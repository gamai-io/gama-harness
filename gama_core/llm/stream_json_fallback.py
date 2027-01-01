"""Extracted from gama_harness (gama_stream_json_fallback); live harness context resolved at call time."""


def stream_json_fallback(harness, r, model="", provider="", on_content=None, on_reason=None):
    """PROVIDER_NONSTREAM_FALLBACK_V1: if a provider ignores stream=True and returns a normal
    application/json completion, parse it instead of treating the response as an empty stream."""
    h = harness
    json = h.json
    log = h.log
    try:
        _hdr = getattr(r, "headers", None) or {}
        try:
            _ct = str(_hdr.get("Content-Type") or _hdr.get("content-type") or "").lower()
        except Exception:
            _ct = ""
        if "event-stream" in _ct:
            return None
        _txt = str(getattr(r, "text", "") or "").strip()
        if not _txt or _txt.startswith("data:"):
            return None
        _j = json.loads(_txt)
        if not isinstance(_j, dict):
            return None
        _ch = (_j.get("choices") or [{}])[0] or {}
        _msg = _ch.get("message") or {}
        _content = str(_msg.get("content") or "")
        _reason = str(_msg.get("reasoning_content") or "")
        _tcs = _msg.get("tool_calls") or []
        if not (_content or _reason or _tcs):
            return None
        if _content and on_content:
            try:
                on_content(_content)
            except Exception:
                pass
        if _reason and on_reason:
            try:
                on_reason(_reason)
            except Exception:
                pass
        _m = {"content": _content}
        if _reason:
            _m["reasoning_content"] = _reason
        if _tcs:
            _m["tool_calls"] = _tcs
        _u = _j.get("usage") or {}
        try:
            log("PROVIDER_NONSTREAM_FALLBACK_V1: model=%s provider=%s" % (str(model)[:60], str(provider)[:30]))
        except Exception:
            pass
        return {"ok": True, "message": _m, "via": model, "model": model, "provider": provider,
                "finish_reason": str(_ch.get("finish_reason") or ""),
                "usage": {"prompt_tokens": int(_u.get("prompt_tokens") or 0),
                          "completion_tokens": int(_u.get("completion_tokens") or 0),
                          "cost_usd": 0.0}}
    except Exception:
        return None


