"""Extracted from gama_harness (_extract_dsml_toolcalls) into gama_core.text.extract_dsml_toolcalls; live harness context resolved at call time."""


def _extract_dsml_toolcalls(harness, content):
    """DSML_TOOLCALL_V1: DeepSeek/llm7 can return a tool-call as TEXT in DSML format
    (<|DSML|invoke name="x"><|DSML|parameter name="y">..</..>). Parse it into a real tool_call."""
    h = harness
    _re = h._re
    json = h.json
    if not content:
        return []
    s = (str(content).replace('\uff5c', '|').replace('\ufe31', '|').replace('\uffe8', '|')
         .replace('\uff1c', '<').replace('\uff1e', '>').replace('\uff0f', '/').replace('\u2044', '/').replace('\u200b', ''))
    if 'DSML' not in s.upper():
        return []
    out = []
    try:
        pat = r'<\|+\s*DSML\s*\|+\s*invoke\s+([^>]*?)>(.*?)</\|+\s*DSML\s*\|+\s*invoke\s*>'
        for attrs, body in _re.findall(pat, s, _re.S | _re.I):
            mm = _re.search(r"name\s*=\s*[\"']([^\"']+)[\"']", attrs)
            if not mm:
                continue
            args = {}
            ppat = r"<\|+\s*DSML\s*\|+\s*parameter\s+name\s*=\s*[\"']([^\"']+)[\"'][^>]*?>(.*?)</\|+\s*DSML\s*\|+\s*parameter\s*>"
            for pm in _re.finditer(ppat, body, _re.S | _re.I):
                args[pm.group(1)] = pm.group(2).strip()
            out.append({"id": "dsml%d" % len(out), "type": "function",
                        "function": {"name": mm.group(1), "arguments": json.dumps(args, ensure_ascii=False)}})
    except Exception:
        return out
    return out

