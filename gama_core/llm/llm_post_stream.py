"""Extracted from gama_harness (gama_llm_post_stream); live harness context resolved at call time."""


def llm_post_stream(harness, url, body, headers, timeout):
    """STREAM variant of **LLM_POST_SEED_FALLBACK_V1**."""
    h = harness
    _http_hook_response = h._http_hook_response
    _json_ctrl_sanitize = h._json_ctrl_sanitize
    _llm_400_dump = h._llm_400_dump
    _reason_fix_msgs = h._reason_fix_msgs
    log = h.log
    requests = h.requests
    time = h.time
    body = _json_ctrl_sanitize(body)
    _hrs = _http_hook_response(url, body, headers)
    if _hrs is not None:
        return _hrs
    try:
        r = requests.post(url, json=body, headers=headers, stream=True, timeout=timeout)
    except Exception as _e0:
        _s0 = str(_e0).lower()
        if any(x in _s0 for x in ("timeout", "timed out", "connection", "reset", "aborted", "eof", "ssl", "max retries", "temporarily", "name resolution", "getaddrinfo")):
            r = None
            _last_es = _e0
            try:
                _dls = time.time() + float(timeout if not isinstance(timeout, tuple) else timeout[1])
            except Exception:
                _dls = time.time() + 60.0
            for _ai1 in range(3):  # LLM_NET_RETRY3_V1: retries only while inside deadline
                try:
                    _rems = _dls - time.time()
                    if _rems <= 2:
                        break
                    time.sleep(min(1.5 * (2 ** _ai1), max(0.1, _rems - 1)))
                    if time.time() >= _dls - 1:
                        break
                    try:
                        _rt = max(5.0, min(120.0, _dls - time.time()))
                        _t2 = (timeout[0], _rt) if isinstance(timeout, tuple) else _rt
                    except Exception:
                        _t2 = (10, 30)
                    try:
                        log("LLM_NET_RETRY_V1: stream attempt %d/3 after %s (timeout=%s)" % (_ai1 + 1, str(_last_es)[:80], _t2), "warn")
                    except Exception:
                        pass
                    r = requests.post(url, json=body, headers=headers, stream=True, timeout=_t2)
                    break
                except Exception as _ers:
                    _last_es = _ers
            if r is None:
                raise _last_es
        else:
            raise
    try:  # MEDIA_PAYLOAD_RECOVERY_V1: stream variant
        _mst_s = int(getattr(r, "status_code", 0) or 0)
        if _mst_s in (400, 413) and isinstance(body, dict) and isinstance(body.get("messages"), list):
            import gama_media_recovery as _MR1
            _mbt_s = str(getattr(r, "text", "") or "")
            if _MR1.is_media_limit_error(_mst_s, _mbt_s):
                _mrp_s = _MR1.recover_payload(body["messages"], status_code=_mst_s, body_text=_mbt_s, keep_last=1)
                if _mrp_s.get("recovered"):
                    _bmm_s = dict(body)
                    _bmm_s["messages"] = _mrp_s["messages"]
                    log("MEDIA_PAYLOAD_RECOVERY_V1: removed=%s saved=%s bytes (stream %s)" % (
                        _mrp_s.get("removed"), _mrp_s.get("saved_bytes"), str(url)[:90]))
                    try:
                        r.close()
                    except Exception:
                        pass
                    r = requests.post(url, json=_bmm_s, headers=headers, stream=True, timeout=timeout)
    except Exception:
        pass
    try:
        if int(getattr(r, "status_code", 0) or 0) == 400:
            _rtxt = str(getattr(r, "text", "") or "")
            _llm_400_dump(url, body, r)
            if "reasoning_content" in _rtxt and isinstance(body, dict) and isinstance(body.get("messages"), list):
                try:
                    r.close()
                except Exception:
                    pass
                _b2r = dict(body)
                _b2r["messages"] = [dict(_x) if isinstance(_x, dict) else _x for _x in (body.get("messages") or [])]
                _reason_fix_msgs(_b2r)
                log("LLM_REASONING_RETRY_V1: retry sa reasoning_content (%s)" % str(url)[:80])
                r = requests.post(url, json=_b2r, headers=headers, stream=True, timeout=timeout)
    except Exception:
        pass
    try:
        if int(getattr(r, "status_code", 0) or 0) == 400 and isinstance(body, dict) and ("seed" in body):
            _b2 = dict(body)
            _b2.pop("seed", None)
            log("LLM_SEED_UNSUPPORTED_V1: retry stream bez seed (%s)" % str(url)[:80])
            try:
                r.close()
            except Exception:
                pass
            r = requests.post(url, json=_b2, headers=headers, stream=True, timeout=timeout)
    except Exception:
        pass
    try:
        r.encoding = "utf-8"
    except Exception:
        pass
    return r


