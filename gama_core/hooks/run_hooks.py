"""Extracted from gama_harness (gama_run_hooks); live harness context resolved at call time."""


def run_hooks(harness, event, payload, tool=None):
    """Execute hook chain for event. Returns {blocked, args, context, reason, ran, errors}.

    exit 2 => block (PreToolUse). stdout JSON {allow, args, context, reason}.
    timeout/rc!=0 => on_error (block for PreToolUse is default = fail-closed).
    """
    _h = harness
    WORKDIR = _h.WORKDIR
    _HOOKS_STATS = _h._HOOKS_STATS
    _hook_env = _h._hook_env
    _hook_match = _h._hook_match
    _hooks_load = _h._hooks_load
    _http_hook_call = _h._http_hook_call
    json = _h.json
    log = _h.log
    subprocess = _h.subprocess
    res = {"blocked": False, "args": None, "context": [], "reason": "", "ran": 0, "errors": []}
    try:
        chain = (_hooks_load().get(event) or [])
    except Exception as e:
        res["errors"].append("load: %s" % str(e)[:120])
        if event == "PreToolUse":
            log("HOOKS_V1: load greska -> blokirano (fail-closed): %s" % str(e)[:120], "error")
            res["blocked"] = True
            res["reason"] = "hooks load error"
        return res
    if not chain:
        return res
    try:
        sid = payload.get("sid") if isinstance(payload, dict) else None
    except Exception:
        sid = None
    for h in chain:
        if event in ("PreToolUse", "PostToolUse", "PostToolBatch") and not _hook_match(h.get("matcher"), tool):
            continue
        _is_http = bool(h.get("http"))
        try:
            if _is_http:
                rc, so, se = _http_hook_call(h, payload)
            else:
                pr = subprocess.run(h["argv"], input=json.dumps(payload, ensure_ascii=False),
                                    capture_output=True, text=True, timeout=h["timeout_s"],
                                    shell=False, cwd=WORKDIR, env=_hook_env(sid, tool))
                rc = int(pr.returncode)
                so = (pr.stdout or "").strip()
                se = (pr.stderr or "").strip()
        except subprocess.TimeoutExpired:
            _HOOKS_STATS["errors"] += 1
            res["errors"].append("timeout:%s" % event)
            # CORE_D: HTTP hook is always fail-open (timeout 2s), argv respects on_error.
            if not _is_http and event == "PreToolUse" and h.get("on_error") == "block":
                res["blocked"] = True
                res["reason"] = res["reason"] or "hook timeout (%.1fs)" % h["timeout_s"]
            log("HOOKS_V1: %s timeout %.1fs (%s%s)" % (
                event, h["timeout_s"],
                (h["http"].get("url") if _is_http else " ".join(h["argv"])[:80]),
                " http" if _is_http else ""), "warn")
            continue
        except Exception as e:
            _HOOKS_STATS["errors"] += 1
            res["errors"].append("exec:%s" % str(e)[:80])
            if not _is_http and event == "PreToolUse" and h.get("on_error") == "block":
                res["blocked"] = True
                res["reason"] = res["reason"] or "hook exec error: %s" % str(e)[:120]
            if not _is_http and event == "PreToolUse" and h.get("on_error") != "block":
                log("HOOK_CRASH_SAFE_V1: %s nije pokrenut (%s) -> fail-open" % (
                    " ".join(h.get("argv") or [])[:60], str(e)[:80]), "warn")
            log("HOOKS_V1: %s greska%s: %s" % (
                event, " (http, fail-open)" if _is_http else "", str(e)[:120]), "warn")
            continue
        res["ran"] += 1
        j = None
        if so:
            try:
                j = json.loads(so)
            except Exception:
                try:
                    j = json.loads(so.splitlines()[-1])
                except Exception:
                    j = None
        if rc == 2:
            if event == "PreToolUse":
                res["blocked"] = True
                _r = (j or {}).get("reason") if isinstance(j, dict) else None
                res["reason"] = str(_r or se[:200] or "hook").strip()
            log("HOOKS_V1: %s exit2 (%s)" % (event, " ".join(h["argv"])[:80]))
            continue
        if rc != 0:
            _HOOKS_STATS["errors"] += 1
            res["errors"].append("rc=%d" % rc)
            if not _is_http and event == "PreToolUse" and h.get("on_error") == "block":
                res["blocked"] = True
                res["reason"] = res["reason"] or ("hook error rc=%d" % rc)
            elif not _is_http and event == "PreToolUse":
                log("HOOK_CRASH_SAFE_V1: %s rc=%d -> fail-open (%s)" % (
                    " ".join(h["argv"])[-60:], rc, (se or "")[-120:].replace("\n", " ")), "warn")
            continue
        if isinstance(j, dict):
            if event == "PreToolUse" and (j.get("allow") is False or j.get("deny") is True):
                res["blocked"] = True
                res["reason"] = str(j.get("reason") or res["reason"] or "hook deny").strip()
            # (Kiro and Claude Code use the same contract; tested with /tmp/hooktest/stop_hook.py.)
            if event in ("AgentStop", "Stop") and str(j.get("decision") or "").strip().lower() == "block":
                res["blocked"] = True
                res["reason"] = str(j.get("reason") or "nije gotovo").strip()
            if isinstance(j.get("args"), dict):
                res["args"] = j["args"]
            if j.get("context"):
                res["context"].append(str(j["context"])[:1200])
    return res


