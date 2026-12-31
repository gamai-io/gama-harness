"""Extracted from gama_harness (gama_sister_agent); live harness context resolved at call time."""


def sister_agent(harness, prompt, prefer="opencode", model="", kind=""):
    """Call a sister agent with AUTO-FALLBACK. SESTRA_FALLBACK_V1 + SISTER_KIND_V1 (by purpose)."""
    h = harness
    _SISTER_BY_KIND = h._SISTER_BY_KIND
    _SISTER_FALLBACK = h._SISTER_FALLBACK
    _cli_sister = h._cli_sister
    _sister_remote_map = h._sister_remote_map
    claude_ask = h.claude_ask
    json = h.json
    os = h.os
    re = h.re
    requests = h.requests
    time = h.time
    tool_codex = h.tool_codex
    tool_dsh = h.tool_dsh
    tool_opencode = h.tool_opencode
    tool_openhands = h.tool_openhands
    p = str(prompt or "")
    if not p.strip():
        return {"ok": False, "err": "no prompt"}
    try:
        _dl = time.time() + int(os.environ.get("GAMA_SISTER_BUDGET", "125") or 125)
    except Exception:
        _dl = time.time() + 125
    _plow = str(prompt or "").lower()
    _mentioned = [x for x in ("claude", "codex", "antigravity")
                  if re.search(r"(?i)\b(?:pitaj(?:te)?|upitaj(?:te)?|zamoli(?:te)?|posalji(?:te)?|sestra|agent|via)\b[^.\n]{0,40}\b" + (r"(?:antigravity|agy)" if x == "antigravity" else x) + r"\b", str(prompt or ""))
                  or re.search(r"(?i)^\s*(?:antigravity|agy|claude|codex)\s*[,:]", str(prompt or ""))]
    if not kind and prefer in _SISTER_BY_KIND:
        kind, prefer = prefer, ""
    _pref_eff = "" if str(prefer or "").strip().lower() in ("", "opencode") else str(prefer).strip().lower()
    if kind and kind in _SISTER_BY_KIND and not _pref_eff:
        order = list(_SISTER_BY_KIND[kind])
    elif (not _pref_eff) and _mentioned:
        order = _mentioned + [x for x in ("claude", "codex", "qwen") if x not in _mentioned]
    elif _pref_eff:
        order = list(_SISTER_FALLBACK.get(_pref_eff) or [_pref_eff])
    else:
        order = list(_SISTER_BY_KIND.get(kind) or _SISTER_FALLBACK.get("opencode") or ["opencode", "qwen", "codex", "claude"])
    try:  # SISTER_EXPLICIT_V1 (2026-10-31): eksplicitni agent ide PRVI (npr. agent=claude)
        _expl = str(prefer or "").strip().lower()
        if _expl == "opencode":
            _expl = ""
        if _expl in ("claude", "opencode", "codex", "openhands", "dsh", "gemini", "antigravity", "qwen", "kilo", "crush", "goose", "grok", "gemini-vertex", "vertex-gen", "pi"):
            order = [_expl] + [x for x in order if x != _expl]
    except Exception:
        pass
    tried = []
    for nm in order:
        try:
            _left = int(_dl - time.time())
            if _left < 6:
                tried.append("%s:skip_budget" % nm)
                break
            _base_to = int(os.environ.get("GAMA_SISTER_TIMEOUT", "90") or 90)
            # CODEX_SISTER_CAP_V1: codex max 55s so it can fall back to claude within budget
            _sto = min(_base_to, _left, 55 if nm == "codex" else (80 if nm == "claude" else (60 if nm == "antigravity" else 45)))
            if nm == "claude":
                r = claude_ask(p, timeout=_sto)
            elif nm == "opencode":
                r = tool_opencode(p, model or "")
            elif nm == "codex":
                r = tool_codex(p, timeout=_sto)
            elif nm == "antigravity":
                r = _cli_sister("antigravity", p, timeout=_sto)
            elif nm == "openhands":
                r = tool_openhands(p)
            elif nm == "dsh":
                r = tool_dsh(p)
            elif nm in ("gemini", "qwen", "kilo", "crush", "goose", "grok", "gemini-vertex", "vertex-gen", "pi"):
                r = _cli_sister(nm, p, timeout=_sto)
            else:
                continue
        except Exception as e:
            r = {"ok": False, "err": str(e)[:150]}
        txt = str(r.get("out") or r.get("answer") or r.get("say") or "").strip()
        tried.append("%s:%s" % (nm, "ok" if (r.get("ok") and txt) else "no"))
        if r.get("ok") and txt:
            _reng = str(r.get("engine") or nm)
            _rvia = str(r.get("via") or _reng)
            _ret = {"ok": True, "engine": _reng, "via": _rvia, "out": txt, "tried": tried}
            for _fk in ("fallback_from", "fallback_reason", "primary_engine", "skipped_primary"):
                if r.get(_fk):
                    _ret[_fk] = r.get(_fk)
            return _ret
    try:
        _rmap = _sister_remote_map()
        for nm in order:
            _rr = _rmap.get(nm)
            if not _rr:
                continue
            try:
                _u, _tk = _rr
                _body = json.dumps({"tool": "sister", "args": {"task": p, "agent": nm, "kind": kind}}).encode()
                _hdr = {"Content-Type": "application/json", "X-Token": _tk}
                _resp = requests.post(_u.rstrip("/") + "/mcp/call", data=_body, headers=_hdr, timeout=max(30, min(240, int(_dl - time.time()))))
                _j = _resp.json() if _resp.status_code == 200 else {}
                _res = _j.get("result") or {}
                _txt = str(_res.get("out") or _res.get("say") or "").strip()
                tried.append("%s@remote:%s" % (nm, "ok" if (_res.get("ok") and _txt) else "no"))
                if _res.get("ok") and _txt:
                    return {"ok": True, "engine": nm, "via": nm + "@remote", "out": _txt, "tried": tried}
            except Exception as _e:
                tried.append("%s@remote:err(%s)" % (nm, str(_e)[:40]))
    except Exception:
        pass
    return {"ok": False, "err": "svi sestrinski agenti pali", "tried": tried, "engine": prefer}


