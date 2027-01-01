"""Extracted from gama_harness (gama_oc_ask); live harness context resolved at call time."""


def oc_ask(harness, text, sid, timeout=None, model=None):
    """Posalji poruku TOPLOM opencode serveru na :4096 (puna moc: MCP, SQL, HC, memorija).
    MODEL_CHAIN_V1: deepseek (primarni) -> gemini (fallback)."""
    h = harness
    _OC_ACTIVE = h._OC_ACTIVE
    _OC_ACTIVE_BY_SID = h._OC_ACTIVE_BY_SID
    _OC_ACTIVE_LOCK = h._OC_ACTIVE_LOCK
    _OC_ACTIVE_SID = h._OC_ACTIVE_SID
    _OC_BASE = h._OC_BASE
    _OC_SERIAL = h._OC_SERIAL
    _oc_session = h._oc_session
    emit_gama = h.emit_gama
    log = h.log
    os = h.os
    requests = h.requests
    if timeout is None:
        timeout = int(os.environ.get("GAMA_OC_TIMEOUT", "90"))  # OC_TIMEOUT_V1
    if requests is None:
        return None
    _chain = [model] if model else [
        {"providerID": "deepseek", "modelID": "deepseek-flash"},
        {"providerID": "gemini", "modelID": "gemini-3.1-flash-lite"},
    ]
    oid = None
    _last = ""
    try:
        oid = _oc_session(sid)
        _OC_ACTIVE[0] = oid
        _OC_ACTIVE_SID[0] = str(sid or "")
        try:
            with _OC_ACTIVE_LOCK:
                _OC_ACTIVE_BY_SID[str(sid or "")] = oid
        except Exception:
            pass
        emit_gama("🟢 opencode sesija %s" % oid[-8:])
        for _mdl in _chain:
            body = {"parts": [{"type": "text", "text": str(text)}], "model": _mdl}
            try:
                with _OC_SERIAL:
                    r = requests.post(_OC_BASE + "/session/%s/message" % oid,
                                      json=body, timeout=timeout)
                j = r.json() or {}
                _err = (j.get("info") or {}).get("error")
                out = ""
                for p in (j.get("parts") or []):
                    if p.get("type") == "text":
                        out += (p.get("text") or "")
                out = out.strip()
                if out:
                    _say_max = int(os.environ.get("GAMA_OC_SAY_MAX", "16000"))  # C5_SAY_CAP_FIX
                    return {"ok": True, "say": out[:_say_max], "steps": 1, "engine": "opencode-server",
                            "model": "%s/%s" % (_mdl.get("providerID"), _mdl.get("modelID")),
                            "trajectory": [{"tool": "opencode", "args": {"sid": oid}, "ok": True}]}
                _last = str(_err or "prazno")[:120]
                log("oc_ask model %s/%s bez teksta (%s)" % (_mdl.get("providerID"), _mdl.get("modelID"), _last))
            except Exception as _me:
                _last = str(_me)[:120]
                log("oc_ask model %s greska: %s" % (_mdl.get("modelID"), _last))
        return None
    except Exception as e:
        log("oc_ask greska: %s" % str(e)[:200], "error")
        return None
    finally:
        try:
            with _OC_ACTIVE_LOCK:
                if _OC_ACTIVE_BY_SID.get(str(sid or "")) == oid:
                    _OC_ACTIVE_BY_SID.pop(str(sid or ""), None)
            if _OC_ACTIVE_SID[0] == str(sid or ""):
                _OC_ACTIVE[0] = None
                _OC_ACTIVE_SID[0] = None
        except Exception:
            pass


