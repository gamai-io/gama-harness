"""Extracted from gama_harness (gama_extract_qwen3_xml); live harness context resolved at call time."""


def extract_qwen3_xml(harness, text, max_calls=3):
    """local-9b/Qwen3 returns tools as XML: <function=name><parameter=k>v</parameter></function>.
    Also supports incomplete tags (stop token) and type-coercion (int/float/bool/json)."""
    h = harness
    _re = h._re
    json = h.json
    try:
        t = str(text or "")
        if not t or ("<function" not in t.lower()):
            return []
        t = _re.sub(r"</?tool_call\s*>", "", t, flags=_re.I)
        out = []
        for fm in _re.finditer(r"<function\s*=\s*([A-Za-z0-9_.-]+)\s*>(.*?)(?:</function>|$)", t, _re.S | _re.I):
            name = fm.group(1).strip()
            body = fm.group(2)
            args = {}
            pat = r"<parameter\s*=\s*([A-Za-z0-9_.-]+)\s*>(.*?)(?:</parameter>|(?=<parameter\s*=)|</function>|$)"
            for pm in _re.finditer(pat, body, _re.S | _re.I):
                k = pm.group(1).strip()
                v = pm.group(2).strip()
                if v[:1] in "{[":
                    try:
                        v = json.loads(v)
                    except Exception:
                        pass
                elif _re.fullmatch(r"-?\d+", v):
                    try:
                        v = int(v)
                    except Exception:
                        pass
                elif _re.fullmatch(r"-?\d+\.\d+", v):
                    try:
                        v = float(v)
                    except Exception:
                        pass
                elif v.lower() in ("true", "false"):
                    v = (v.lower() == "true")
                args[k] = v
            if name:
                out.append({"id": "qx%d" % len(out), "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}})
            if len(out) >= max_calls:
                break
        return out
    except Exception:
        return []


