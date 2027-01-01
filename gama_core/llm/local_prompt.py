"""Local-provider prompt helpers (STRICT_TEMPLATE/LOCAL_TOOLS_COMPACT/LOCAL_CONTEXT_TRIM); live harness context resolved at call time."""


def collapse_system_messages(harness, messages, base="", name="", model=""):
    """STRICT_TEMPLATE_V1: many local chat templates (Ollama/llama.cpp/Jinja) require exactly
    ONE system message at index 0. Merge all system messages into the first one for local providers."""
    h = harness
    _provider_name_or_base_is_local = h._provider_name_or_base_is_local
    json = h.json
    os = h.os
    try:
        if not isinstance(messages, list):
            return messages, False
        try:
            if str(os.environ.get("GAMA_KEEP_SYSTEM_MESSAGES", "0")).strip().lower() in ("1", "true", "yes", "on"):
                return messages, False
        except Exception:
            pass
        _force = str(os.environ.get("GAMA_COLLAPSE_SYSTEM", "0")).strip().lower() in ("1", "true", "yes", "on")
        if not (_force or _provider_name_or_base_is_local(base, name=name, model=model)):
            return messages, False
        _sys = []
        _rest = []
        _changed = False
        for _i, _m in enumerate(messages):
            if not isinstance(_m, dict):
                continue
            if str(_m.get("role") or "") == "system":
                _c = _m.get("content")
                if _c is not None and str(_c).strip() != "":
                    _sys.append(_c if isinstance(_c, str) else json.dumps(_c, ensure_ascii=False))
                if _i > 0:
                    _changed = True
            else:
                _rest.append(_m)
        if len(_sys) > 1:
            _changed = True
        if not _changed:
            return messages, False
        _out = []
        if _sys:
            _out.append({"role": "system", "content": "\n\n".join(_sys)})
        _out.extend(_rest)
        return _out, True
    except Exception:
        return messages, False


def local_slim_schema(harness, o, depth=0):
    h = harness
    _local_slim_schema = h._local_slim_schema
    try:
        if isinstance(o, dict):
            out = {}
            for k, v in o.items():
                if k in ("description", "title", "examples", "default", "additionalProperties"):
                    continue
                if k == "properties" and isinstance(v, dict):
                    out[k] = {pk: _local_slim_schema(pv, depth + 1) for pk, pv in v.items()}
                elif k == "items":
                    out[k] = _local_slim_schema(v, depth + 1)
                elif k in ("anyOf", "oneOf", "allOf") and isinstance(v, list):
                    out[k] = [_local_slim_schema(x, depth + 1) for x in v]
                else:
                    out[k] = v
            return out
        if isinstance(o, list):
            return [_local_slim_schema(x, depth + 1) for x in o]
        return o
    except Exception:
        return o


def local_tools_compact(harness, tools):
    """LOCAL_TOOLS_COMPACT_V1: local models often have small contexts; send a slim core toolset."""
    h = harness
    _LOCAL_TOOL_KEEP = h._LOCAL_TOOL_KEEP
    _local_slim_schema = h._local_slim_schema
    try:
        if not isinstance(tools, list) or not tools:
            return tools
        out = []
        seen = set()
        for want in _LOCAL_TOOL_KEEP:
            for t in tools:
                f = (t or {}).get("function") or {}
                if str(f.get("name") or "") == want and want not in seen:
                    seen.add(want)
                    out.append({"type": "function", "function": {
                        "name": want,
                        "description": str(f.get("description") or "")[:90],
                        "parameters": _local_slim_schema(f.get("parameters") or {"type": "object", "properties": {}}),
                    }})
                    break
        if not out:
            for t in tools[:12]:
                f = (t or {}).get("function") or {}
                if not f.get("name"):
                    continue
                out.append({"type": "function", "function": {
                    "name": str(f.get("name")),
                    "description": str(f.get("description") or "")[:90],
                    "parameters": _local_slim_schema(f.get("parameters") or {"type": "object", "properties": {}}),
                }})
        return out or tools
    except Exception:
        return tools


def trim_messages_for_local(harness, messages, max_chars=18000):
    """LOCAL_CONTEXT_TRIM_V1: keep one system message + the most recent conversation within a char budget."""
    h = harness
    json = h.json
    try:
        if not isinstance(messages, list) or not messages:
            return messages
        _maxc = max(2000, int(max_chars or 18000))
        _sys = ""
        _rest = []
        for _m in messages:
            if not isinstance(_m, dict):
                continue
            if str(_m.get("role") or "") == "system" and not _sys:
                _c = _m.get("content")
                _sys = _c if isinstance(_c, str) else json.dumps(_c, ensure_ascii=False)
            else:
                _rest.append(_m)
        if not _rest:
            return [{"role": "system", "content": _sys[:_maxc]}] if _sys else messages
        _sys_lim = min(len(_sys), max(2500, int(_maxc * 0.55)))
        _sys_txt = _sys[:_sys_lim]
        _budget = _maxc - len(_sys_txt) - 100
        _kept = []
        _used = 0
        for _m in reversed(_rest):
            _copy = _m
            try:
                _c = _m.get("content")
                _cs = _c if isinstance(_c, str) else json.dumps(_c, ensure_ascii=False)
                if len(_cs) > max(1200, _budget // 2):
                    _limc = max(1200, _budget // 2)
                    _cs2 = _cs[:_limc]
                    _copy = dict(_m); _copy["content"] = _cs2
            except Exception:
                _copy = _m
            _sz = len(json.dumps(_copy, ensure_ascii=False))
            if _kept and _used + _sz > _budget:
                break
            _kept.insert(0, _copy)
            _used += _sz
            if _used >= _budget:
                break
        while _kept and str(_kept[0].get("role") or "") == "tool":
            _kept.pop(0)
        _out = []
        if _sys_txt:
            _out.append({"role": "system", "content": _sys_txt})
        _out.extend(_kept)
        return _out or messages
    except Exception:
        return messages


