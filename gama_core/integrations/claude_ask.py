"""Extracted from gama_harness (gama_claude_ask); live harness context resolved at call time."""


def claude_ask(harness, prompt, timeout=200):
    """CLAUDE_CHAIN_V1 + CLAUDE_LIMIT_FALLBACK_V1: (1) LOCAL claude CLI, (2) remote1 gama-claude-api :8066,
    (3) fallback. If Claude returns session-limit/quota -> IMMEDIATELY fallback (qwen/codex/opencode), without waiting."""
    h = harness
    SSH = h.SSH
    _CLAUDE_LIMIT_STATE = h._CLAUDE_LIMIT_STATE
    _claude_fallback = h._claude_fallback
    _claude_limit_hit = h._claude_limit_hit
    _claude_mark_limit = h._claude_mark_limit
    json = h.json
    log = h.log
    os = h.os
    time = h.time
    p = str(prompt)[:6000]
    _t0 = time.time()
    # CLAUDE_FAILOVER_DRILL_V1: GAMA_CLAUDE_FORCE_LIMIT=1 => vjezba failovera (Claude se preskace).
    # Default OFF; used to verify that the QUOTA limit path really routes to qwen/codex/opencode.
    if str(os.environ.get("GAMA_CLAUDE_FORCE_LIMIT", "0")).strip().lower() in ("1", "true", "on", "yes"):
        _fb = _claude_fallback(p, timeout)
        _fb.update({"primary_engine": "claude", "fallback_from": "claude",
                    "fallback_reason": "session_limit(drill)", "forced_drill": True,
                    "ms": int((time.time() - _t0) * 1000)})
        log("CLAUDE_FALLBACK_V1 reason=session_limit(drill) -> %s ms=%d" % (_fb.get("engine"), _fb["ms"]))
        return _fb
    if float(_CLAUDE_LIMIT_STATE.get("until") or 0) > time.time():
        _fb = _claude_fallback(p, timeout)
        _fb["primary_engine"] = "claude"
        _fb["skipped_primary"] = "claude"
        _fb["ms"] = int((time.time() - _t0) * 1000)
        _fb["limit_cached"] = True
        log("CLAUDE_FALLBACK_V1 reason=session_limit(breaker) -> %s ms=%d" % (_fb.get("engine"), _fb["ms"]))
        return _fb
    try:
        if os.path.exists("/usr/bin/claude") or os.path.exists(os.path.expanduser("~/.local/bin/claude")):
            import subprocess as _sp
            _cl_argv = ["claude", "-p", "--permission-mode", "plan",
                        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                        "--disable-slash-commands", "--setting-sources", "",
                        "--model", os.environ.get("GAMA_CLAUDE_MODEL", "sonnet"), p]
            pr = _sp.run(_cl_argv, capture_output=True, text=True, stdin=_sp.DEVNULL,
                         timeout=max(40, timeout), cwd="/tmp")
            outu = (pr.stdout or "").strip()
            both = (outu + " " + (pr.stderr or "")).lower()
            if pr.returncode not in (0, None) and not outu:
                log("CLAUDE_CLI_RC_V1 rc=%s err=%s" % (pr.returncode, (pr.stderr or "")[:120]))
            if outu and pr.returncode in (0, None) and "not logged in" not in both and "please run /login" not in both and len(outu) > 2:
                if _claude_limit_hit(outu) or _claude_limit_hit(pr.stderr):
                    _claude_mark_limit(outu or pr.stderr, "cli")
                    _fb = _claude_fallback(p, timeout)
                    _fb["primary_engine"] = "claude"
                    _fb["ms"] = int((time.time() - _t0) * 1000)
                    return _fb
                _CLAUDE_LIMIT_STATE["until"] = 0.0
                return {"ok": True, "answer": outu[:int(os.environ.get("GAMA_CLAUDE_SAY_MAX","16000"))], "via": "claude-cli-local"}
    except Exception:
        pass
    # (2) remote1 :8066
    try:
        if SSH is not None:
            safe = json.dumps({"prompt": p}).replace("'", "'\\''")
            cmd = ("curl -s -m %d -X POST http://127.0.0.1:8066/ask "
                   "-H 'Content-Type: application/json' -d '%s'") % (max(30, timeout - 20), safe)
            r = SSH.exec("remote1", cmd, timeout=timeout)
            out = (r.get("stdout") or "").strip()
            if out:
                try:
                    j = json.loads(out)
                    ans = j.get("result") or j.get("answer") or j.get("reply") or out
                    if ans and str(ans).strip():
                        if _claude_limit_hit(ans):
                            _claude_mark_limit(ans, "remote1")
                            _fb = _claude_fallback(p, timeout)
                            _fb["primary_engine"] = "claude"
                            _fb["ms"] = int((time.time() - _t0) * 1000)
                            return _fb
                        _CLAUDE_LIMIT_STATE["until"] = 0.0  # CLAUDE_LIMIT_CLEAR_V1
                        return {"ok": bool(j.get("ok", True)), "answer": str(ans)[:int(os.environ.get("GAMA_CLAUDE_SAY_MAX","16000"))], "via": "claude-remote1"}
                except Exception:
                    if _claude_limit_hit(out):
                        _claude_mark_limit(out, "remote1")
                        _fb = _claude_fallback(p, timeout)
                        _fb["primary_engine"] = "claude"
                        _fb["ms"] = int((time.time() - _t0) * 1000)
                        return _fb
                    return {"ok": True, "answer": out[:int(os.environ.get("GAMA_CLAUDE_SAY_MAX","16000"))], "via": "claude-remote1"}
    except Exception:
        pass
    # (3) fallback: qwen (DeepSeek) -> codex -> opencode
    _fb = _claude_fallback(p, timeout)
    _fb["primary_engine"] = "claude"
    _fb["ms"] = int((time.time() - _t0) * 1000)
    return _fb


