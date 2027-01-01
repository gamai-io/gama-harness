"""Extracted from gama_harness (_reason_fix_msgs) into gama_core.llm.reason_fix_msgs; live harness context resolved at call time."""


def _reason_fix_msgs(harness, body):
    """DEEPSEEK_REASON_BACK_V1: every assistant msg in history must carry reasoning_content (str)."""
    h = harness
    try:
        if isinstance(body, dict) and isinstance(body.get("messages"), list):
            for _m in body["messages"]:
                if isinstance(_m, dict) and str(_m.get("role") or "") == "assistant":
                    if not isinstance(_m.get("reasoning_content"), str):
                        _m["reasoning_content"] = ""
    except Exception:
        pass
    return body

