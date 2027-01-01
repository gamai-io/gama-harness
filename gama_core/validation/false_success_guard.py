"""Extracted from gama_harness (_false_success_guard) into gama_core.validation.false_success_guard; live harness context resolved at call time."""


def _false_success_guard(harness, text, out):
    """FALSE_SUCCESS_GUARD_V1: coding task with no change/test and no code/path -> ok:false."""
    h = harness
    _coding_task_intent = h._coding_task_intent
    _coding_tool_executed = h._coding_tool_executed
    _re = h._re
    log = h.log
    os = h.os
    try:
        if not isinstance(out, dict) or out.get("ok") is False:
            return out
        # DELEGATED_REVIEW_SKIP_FSG_V1 (22.12.2026): sister/subagent response is a review,
        if str(out.get("fastpath") or "") in ("sisters_parallel", "subagent_parallel") or out.get("delegated"):
            return out
        if not _coding_task_intent(text):
            return out
        if _coding_tool_executed(out):
            return out
        try:
            _fs = list(out.get("files") or [])
            if out.get("file"):
                _fs.append(out.get("file"))
            for _f in _fs[:5]:
                if _f and os.path.isfile(str(_f)):
                    return out
        except Exception:
            pass
        say = str(out.get("say") or "")
        if "```" in say or _re.search(r"(/[^\s`'\"]+\.(?:py|js|ts|tsx|jsx|go|rs|java|kt|c|h|cpp|cs|rb|php|sh|sql|md|json|ya?ml|toml|txt))", say):
            return out
        out["ok"] = False
        out["err"] = "nije izvršeno (nema promjene fajla ni testa)"
        out["verified"] = False
        out["false_success_guard"] = "FALSE_SUCCESS_GUARD_V1"
        try:
            v = out.get("verify") if isinstance(out.get("verify"), dict) else {}
            v["verdict"] = "failed"
            v["reason"] = "coding_without_execution"
            out["verify"] = v
        except Exception:
            pass
        log("FALSE_SUCCESS_GUARD_V1: coding bez alata -> ok=false")
        return out
    except Exception:
        return out

