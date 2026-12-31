"""Extracted from gama_harness (gama_fast_code_sister); live harness context resolved at call time."""


def fast_code_sister(harness, text, prefer="qwen", timeout=12):
    """FAST_CODE_LITELLM_V1 (21.10.2026): prvi poziv direktni LiteLLM deepseek (cilj <5s),
    pa fallback na sister_agent(prefer=qwen, kind=kod). Uvijek JEDAN poziv u datom trenutku
    (sekvencijalno) + hard cap. None = pusti normalan agent loop."""
    h = harness
    _litellm_code = h._litellm_code
    _strip_code_fence = h._strip_code_fence
    emit_event = h.emit_event
    llm_chat_stream = h.llm_chat_stream
    log = h.log
    os = h.os
    sister_agent = h.sister_agent
    threading = h.threading
    time = h.time
    _p = str(text or "").strip()
    if not _p:
        return None
    _t0 = time.time()
    try:
        _lr = _litellm_code(_p, timeout=float(os.environ.get("GAMA_FAST_CODE_TIMEOUT", "12")))
    except Exception as _e:
        _lr = {"ok": False, "err": str(_e)[:160]}
    if isinstance(_lr, dict) and _lr.get("budget_precheck"):
        return _lr
    if isinstance(_lr, dict) and _lr.get("ok") and _lr.get("code"):
        _say = str(_lr["code"])[:6000]
        _mdl = _lr.get("model") or "deepseek"
        try:  # FAST_CODE_STREAM_V1: emit litellm result so UI/SSE always gets text
            emit_event({"type": "gama_text", "text": _say})
        except Exception:
            pass
        return {"ok": True, "say": _say, "engine": "litellm:%s" % _mdl,
                "provider": "litellm:%s" % _mdl, "fastpath": "fast_code", "steps": 0,
                "trajectory": [], "litellm_ms": _lr.get("ms"),
                "total_ms": int((time.time() - _t0) * 1000)}
    try:
        log("FAST_CODE_LITELLM_V1 fallback=qwen err=%s ms=%d" % (str((_lr or {}).get("err") or "")[:140], int((time.time() - _t0) * 1000)))
    except Exception:
        pass
    try:  # FAST_CODE_LLM_V1: our model first (without sisters), then sister as final fallback
        _lr2 = llm_chat_stream([{"role": "system", "content": "Vrati SAMO kod (bez objasnjenja) za zadatak."},
                         {"role": "user", "content": _p}], timeout=25,
                         on_content=lambda _d: emit_event({"type": "gama_text", "text": _d}),
                         on_reason=lambda _d: emit_event({"type": "gama_reason", "text": _d}))
        _c2 = _strip_code_fence(str((_lr2.get("message") or {}).get("content") or ""))
        if _c2:
            return {"ok": True, "say": _c2[:6000], "engine": "llm:%s" % (_lr2.get("via") or "deepseek"),
                    "provider": "llm", "fastpath": "fast_code", "steps": 0, "trajectory": [],
                    "total_ms": int((time.time() - _t0) * 1000)}
    except Exception:
        pass
    _box = {}

    def _run():
        try:
            _box["r"] = sister_agent(_p, prefer=(prefer or "qwen"), kind="kod")
        except Exception as _e:
            _box["e"] = str(_e)[:160]

    try:
        _st = float(os.environ.get("GAMA_FAST_CODE_FALLBACK_TIMEOUT", "20") or 20)
    except Exception:
        _st = 20.0
    if _st < 60:
        log("ORPHAN_SISTER_V1: preskocena sestra (timeout %.0fs < 60s, moze pisati fajlove)" % _st, "warn")
        return None
    _th = threading.Thread(target=_run, daemon=True)
    _th.start()
    _th.join(_st)
    if _th.is_alive():
        log("ORPHAN_SISTER_V1: sestra jos radi poslije %.0fs — ishod se IGNORISE, "
            "ali njene izmjene fajlova mogu ostati" % _st, "warn")
        return None
    _r = _box.get("r")
    if not isinstance(_r, dict) or not _r.get("ok"):
        return None
    _out = str(_r.get("out") or "").strip()
    if not _out:
        return None
    _eng = str(_r.get("engine") or prefer)
    return {"ok": True, "say": _out[:6000], "engine": "sister:%s" % _eng,
            "provider": "sister:%s" % _eng, "fastpath": "fast_code", "steps": 0,
            "trajectory": [], "sister_tried": _r.get("tried"),
            "litellm_err": str((_lr or {}).get("err") or "")[:160],
            "total_ms": int((time.time() - _t0) * 1000)}


