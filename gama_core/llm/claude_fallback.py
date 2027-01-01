"""Extracted from gama_harness (_claude_fallback) into gama_core.llm.claude_fallback; live harness context resolved at call time."""


def _claude_fallback(harness, prompt, timeout=200):
    """CLAUDE_FALLBACK_V1: when Claude is limited — IMMEDIATELY another sister (qwen=DeepSeek is the fastest).
    Tasks that read a file/path are sent to codex/opencode (qwen non-interactive must not read files)."""
    h = harness
    _claude_limit_hit = h._claude_limit_hit
    _cli_sister = h._cli_sister
    _re = h._re
    log = h.log
    os = h.os
    time = h.time
    tool_codex = h.tool_codex
    tool_opencode = h.tool_opencode
    p = str(prompt or "")[:6000]
    # CLAUDE_FALLBACK_BUDGET_V1 (21.12.2026): ukupni fallback cap 50s; opencode prvi za pathy
    try:
        _fb_dl = time.time() + max(15, min(int(timeout or 50), 50))
    except Exception:
        _fb_dl = time.time() + 50
    _pathy = bool(_re.search(r"(/tmp/|workspace/|/opt/|/home/|/var/|[A-Za-z]:\\|"
                             r"\.(?:md|txt|py|json|ya?ml|csv|ts|tsx|js|go|rs|sh|sql)\b)", p, _re.I))
    order = ["opencode", "codex", "qwen"] if _pathy else ["qwen", "codex", "opencode"]
    _tried = []
    for nm in order:
        _left_fb = int(_fb_dl - time.time())
        if _left_fb < 5:
            _tried.append("%s:budget" % nm)
            break
        _t = time.time()
        try:
            if nm == "qwen":
                r = _cli_sister("qwen", p, timeout=min(_left_fb, 30))
            elif nm == "codex":
                r = tool_codex(p, timeout=min(_left_fb, 20))
            else:
                r = tool_opencode(p, timeout=max(5, _left_fb))
        except Exception as e:
            r = {"ok": False, "err": str(e)[:150]}
        txt = str((r or {}).get("out") or (r or {}).get("answer") or "").strip()
        _ms = int((time.time() - _t) * 1000)
        if r and r.get("ok") and txt and not _claude_limit_hit(txt):
            log("CLAUDE_FALLBACK_V1 reason=session_limit -> %s ok in %dms (tried=%s)" % (
                nm, _ms, ",".join(_tried + ["%s:ok" % nm])))
            return {"ok": True, "answer": txt[:int(os.environ.get("GAMA_CLAUDE_SAY_MAX", "16000"))],
                    "engine": nm, "via": "claude-limit->%s" % nm, "fallback_from": "claude",
                    "fallback_reason": "session_limit", "fallback_engine": nm,
                    "fallback_ms": _ms, "fallback_tried": _tried + ["%s:ok" % nm]}
        _tried.append("%s:%s" % (nm, "limit" if _claude_limit_hit(txt) else ("no" if not txt else "err")))
    log("CLAUDE_FALLBACK_V1 reason=session_limit -> svi pali (tried=%s)" % ",".join(_tried), "warn")
    return {"ok": False, "err": "claude limit; fallback pali: %s" % ",".join(_tried),
            "fallback_from": "claude", "fallback_reason": "session_limit", "fallback_tried": _tried}

