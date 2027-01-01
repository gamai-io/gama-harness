"""Extracted from gama_harness (gama_extract_text_toolcalls); live harness context resolved at call time."""


def extract_text_toolcalls(harness, content):
    h = harness
    _extract_dsml_toolcalls = h._extract_dsml_toolcalls
    _iter_json_objs = h._iter_json_objs
    _normalize_toolcall = h._normalize_toolcall
    _re = h._re
    json = h.json
    _d = _extract_dsml_toolcalls(content)
    if _d:
        return _d
    try:
        _ct = str(content or "")
        _mm = _re.search(r"\b(?:zbroj|kalkul|calculator)\s*\(([^()]{1,200})\)", _ct)
        if _mm:
            return [{"id": "call_calc_text", "type": "function",
                     "function": {"name": "zbroj", "arguments": json.dumps({"expr": _mm.group(1).strip()}, ensure_ascii=False)}}]
    except Exception:
        pass
    out = []
    if not content:
        return out
    _norm = _normalize_toolcall(content, allow_bare=False)
    for _m in _re.finditer(r'<tool_call>\s*<function=([a-z_][a-z0-9_]*)>(.*?)</function>\s*</tool_call>', _norm, _re.S | _re.I):
        _name = _m.group(1)
        _args = dict(_re.findall(r'<parameter=([a-z_][a-z0-9_]*)>(.*?)</parameter>', _m.group(2), _re.S | _re.I))
        out.append({"id": "txt%d" % len(out), "type": "function",
                    "function": {"name": _name, "arguments": json.dumps(_args, ensure_ascii=False)}})
    if out:
        return out
    if "name" not in content and "tool" not in content:  # TEXT_TOOLCALL_TOOLKEY_V1 ({"tool": "sql"})
        return out
    for chunk in _iter_json_objs(content):
        try:
            obj = json.loads(chunk)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        nm = obj.get("name") or obj.get("tool") or obj.get("function")
        if isinstance(nm, dict):
            nm = nm.get("name")
        if not nm or not isinstance(nm, str):
            continue
        ar = obj.get("args", obj.get("arguments", obj.get("parameters", {})))
        if isinstance(ar, str):
            try:
                ar = json.loads(ar)
            except Exception:
                ar = {}
        if not isinstance(ar, dict):
            ar = {}
        out.append({"id": "txt%d" % len(out), "type": "function",
                    "function": {"name": nm, "arguments": json.dumps(ar, ensure_ascii=False)}})
    return out


