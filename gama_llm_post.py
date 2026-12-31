"""Extracted from gama_harness (gama_llm_post); live harness context resolved at call time."""


def llm_post(harness, url, body, headers, timeout):
    """LLM_POST_SEED_FALLBACK_V1: send optional seed; if a provider rejects it
    with HTTP 400, retry exactly once without seed (same temperature)."""
    h = harness
    _http_hook_response = h._http_hook_response
    _json_ctrl_sanitize = h._json_ctrl_sanitize
    _llm_400_dump = h._llm_400_dump
    _reason_fix_msgs = h._reason_fix_msgs
    log = h.log
    requests = h.requests
    time = h.time
    body = _json_ctrl_sanitize(body)
    _hr0 = _http_hook_response(url, body, headers)
    if _hr0 is not None:
        return _hr0
    # MEDIA_PAYLOAD_RECOVERY_V1 (OpenCode 2.4.6 parity)
    try:
        _mp0 = None
    except Exception:
        _mp0 = None
    try:
        r = requests.post(url, json=body, headers=headers, timeout=timeout)
    except Exception as _e0:
        _s0 = str(_e0).lower()
        if any(x in _s0 for x in ("timeout", "timed out", "connection", "reset", "aborted", "eof", "ssl", "max retries", "temporarily", "name resolution", "getaddrinfo")):
            r = None
            _last_e0 = _e0
            try:
                _dl0 = time.time() + float(timeout if not isinstance(timeout, tuple) else timeout[1])
            except Exception:
                _dl0 = time.time() + 60.0
            for _ai0 in range(3):  # LLM_NET_RETRY3_V1: retries only while inside deadline
                try:
                    _rem0 = _dl0 - time.time()
                    if _rem0 <= 2:
                        break
                    time.sleep(min(1.5 * (2 ** _ai0), max(0.1, _rem0 - 1)))
                    if time.time() >= _dl0 - 1:
                        break
                    try:
                        _t2 = max(5.0, min(90.0, _dl0 - time.time())) if not isinstance(timeout, tuple) else (timeout[0], max(5.0, min(90.0, _dl0 - time.time())))
                    except Exception:
                        _t2 = 30.0
                    try:
                        log("LLM_NET_RETRY_V1: attempt %d/3 after %s (timeout=%s)" % (_ai0 + 1, str(_last_e0)[:80], _t2), "warn")
                    except Exception:
                        pass
                    r = requests.post(url, json=body, headers=headers, timeout=_t2)
                    break
                except Exception as _er0:
                    _last_e0 = _er0
            if r is None:
                raise _last_e0
        else:
            raise
    try:  # MEDIA_PAYLOAD_RECOVERY_V1: trim older inline media and retry once on 413/400 media errors
        _mst = int(getattr(r, "status_code", 0) or 0)
        if _mst in (400, 413) and isinstance(body, dict) and isinstance(body.get("messages"), list):
            import gama_media_recovery as _MR0
            _mbt = str(getattr(r, "text", "") or "")
            if _MR0.is_media_limit_error(_mst, _mbt):
                _mrp = _MR0.recover_payload(body["messages"], status_code=_mst, body_text=_mbt, keep_last=1)
                if _mrp.get("recovered"):
                    _bmm = dict(body)
                    _bmm["messages"] = _mrp["messages"]
                    log("MEDIA_PAYLOAD_RECOVERY_V1: removed=%s saved=%s bytes (non-stream %s)" % (
                        _mrp.get("removed"), _mrp.get("saved_bytes"), str(url)[:90]))
                    r = requests.post(url, json=_bmm, headers=headers, timeout=timeout)
    except Exception:
        pass
    if int(getattr(r, "status_code", 0) or 0) == 400:
        _llm_400_dump(url, body, r)
        _rtxt0 = str(getattr(r, "text", "") or "")
        if "reasoning_content" in _rtxt0 and isinstance(body, dict) and isinstance(body.get("messages"), list):
            _b2rn = dict(body)
            _b2rn["messages"] = [dict(_x) if isinstance(_x, dict) else _x for _x in (body.get("messages") or [])]
            _reason_fix_msgs(_b2rn)
            log("LLM_REASONING_RETRY_V1: retry bez stream (%s)" % str(url)[:80])
            r = requests.post(url, json=_b2rn, headers=headers, timeout=timeout)
    try:
        if int(getattr(r, "status_code", 0) or 0) == 400 and isinstance(body, dict) and ("seed" in body):
            _b2 = dict(body)
            _b2.pop("seed", None)
            log("LLM_SEED_UNSUPPORTED_V1: retry bez seed (%s)" % str(url)[:80])
            r = requests.post(url, json=_b2, headers=headers, timeout=timeout)
        # _LLM_TOOLS_400_FALLBACK_V1 (2026-11-03): vLLM 400 na tool payloadu -> plain chat retry.
        if int(getattr(r, "status_code", 0) or 0) == 400 and isinstance(body, dict) and body.get("tools"):
            _b3 = dict(body)
            _b3.pop("tools", None)
            _b3.pop("tool_choice", None)
            log("LLM_TOOLS_400_FALLBACK_V1: retry bez tools (%s)" % str(url)[:80])
            r = requests.post(url, json=_b3, headers=headers, timeout=timeout)
            if int(getattr(r, "status_code", 0) or 0) == 400:
                _llm_400_dump(str(url) + "?fallback", _b3, r)
            if int(getattr(r, "status_code", 0) or 0) == 400 and "Invalid control character" in (getattr(r, "text", "") or ""):
                _msgs = _b3.get("messages") or []
                _lastu = None
                for _m in reversed(_msgs):
                    if isinstance(_m, dict) and str(_m.get("role")) == "user":
                        _lastu = str(_m.get("content") or "")
                        break
                if _lastu:
                    _b4 = {"model": _b3.get("model"), "messages": [{"role": "user", "content": _lastu}],
                           "temperature": _b3.get("temperature", 0.2)}
                    if _b3.get("max_tokens"):
                        _b4["max_tokens"] = _b3["max_tokens"]
                    log("LLM_400_LASTUSER_FALLBACK_V1: retry samo user (%s)" % str(url)[:80])
                    r = requests.post(url, json=_b4, headers=headers, timeout=timeout)
    except Exception:
        pass
    try:
        r.encoding = "utf-8"
    except Exception:
        pass
    return r


