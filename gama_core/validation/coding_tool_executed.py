"""Extracted from gama_harness (_coding_tool_executed) into gama_core.validation.coding_tool_executed; live harness context resolved at call time."""


def _coding_tool_executed(harness, out):
    h = harness
    _CODING_MUT_TOOLS = h._CODING_MUT_TOOLS
    _CODING_TEST_RE = h._CODING_TEST_RE
    json = h.json
    try:
        for t in ((out or {}).get("trajectory") or []):
            if not isinstance(t, dict) or t.get("ok") is False:
                continue
            n = str(t.get("tool") or t.get("name") or "").strip().lower()
            if n in _CODING_MUT_TOOLS:
                return True
            if n in ("run", "shell", "bash", "exec"):
                blob = json.dumps(t.get("args") or {}, ensure_ascii=False) + " " + str(t.get("out") or t.get("result") or "")
                if _CODING_TEST_RE.search(blob):
                    return True
        return False
    except Exception:
        return False

