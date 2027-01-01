# -*- coding: utf-8 -*-
"""Pure-stdlib provider adapters (Anthropic Messages API + Gemini generateContent).

No network, no logging, no gama_harness import.  Converts between the
OpenAI-shaped chat format used by the harness and the native request/response
shapes of Anthropic and Gemini, including SSE stream parsers.
"""
from __future__ import annotations

import json
import re

__all__ = [
    "adapter_kind",
    "build_request",
    "parse_response",
    "StreamParser",
    "scrub",
]

_ANTHROPIC_DEFAULT_BASE = "https://api.anthropic.com"
_GEMINI_DEFAULT_BASE = "https://generativelanguage.googleapis.com"
_ANTHROPIC_VERSION = "2023-06-01"
_PLACEHOLDER_KEYS = {"", "none", "null", "vertex", "gemini", "ollama", "worker"}

# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _valid_key(key):
    if key is None:
        return ""
    s = str(key).strip()
    if s.lower() in _PLACEHOLDER_KEYS:
        return ""
    return s


def _norm_kind(kind):
    k = str(kind or "").strip().lower()
    if k in ("anthropic", "claude"):
        return "anthropic"
    if k in ("gemini", "google"):
        return "gemini"
    return "openai"


def adapter_kind(p):
    """Return 'anthropic' | 'gemini' | 'openai' for a provider config dict."""
    if not isinstance(p, dict):
        return "openai"
    raw = p.get("api") or p.get("kind") or ""
    v = str(raw).strip().lower()
    if v in ("anthropic", "claude"):
        return "anthropic"
    if v in ("gemini", "google"):
        return "gemini"
    return "openai"


def _as_text(content):
    """Extract plain text from an OpenAI-ish content value."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for part in content:
            if isinstance(part, str):
                out.append(part)
            elif isinstance(part, dict):
                if isinstance(part.get("text"), str):
                    out.append(part["text"])
                elif isinstance(part.get("content"), str):
                    out.append(part["content"])
        return "".join(out)
    if isinstance(content, dict):
        if isinstance(content.get("text"), str):
            return content["text"]
        return json.dumps(content, ensure_ascii=False)
    return str(content)


def _parse_args_obj(args):
    """Best-effort parse of tool-call arguments into a dict."""
    if isinstance(args, dict):
        return args
    if args is None:
        return {}
    if isinstance(args, str):
        s = args.strip()
        if not s:
            return {}
        try:
            v = json.loads(s)
        except Exception:
            return {}
        return v if isinstance(v, dict) else {}
    try:
        return json.loads(json.dumps(args))
    except Exception:
        return {}


def _args_to_str(args):
    if isinstance(args, str):
        return args
    try:
        return json.dumps(args if args is not None else {}, ensure_ascii=False)
    except Exception:
        return "{}"


def _tool_name_args(tc):
    """Extract (name, arguments) from an OpenAI-shaped tool_call dict."""
    if not isinstance(tc, dict):
        return "", ""
    fn = tc.get("function")
    if isinstance(fn, dict):
        name = fn.get("name") or ""
        args = fn.get("arguments")
        if args is None:
            args = fn.get("args")
    else:
        name = tc.get("name") or ""
        args = tc.get("arguments")
        if args is None:
            args = tc.get("args")
    return str(name or ""), args if args is not None else ""


def _mk_tool_call(cid, name, args_str):
    return {
        "id": str(cid),
        "type": "function",
        "function": {"name": str(name or ""), "arguments": _args_to_str(args_str)},
    }


_INVALID_ID_CHARS = re.compile(r"[^A-Za-z0-9_\-]")


def _synth_id(n):
    return "call_%d" % n


# ---------------------------------------------------------------------------
# scrub
# ---------------------------------------------------------------------------

_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"
)
_BEARER_RE = re.compile(r"(?i)\b(Bearer)\s+[A-Za-z0-9._~+/=\-]{4,}")
_SK_RE = re.compile(r"(?i)\bsk-(?:ant-|proj-|live-|test-)?[A-Za-z0-9_\-]{4,}")
_GOOGLE_KEY_RE = re.compile(r"\bAIza[0-9A-Za-z_\-]{16,}")
_OTHER_KEY_RE = re.compile(
    r"\b(?:gsk_[A-Za-z0-9_\-]{16,}|ghp_[A-Za-z0-9]{16,}|gho_[A-Za-z0-9]{16,}"
    r"|xox[baprs]-[A-Za-z0-9\-]{10,}|hf_[A-Za-z0-9_\-]{16,}|AKIA[0-9A-Z]{16}"
    r"|oc_sk_[A-Za-z0-9_\-]{8,})"
)
_URL_CRED_RE = re.compile(r"(?i)([a-z][a-z0-9+.\-]*://[^\s/:@]+):([^\s/@]+)@")
_QUERY_KEY_RE = re.compile(
    r"(?i)([?&](?:key|api_key|apikey|access_token|token)=)[^&\s\"'<>]+"
)
_KV_RE = re.compile(
    r"(?i)([\"']?\b(?:x-api-key|x-goog-api-key|api[_-]?key|apikey|authorization"
    r"|access[_-]?token|refresh[_-]?token|auth[_-]?token|secret|client[_-]?secret"
    r"|password|passwd|private[_-]?key|access[_-]?key|key)\b[\"']?)"
    r"(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;&}\]]+)"
)


_SENSITIVE_KEY_RE = re.compile(
    r"(?i)^(?:x-api-key|x-goog-api-key|api[_-]?key|apikey|authorization"
    r"|access[_-]?token|refresh[_-]?token|auth[_-]?token|secret|client[_-]?secret"
    r"|password|passwd|private[_-]?key|access[_-]?key|key|token)$"
)


def _redact_kv(m):
    key = m.group(1)
    val = m.group(3)
    bare_key = key.strip("\"'").lower()
    if val.startswith("[REDACTED]"):
        return m.group(0)
    if bare_key == "authorization" and val.strip("\"'").lower() == "bearer":
        # keep "Authorization: Bearer [REDACTED]" as produced by _BEARER_RE
        return m.group(0)
    return key + m.group(2) + "[REDACTED]"


def _scrub_str(text):
    out = _PRIVATE_KEY_RE.sub("[REDACTED]", text)
    out = _BEARER_RE.sub(r"\1 [REDACTED]", out)
    out = _SK_RE.sub("[REDACTED]", out)
    out = _GOOGLE_KEY_RE.sub("[REDACTED]", out)
    out = _OTHER_KEY_RE.sub("[REDACTED]", out)
    out = _URL_CRED_RE.sub(r"\1:[REDACTED]@", out)
    out = _QUERY_KEY_RE.sub(r"\1[REDACTED]", out)
    out = _KV_RE.sub(_redact_kv, out)
    return out


def scrub(msg):
    """Redact secrets from a string (or recursively from dict/list values).

    Never logs or prints anything.
    """
    if isinstance(msg, str):
        return _scrub_str(msg)
    if isinstance(msg, (bytes, bytearray)):
        try:
            return _scrub_str(msg.decode("utf-8", "replace"))
        except Exception:
            return "[REDACTED]"
    if isinstance(msg, dict):
        out = {}
        for k, v in msg.items():
            if isinstance(v, str) and v and _SENSITIVE_KEY_RE.match(str(k).strip()):
                out[k] = "[REDACTED]"
            else:
                out[k] = scrub(v)
        return out
    if isinstance(msg, list):
        return [scrub(v) for v in msg]
    if isinstance(msg, tuple):
        return tuple(scrub(v) for v in msg)
    if msg is None or isinstance(msg, (int, float, bool)):
        return msg
    return _scrub_str(str(msg))


# ---------------------------------------------------------------------------
# build_request — Anthropic
# ---------------------------------------------------------------------------


def _anthropic_url(base):
    b = str(base or "").strip() or _ANTHROPIC_DEFAULT_BASE
    b = b.rstrip("/")
    if b.endswith("/v1/messages") or b.endswith("/messages"):
        return b
    if b.endswith("/v1"):
        return b + "/messages"
    return b + "/v1/messages"


def _map_anthropic_tools(tools):
    out = []
    for t in tools or []:
        if not isinstance(t, dict):
            continue
        fn = t.get("function") if isinstance(t.get("function"), dict) else t
        name = fn.get("name") or t.get("name")
        if not name:
            continue
        schema = (
            fn.get("input_schema")
            or fn.get("parameters")
            or t.get("input_schema")
            or t.get("parameters")
            or {"type": "object", "properties": {}}
        )
        desc = fn.get("description")
        if desc is None:
            desc = t.get("description")
        out.append(
            {
                "name": str(name),
                "description": str(desc or ""),
                "input_schema": schema,
            }
        )
    return out


def _map_anthropic_tool_choice(tc):
    if tc is None:
        return None
    if isinstance(tc, str):
        s = tc.strip()
        sl = s.lower()
        if sl in ("auto", "any", "none"):
            return {"type": sl}
        if sl in ("required",):
            return {"type": "any"}
        if s:
            return {"type": "tool", "name": s}
        return None
    if isinstance(tc, dict):
        typ = str(tc.get("type") or "").strip().lower()
        if typ in ("auto", "any", "none"):
            return {"type": typ}
        if typ in ("required",):
            return {"type": "any"}
        fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
        name = fn.get("name") or tc.get("name")
        if typ in ("tool", "function", "") and name:
            return {"type": "tool", "name": str(name)}
        if typ == "tool_choice" and name:
            return {"type": "tool", "name": str(name)}
    return None


def _build_anthropic(
    base, model, messages, tools, tool_choice, max_tokens, temperature, key, stream
):
    url = _anthropic_url(base)
    system_parts = []
    merged = []  # [{"role": ..., "blocks": [...]}]
    synth_n = 0

    def _add(role, blocks):
        if not blocks:
            return
        if merged and merged[-1]["role"] == role:
            merged[-1]["blocks"].extend(blocks)
        else:
            merged.append({"role": role, "blocks": list(blocks)})

    for m in messages or []:
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "user").strip().lower()
        raw_content = m.get("content")
        if role in ("system", "developer"):
            t = _as_text(raw_content)
            if t:
                system_parts.append(t)
            continue
        if role == "tool":
            tid = m.get("tool_call_id") or m.get("id") or ""
            txt = _as_text(raw_content)
            block = {"type": "tool_result", "tool_use_id": str(tid), "content": txt}
            _add("user", [block])
            continue
        if role == "assistant":
            blocks = []
            text = _as_text(raw_content)
            if text:
                blocks.append({"type": "text", "text": text})
            for tc in m.get("tool_calls") or []:
                name, args = _tool_name_args(tc)
                if not name:
                    continue
                tid = ""
                if isinstance(tc, dict):
                    tid = tc.get("id") or ""
                if not tid:
                    synth_n += 1
                    tid = _synth_id(synth_n)
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": str(tid),
                        "name": name,
                        "input": _parse_args_obj(args),
                    }
                )
            _add("assistant", blocks)
            continue
        # user (and any unknown role)
        text = _as_text(raw_content)
        blocks = []
        if text:
            blocks.append({"type": "text", "text": text})
        _add("user", blocks)

    out_messages = []
    for m in merged:
        blocks = m["blocks"]
        if not blocks:
            continue
        if all(b.get("type") == "text" for b in blocks):
            if len(blocks) == 1:
                out_messages.append({"role": m["role"], "content": blocks[0]["text"]})
            else:
                out_messages.append(
                    {
                        "role": m["role"],
                        "content": "\n".join(b["text"] for b in blocks),
                    }
                )
        else:
            out_messages.append({"role": m["role"], "content": blocks})

    try:
        mt = int(max_tokens) if max_tokens else 4096
    except Exception:
        mt = 4096
    if mt <= 0:
        mt = 4096

    body = {"model": str(model or ""), "max_tokens": mt}
    if system_parts:
        body["system"] = "\n\n".join(system_parts)
    body["messages"] = out_messages
    mapped_tools = _map_anthropic_tools(tools)
    if mapped_tools:
        body["tools"] = mapped_tools
    mapped_tc = _map_anthropic_tool_choice(tool_choice)
    if mapped_tc is not None:
        body["tool_choice"] = mapped_tc
    if temperature is not None:
        body["temperature"] = temperature
    body["stream"] = bool(stream)

    headers = {
        "content-type": "application/json",
        "anthropic-version": _ANTHROPIC_VERSION,
    }
    k = _valid_key(key)
    if k:
        headers["x-api-key"] = k
    return url, body, headers


# ---------------------------------------------------------------------------
# build_request — Gemini
# ---------------------------------------------------------------------------


def _gemini_base(base):
    b = str(base or "").strip() or _GEMINI_DEFAULT_BASE
    b = b.rstrip("/")
    if re.search(r"/v1(?:beta)?$", b):
        return b
    if "/v1beta/" in b or "/v1/" in b:
        return b
    return b + "/v1beta"


def _map_gemini_tools(tools):
    decls = []
    for t in tools or []:
        if not isinstance(t, dict):
            continue
        fn = t.get("function") if isinstance(t.get("function"), dict) else t
        name = fn.get("name") or t.get("name")
        if not name:
            continue
        params = (
            fn.get("parameters")
            or fn.get("input_schema")
            or t.get("parameters")
            or t.get("input_schema")
            or {"type": "object", "properties": {}}
        )
        desc = fn.get("description")
        if desc is None:
            desc = t.get("description")
        decls.append(
            {
                "name": str(name),
                "description": str(desc or ""),
                "parameters": params,
            }
        )
    return [{"functionDeclarations": decls}] if decls else []


def _map_gemini_tool_choice(tc):
    if tc is None:
        return None
    mode = None
    allowed = None
    if isinstance(tc, str):
        s = tc.strip()
        sl = s.lower()
        if sl == "auto":
            mode = "AUTO"
        elif sl in ("required", "any"):
            mode = "ANY"
        elif sl == "none":
            mode = "NONE"
        elif s:
            mode = "ANY"
            allowed = [s]
    elif isinstance(tc, dict):
        typ = str(tc.get("type") or "").strip().lower()
        if typ in ("auto", "any", "none", "required"):
            mode = {"auto": "AUTO", "any": "ANY", "required": "ANY", "none": "NONE"}[typ]
        elif typ in ("tool", "function", "tool_choice", ""):
            fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
            name = fn.get("name") or tc.get("name")
            if name:
                mode = "ANY"
                allowed = [str(name)]
            elif tc.get("mode"):
                mode = str(tc["mode"]).upper()
        else:
            return None
        if allowed is None and isinstance(tc.get("allowedFunctionNames"), list):
            allowed = [str(x) for x in tc["allowedFunctionNames"]]
    if mode is None:
        return None
    cfg = {"mode": mode}
    if allowed:
        cfg["allowedFunctionNames"] = allowed
    return {"functionCallingConfig": cfg}


def _tool_response_obj(content):
    if isinstance(content, dict):
        return content
    txt = _as_text(content)
    s = txt.strip()
    if s.startswith("{") or s.startswith("["):
        try:
            v = json.loads(s)
            if isinstance(v, dict):
                return v
            return {"content": v}
        except Exception:
            pass
    return {"content": txt}


def _build_gemini(
    base, model, messages, tools, tool_choice, max_tokens, temperature, key, stream
):
    root = _gemini_base(base)
    m = str(model or "").strip()
    if m.startswith("models/"):
        m = m[len("models/") :]
    if stream:
        url = "%s/models/%s:streamGenerateContent?alt=sse" % (root, m)
    else:
        url = "%s/models/%s:generateContent" % (root, m)

    system_parts = []
    id_to_name = {}
    merged = []  # [{"role": "user"|"model", "parts": [...]}]
    synth_n = 0

    def _add(role, parts):
        if not parts:
            return
        if merged and merged[-1]["role"] == role:
            merged[-1]["parts"].extend(parts)
        else:
            merged.append({"role": role, "parts": list(parts)})

    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or "user").strip().lower()
        raw_content = msg.get("content")
        if role in ("system", "developer"):
            t = _as_text(raw_content)
            if t:
                system_parts.append(t)
            continue
        if role == "assistant":
            parts = []
            text = _as_text(raw_content)
            if text:
                parts.append({"text": text})
            for tc in msg.get("tool_calls") or []:
                name, args = _tool_name_args(tc)
                if not name:
                    continue
                tid = ""
                if isinstance(tc, dict):
                    tid = tc.get("id") or ""
                if tid:
                    id_to_name[str(tid)] = name
                parts.append(
                    {"functionCall": {"name": name, "args": _parse_args_obj(args)}}
                )
            _add("model", parts)
            continue
        if role == "tool":
            tid = msg.get("tool_call_id") or msg.get("id") or ""
            name = id_to_name.get(str(tid)) or msg.get("name")
            if not name and str(tid) and str(tid) in id_to_name:
                name = id_to_name[str(tid)]
            if not name:
                synth_n += 1
                name = "tool_%d" % synth_n
            resp = _tool_response_obj(raw_content)
            _add(
                "user",
                [{"functionResponse": {"name": str(name), "response": resp}}],
            )
            continue
        text = _as_text(raw_content)
        parts = [{"text": text}] if text else []
        _add("user", parts)

    body = {}
    if system_parts:
        body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
    body["contents"] = merged
    mapped_tools = _map_gemini_tools(tools)
    if mapped_tools:
        body["tools"] = mapped_tools
    mapped_tc = _map_gemini_tool_choice(tool_choice)
    if mapped_tc is not None:
        body["toolConfig"] = mapped_tc
    gen = {}
    if max_tokens is not None:
        try:
            gen["maxOutputTokens"] = int(max_tokens)
        except Exception:
            pass
    if temperature is not None:
        gen["temperature"] = temperature
    if gen:
        body["generationConfig"] = gen

    headers = {"content-type": "application/json"}
    k = _valid_key(key)
    if k:
        headers["x-goog-api-key"] = k
    return url, body, headers


def build_request(
    kind,
    base,
    model,
    messages,
    tools=None,
    tool_choice=None,
    max_tokens=None,
    temperature=None,
    key=None,
    stream=False,
):
    """Build (url, body, headers) for the given provider kind."""
    k = _norm_kind(kind)
    if k == "anthropic":
        return _build_anthropic(
            base, model, messages, tools, tool_choice, max_tokens, temperature, key, stream
        )
    if k == "gemini":
        return _build_gemini(
            base, model, messages, tools, tool_choice, max_tokens, temperature, key, stream
        )
    # openai fallback: minimal chat-completions request
    b = str(base or "").strip().rstrip("/")
    url = b if b.endswith("/chat/completions") else (b + "/chat/completions" if b else "/chat/completions")
    body = {"model": str(model or ""), "messages": list(messages or [])}
    if tools:
        body["tools"] = list(tools)
    if tool_choice is not None:
        body["tool_choice"] = tool_choice
    if max_tokens is not None:
        body["max_tokens"] = max_tokens
    if temperature is not None:
        body["temperature"] = temperature
    state = bool(stream)
    body["stream"] = state
    headers = {"content-type": "application/json"}
    kk = _valid_key(key)
    if kk:
        headers["authorization"] = "Bearer " + kk
    return url, body, headers


# ---------------------------------------------------------------------------
# parse_response
# ---------------------------------------------------------------------------

_ANTHROPIC_STOP = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "stop": "stop",
    "max_tokens": "length",
    "tool_use": "tool_calls",
    "refusal": "content_filter",
    "pause_turn": "stop",
}

_GEMINI_FINISH = {
    "STOP": "stop",
    "MAX_TOKENS": "length",
    "SAFETY": "content_filter",
    "RECITATION": "content_filter",
    "BLOCKLIST": "content_filter",
    "PROHIBITED_CONTENT": "content_filter",
    "SPII": "content_filter",
    "MALFORMED_FUNCTION_CALL": "tool_calls",
    "TOOL_CALLS": "tool_calls",
    "FUNCTION_CALL": "tool_calls",
    "UNEXPECTED_TOOL_CALL": "tool_calls",
}


def _to_int(v, default=0):
    try:
        if v is None:
            return default
        return int(v)
    except Exception:
        return default


def _gemini_finish(raw, has_tool_calls):
    if not raw:
        return "tool_calls" if has_tool_calls else None
    u = str(raw).strip().upper()
    fr = _GEMINI_FINISH.get(u)
    if fr is None:
        fr = str(raw).strip().lower()
    if fr == "stop" and has_tool_calls:
        return "tool_calls"
    if has_tool_calls and u in ("STOP", "TOOL_CALLS", "FUNCTION_CALL"):
        return "tool_calls"
    return fr


def _empty_result():
    return {"role": "assistant", "content": ""}, {}, None


def _parse_openai(obj):
    if not isinstance(obj, dict):
        return _empty_result()
    choice = {}
    choices = obj.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        choice = choices[0]
    msg = None
    if isinstance(choice.get("message"), dict):
        msg = choice["message"]
    elif isinstance(choice.get("delta"), dict):
        msg = choice["delta"]
    elif "choices" not in obj and (
        "content" in obj or "tool_calls" in obj or "role" in obj
    ):
        msg = obj
    if msg is None:
        msg = {}
    raw_content = msg.get("content")
    if isinstance(raw_content, str):
        content = raw_content
    elif isinstance(raw_content, list):
        content = _as_text(raw_content)
    else:
        content = "" if raw_content is None else str(raw_content)
    out = {"role": "assistant", "content": content}
    tcs = []
    for i, tc in enumerate(msg.get("tool_calls") or []):
        if not isinstance(tc, dict):
            continue
        name, args = _tool_name_args(tc)
        cid = tc.get("id") or _synth_id(i + 1)
        tcs.append(_mk_tool_call(cid, name, args))
    if tcs:
        out["tool_calls"] = tcs
    rc = msg.get("reasoning_content")
    if rc is None:
        rc = msg.get("reasoning")
    if isinstance(rc, str) and rc:
        out["reasoning_content"] = rc
    usage = obj.get("usage")
    usage = dict(usage) if isinstance(usage, dict) else {}
    fr = choice.get("finish_reason")
    if fr is None and "choices" not in obj:
        fr = obj.get("finish_reason")
    return out, usage, fr


def _parse_anthropic(obj):
    if not isinstance(obj, dict):
        return _empty_result()
    content_parts = []
    reason_parts = []
    tcs = []
    blocks = obj.get("content")
    if isinstance(blocks, str):
        content_parts.append(blocks)
    elif isinstance(blocks, list):
        for b in blocks:
            if isinstance(b, str):
                content_parts.append(b)
                continue
            if not isinstance(b, dict):
                continue
            t = b.get("type")
            if t == "text" or (t is None and isinstance(b.get("text"), str)):
                if isinstance(b.get("text"), str):
                    content_parts.append(b["text"])
            elif t == "thinking":
                th = b.get("thinking")
                if th is None:
                    th = b.get("text")
                if isinstance(th, str):
                    reason_parts.append(th)
            elif t == "tool_use":
                name = b.get("name") or ""
                inp = b.get("input")
                if inp is None:
                    inp = {}
                args = inp if isinstance(inp, str) else json.dumps(inp, ensure_ascii=False)
                cid = b.get("id") or _synth_id(len(tcs) + 1)
                tcs.append(_mk_tool_call(cid, name, args))
    out = {"role": "assistant", "content": "".join(content_parts)}
    if tcs:
        out["tool_calls"] = tcs
    if reason_parts:
        out["reasoning_content"] = "".join(reason_parts)
    u = obj.get("usage")
    u = u if isinstance(u, dict) else {}
    usage = {
        "input_tokens": _to_int(u.get("input_tokens")),
        "output_tokens": _to_int(u.get("output_tokens")),
        "cache_read_input_tokens": _to_int(u.get("cache_read_input_tokens")),
    }
    sr = obj.get("stop_reason")
    finish = _ANTHROPIC_STOP.get(str(sr), sr) if sr is not None else None
    return out, usage, finish


def _parse_gemini(obj):
    if not isinstance(obj, dict):
        return _empty_result()
    cand = {}
    cands = obj.get("candidates")
    if isinstance(cands, list) and cands and isinstance(cands[0], dict):
        cand = cands[0]
    content_obj = cand.get("content") if isinstance(cand.get("content"), dict) else {}
    parts = content_obj.get("parts") if isinstance(content_obj.get("parts"), list) else []
    content_parts = []
    reason_parts = []
    tcs = []
    for p in parts:
        if not isinstance(p, dict):
            continue
        fc = p.get("functionCall")
        if fc is None:
            fc = p.get("function_call")
        if isinstance(fc, dict):
            name = fc.get("name") or ""
            args = fc.get("args")
            if args is None:
                args = {}
            if isinstance(args, str):
                args_str = args
            else:
                args_str = json.dumps(args, ensure_ascii=False)
            cid = fc.get("id") or p.get("id") or _synth_id(len(tcs) + 1)
            tcs.append(_mk_tool_call(cid, name, args_str))
            continue
        txt = p.get("text")
        if isinstance(txt, str):
            if p.get("thought") is True:
                if txt:
                    reason_parts.append(txt)
            else:
                content_parts.append(txt)
    out = {"role": "assistant", "content": "".join(content_parts)}
    if tcs:
        out["tool_calls"] = tcs
    if reason_parts:
        out["reasoning_content"] = "".join(reason_parts)
    um = obj.get("usageMetadata")
    um = um if isinstance(um, dict) else {}
    usage = {
        "promptTokenCount": _to_int(um.get("promptTokenCount")),
        "candidatesTokenCount": _to_int(um.get("candidatesTokenCount")),
    }
    if "totalTokenCount" in um:
        usage["totalTokenCount"] = _to_int(um.get("totalTokenCount"))
    raw_fr = cand.get("finishReason") or cand.get("finish_reason")
    if raw_fr is None and not cands:
        pf = obj.get("promptFeedback")
        if isinstance(pf, dict) and pf.get("blockReason"):
            raw_fr = "SAFETY"
    finish = _gemini_finish(raw_fr, bool(tcs)) if raw_fr else None
    return out, usage, finish


def parse_response(kind, obj):
    """Return (message, usage, finish_reason) from a provider response object."""
    k = _norm_kind(kind)
    if k == "anthropic":
        return _parse_anthropic(obj)
    if k == "gemini":
        return _parse_gemini(obj)
    return _parse_openai(obj)


# ---------------------------------------------------------------------------
# StreamParser
# ---------------------------------------------------------------------------


class StreamParser:
    """Incremental SSE / chunk parser for Anthropic, Gemini and OpenAI streams."""

    def __init__(self, kind):
        self.kind = _norm_kind(kind)
        self._buf = ""
        self._event = None
        self._usage = {}
        self._blocks = {}
        self._oai_tools = {}
        self._tool_count = 0
        self._gem_tool_idx = 0
        self._done = False
        self._finish = None

    # -- public API --------------------------------------------------------

    def feed(self, line):
        if isinstance(line, (bytes, bytearray)):
            line = line.decode("utf-8", "replace")
        if not isinstance(line, str) or line == "":
            return []
        self._buf += line
        events = []
        while True:
            idx = self._buf.find("\n")
            if idx < 0:
                break
            raw = self._buf[:idx]
            self._buf = self._buf[idx + 1 :]
            events.extend(self._process_line(raw.rstrip("\r")))
        if self._buf:
            candidate = self._buf.rstrip("\r")
            if self._looks_complete(candidate):
                self._buf = ""
                events.extend(self._process_line(candidate))
        return events

    def end(self):
        events = []
        if self._buf:
            raw = self._buf
            self._buf = ""
            events.extend(self._process_line(raw.rstrip("\r")))
        if not self._done:
            self._done = True
            events.append(("done",))
        return events

    # -- internals ---------------------------------------------------------

    @staticmethod
    def _looks_complete(line):
        s = line.strip()
        if not s:
            return True
        if s.startswith(":"):
            return True
        if s.startswith("event:"):
            return bool(s[6:].strip())
        if s.startswith("id:") or s.startswith("retry:"):
            return bool(s.split(":", 1)[1].strip())
        if s.startswith("data:"):
            payload = s[5:].strip()
            if not payload:
                return False
            if payload in ("[DONE]", "DONE"):
                return True
            try:
                json.loads(payload)
                return True
            except Exception:
                return False
        if s.startswith("{") or s.startswith("["):
            try:
                json.loads(s)
                return True
            except Exception:
                return False
        # unknown tail: could be a partial line/prefix -> keep buffering
        return False

    def _merge_usage(self, u):
        for k, v in u.items():
            if v is not None:
                self._usage[k] = v

    def _process_line(self, line):
        s = line.strip()
        if not s:
            self._event = None
            return []
        if s.startswith(":"):
            return []
        if s.startswith("event:"):
            self._event = s[6:].strip()
            return []
        if s.startswith("id:") or s.startswith("retry:"):
            return []
        if s.startswith("data:"):
            payload = s[5:].strip()
            return self._handle_data(payload)
        if s.startswith("{") or s.startswith("["):
            return self._handle_data(s)
        return []

    def _handle_data(self, payload):
        if not payload:
            return []
        if payload in ("[DONE]", "DONE"):
            if self._done:
                return []
            self._done = True
            return [("done",)]
        try:
            d = json.loads(payload)
        except Exception:
            return [("error", "malformed stream data: " + scrub(payload)[:120])]
        if not isinstance(d, dict):
            return []
        err = d.get("error")
        if err is not None and not any(
            k in d for k in ("choices", "candidates", "delta", "content")
        ):
            if isinstance(err, dict):
                msg = err.get("message") or err.get("type") or err.get("status") or "stream error"
            else:
                msg = str(err)
            return [("error", scrub(str(msg)))]
        if self.kind == "anthropic":
            return self._anthropic_data(d)
        if self.kind == "gemini":
            return self._gemini_data(d)
        return self._openai_data(d)

    # -- Anthropic ---------------------------------------------------------

    def _anthropic_data(self, d):
        out = []
        typ = d.get("type") or self._event or ""
        if typ == "message_start":
            msg = d.get("message") if isinstance(d.get("message"), dict) else {}
            u = msg.get("usage")
            if isinstance(u, dict) and u:
                self._merge_usage(
                    {
                        k: u.get(k)
                        for k in (
                            "input_tokens",
                            "output_tokens",
                            "cache_read_input_tokens",
                        )
                        if u.get(k) is not None
                    }
                )
                out.append(("usage", dict(self._usage)))
            return out
        if typ == "content_block_start":
            idx = d.get("index", 0)
            cb = d.get("content_block") if isinstance(d.get("content_block"), dict) else {}
            ct = cb.get("type")
            if ct == "tool_use":
                cid = cb.get("id") or _synth_id(_to_int(idx, 0) + 1)
                name = cb.get("name") or ""
                self._blocks[idx] = {"id": cid, "name": name}
                out.append(("tool", idx, str(cid), str(name), ""))
            elif ct == "text":
                t = cb.get("text")
                if isinstance(t, str) and t:
                    out.append(("content", t))
            elif ct == "thinking":
                t = cb.get("thinking")
                if t is None:
                    t = cb.get("text")
                if isinstance(t, str) and t:
                    out.append(("reason", t))
            return out
        if typ == "content_block_delta":
            idx = d.get("index", 0)
            delta = d.get("delta") if isinstance(d.get("delta"), dict) else {}
            dt = delta.get("type") or ""
            if not dt:
                if "text" in delta:
                    dt = "text_delta"
                elif "thinking" in delta:
                    dt = "thinking_delta"
                elif "partial_json" in delta:
                    dt = "input_json_delta"
            if dt == "text_delta":
                t = delta.get("text")
                if isinstance(t, str) and t:
                    out.append(("content", t))
            elif dt == "thinking_delta":
                t = delta.get("thinking")
                if t is None:
                    t = delta.get("text")
                if isinstance(t, str) and t:
                    out.append(("reason", t))
            elif dt == "input_json_delta":
                pj = delta.get("partial_json")
                if pj is None:
                    pj = delta.get("partial_json_delta")
                if pj is None:
                    pj = ""
                st = self._blocks.get(idx) if isinstance(idx, int) else None
                if st is None:
                    # fall back: index may be numeric string
                    try:
                        st = self._blocks.get(int(idx))
                    except Exception:
                        st = None
                st = st or {}
                cid = st.get("id") or _synth_id(_to_int(idx, 0) + 1)
                name = st.get("name") or ""
                out.append(("tool", idx if isinstance(idx, int) else _to_int(idx, 0), str(cid), str(name), str(pj)))
            return out
        if typ == "message_delta":
            u = d.get("usage")
            if isinstance(u, dict) and u:
                self._merge_usage(
                    {
                        k: u.get(k)
                        for k in (
                            "input_tokens",
                            "output_tokens",
                            "cache_read_input_tokens",
                        )
                        if u.get(k) is not None
                    }
                )
                out.append(("usage", dict(self._usage)))
            delta = d.get("delta") if isinstance(d.get("delta"), dict) else {}
            sr = delta.get("stop_reason") or d.get("stop_reason")
            if sr:
                fr = _ANTHROPIC_STOP.get(str(sr), str(sr))
                self._finish = fr
                out.append(("finish", fr))
            return out
        if typ == "message_stop":
            if not self._done:
                self._done = True
                out.append(("done",))
            return out
        if typ == "error":
            err = d.get("error")
            if isinstance(err, dict):
                msg = err.get("message") or err.get("type") or "stream error"
            else:
                msg = str(err or "stream error")
            out.append(("error", scrub(str(msg))))
            return out
        return out

    # -- Gemini ------------------------------------------------------------

    def _gemini_data(self, d):
        out = []
        cands = d.get("candidates")
        finish_raw = None
        had_fc = False
        if isinstance(cands, list) and cands and isinstance(cands[0], dict):
            c = cands[0]
            content = c.get("content") if isinstance(c.get("content"), dict) else {}
            parts = content.get("parts") if isinstance(content.get("parts"), list) else []
            for p in parts:
                if not isinstance(p, dict):
                    continue
                fc = p.get("functionCall")
                if fc is None:
                    fc = p.get("function_call")
                if isinstance(fc, dict):
                    name = fc.get("name") or ""
                    args = fc.get("args")
                    if args is None:
                        args = {}
                    if isinstance(args, str):
                        args_str = args
                    else:
                        args_str = json.dumps(args, ensure_ascii=False)
                    self._tool_count += 1
                    idx = self._gem_tool_idx
                    self._gem_tool_idx += 1
                    cid = fc.get("id") or p.get("id") or _synth_id(self._tool_count)
                    out.append(("tool", idx, str(cid), str(name), args_str))
                    had_fc = True
                    continue
                txt = p.get("text")
                if isinstance(txt, str) and txt:
                    if p.get("thought") is True:
                        out.append(("reason", txt))
                    else:
                        out.append(("content", txt))
            finish_raw = c.get("finishReason") or c.get("finish_reason")
        if finish_raw is None and not cands:
            pf = d.get("promptFeedback")
            if isinstance(pf, dict) and pf.get("blockReason"):
                finish_raw = "SAFETY"
        um = d.get("usageMetadata")
        if isinstance(um, dict) and um:
            keep = {}
            for k in ("promptTokenCount", "candidatesTokenCount", "totalTokenCount"):
                if um.get(k) is not None:
                    keep[k] = um.get(k)
            if keep:
                self._merge_usage(keep)
                out.append(("usage", dict(self._usage)))
        if finish_raw:
            fr = _gemini_finish(finish_raw, had_fc)
            self._finish = fr
            out.append(("finish", fr))
        return out

    # -- OpenAI ------------------------------------------------------------

    def _openai_data(self, d):
        out = []
        choices = d.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            c = choices[0]
            delta = c.get("delta") if isinstance(c.get("delta"), dict) else {}
            if not delta and isinstance(c.get("message"), dict):
                delta = c["message"]
            rc = delta.get("reasoning_content")
            if rc is None:
                rc = delta.get("reasoning")
            if isinstance(rc, str) and rc:
                out.append(("reason", rc))
            cont = delta.get("content")
            if isinstance(cont, str) and cont:
                out.append(("content", cont))
            for tcd in delta.get("tool_calls") or []:
                if not isinstance(tcd, dict):
                    continue
                idx = _to_int(tcd.get("index"), 0)
                fn = tcd.get("function") if isinstance(tcd.get("function"), dict) else {}
                st = self._oai_tools.setdefault(idx, {"id": "", "name": ""})
                if tcd.get("id"):
                    st["id"] = str(tcd["id"])
                if fn.get("name"):
                    st["name"] = str(fn["name"])
                if not st["id"]:
                    st["id"] = _synth_id(idx + 1)
                args = fn.get("arguments")
                if args is None:
                    args = ""
                if not isinstance(args, str):
                    args = json.dumps(args, ensure_ascii=False)
                out.append(("tool", idx, st["id"], st["name"], args))
            fr = c.get("finish_reason")
            if fr:
                mapped = str(fr)
                if mapped == "function_call":
                    mapped = "tool_calls"
                self._finish = mapped
                out.append(("finish", mapped))
        u = d.get("usage")
        if isinstance(u, dict) and u:
            self._merge_usage(u)
            out.append(("usage", dict(self._usage)))
        return out
