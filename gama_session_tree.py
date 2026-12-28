"""Small, dependency-free transcript import and session-tree helpers."""

import json
import re
from typing import Any, Dict, Iterable, List


MAX_MESSAGE = 200_000
_SECRET_PATTERNS = (
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{8,}|github_pat_[A-Za-z0-9_]{8,}|AKIA[A-Z0-9]{12,}|xoxb-[A-Za-z0-9-]{8,})\b"),
    re.compile(r"(?i)\b(password|token|api[_-]?key)\s*[:=]\s*([^\s,;]+)"),
)


def _clean(value: Any) -> str:
    if isinstance(value, str):
        text = value
    elif value is None:
        text = ""
    elif isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    else:
        text = str(value)
    for pattern in _SECRET_PATTERNS:
        if pattern.pattern.lower().startswith(r"(?i)\b(password"):
            text = pattern.sub(lambda m: m.group(1) + "=[REDACTED]", text)
        else:
            text = pattern.sub("[REDACTED]", text)
    return text[:MAX_MESSAGE]


def msg_text(content: Any) -> str:
    """Turn provider-specific content into safe, bounded plain text."""
    if isinstance(content, str):
        return _clean(content)
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                kind = item.get("type")
                if kind in ("input_text", "output_text", "text") or "text" in item:
                    parts.append(str(item.get("text", "")))
                elif "content" in item:
                    parts.append(msg_text(item["content"]))
        return _clean("\n".join(parts))
    return _clean(content)


def _lines(raw: Any) -> List[Any]:
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", "replace")
    if isinstance(raw, list):
        return raw
    if not isinstance(raw, str):
        return []
    raw = raw.strip()
    if not raw:
        return []
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, list) else [obj]
    except Exception:
        out = []
        for line in raw.splitlines():
            try:
                out.append(json.loads(line))
            except Exception:
                continue
        return out


def _result(fmt: str, messages: List[Dict[str, str]], session_id=None, warnings=None, meta=None):
    return {"ok": True, "format": fmt, "session_id": session_id, "messages": messages,
            "count": len(messages), "warnings": warnings or [], "meta": meta or {}}


def parse_codex_session(raw: Any) -> Dict[str, Any]:
    items, messages, warnings, meta, sid = _lines(raw), [], [], {}, None
    for obj in items:
        if not isinstance(obj, dict):
            warnings.append("ignored non-object record")
            continue
        payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else obj
        typ = payload.get("type", obj.get("type"))
        if typ == "session_meta":
            meta.update(payload)
            sid = sid or payload.get("id") or payload.get("session_id")
        elif typ == "response_item":
            p = payload.get("payload") if isinstance(payload.get("payload"), dict) else payload
            if p.get("type") == "message" and p.get("role") in ("user", "assistant"):
                text = msg_text(p.get("content", ""))
                if text:
                    messages.append({"role": p["role"], "content": text})
        elif typ in ("user_message", "agent_message"):
            role = "user" if typ == "user_message" else "assistant"
            text = msg_text(payload.get("message", payload.get("text", payload.get("content", ""))))
            if text:
                messages.append({"role": role, "content": text})
    return _result("codex", messages, sid, warnings, meta)


def parse_claude_session(raw: Any) -> Dict[str, Any]:
    items, messages, warnings, meta, sid, tree = _lines(raw), [], [], {}, None, []
    for obj in items:
        if not isinstance(obj, dict) or obj.get("type") not in ("user", "assistant"):
            continue
        msg = obj.get("message") if isinstance(obj.get("message"), dict) else obj
        role = msg.get("role") or obj.get("type")
        if role not in ("user", "assistant"):
            continue
        text = msg_text(msg.get("content", obj.get("content", "")))
        if text:
            messages.append({"role": role, "content": text})
        sid = sid or obj.get("sessionId") or obj.get("session_id")
        if obj.get("uuid"):
            tree.append({"sid": obj["uuid"], "parent_sid": obj.get("parentUuid"),
                         "ts": obj.get("timestamp"), "title": text[:120]})
    if sid:
        meta["sessionId"] = sid
    if tree:
        meta["tree"] = tree
    return _result("claude", messages, sid, warnings, meta)


def parse_generic(raw: Any) -> Dict[str, Any]:
    items, messages, warnings = _lines(raw), [], []
    for obj in items:
        if not isinstance(obj, dict) or obj.get("role") not in ("user", "assistant"):
            continue
        text = msg_text(obj.get("content", ""))
        if text:
            messages.append({"role": obj["role"], "content": text})
    if not items and raw not in ([], "", None):
        return {"ok": False, "format": "generic", "session_id": None, "messages": [], "count": 0,
                "warnings": ["invalid JSON/JSONL input"], "meta": {}}
    return _result("generic", messages, None, warnings, {})


def detect_format(raw: Any, filename: str = "") -> str:
    name = str(filename).lower()
    if "claude" in name:
        return "claude"
    items = _lines(raw)
    for obj in items:
        if isinstance(obj, dict):
            if obj.get("sessionId") or obj.get("parentUuid") or obj.get("uuid"):
                return "claude"
            p = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
            if p.get("type") in ("session_meta", "response_item", "user_message", "agent_message"):
                return "codex"
    return "generic"


def parse_transcript(raw: Any, fmt: str = "auto", filename: str = "") -> Dict[str, Any]:
    chosen = detect_format(raw, filename) if fmt in (None, "", "auto") else str(fmt).lower()
    parser = {"codex": parse_codex_session, "claude": parse_claude_session,
              "generic": parse_generic}.get(chosen)
    if parser is None:
        return {"ok": False, "format": chosen, "session_id": None, "messages": [], "count": 0,
                "warnings": ["unknown format"], "meta": {}}
    return parser(raw)


def _redact_summary_text(text):
    s = str(text or "")
    try:
        import gama_redact as _gr
        s = _gr._redact_secrets(s)
    except Exception:
        pass
    # independent local redaction (works even if gama_redact is disabled/unavailable)
    for pattern in _SECRET_PATTERNS:
        if pattern.pattern.lower().startswith(r"(?i)\b(password"):
            s = pattern.sub(lambda m: m.group(1) + "=[REDACTED]", s)
        else:
            s = pattern.sub("[REDACTED]", s)
    s = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}", r"\1[REDACTED]", s)
    return s


def summarize_branch(records, sid, summarize_fn=None, max_chars=2000):
    """Summarize a session-tree branch/node (subtree rooted at sid).

    Deterministic when summarize_fn is None; optional summarize_fn(raw_text) is
    called once on the redacted raw branch text. Secrets are redacted before
    persistence/display. Cycles are bounded by build_tree and visited set.
    """
    recs = list(records or [])
    if not any(isinstance(r, dict) and str(r.get("sid")) == str(sid) for r in recs):
        return {"ok": False, "err": "sid not found", "sid": str(sid), "nodes": 0,
                "messages": 0, "summary": "", "redacted": True}
    tree = build_tree(recs)
    if not tree.get("ok"):
        return {"ok": False, "err": "tree build failed", "sid": str(sid), "nodes": 0,
                "messages": 0, "summary": "", "redacted": True}
    children = {}
    for e in tree.get("edges") or []:
        children.setdefault(str(e.get("from")), []).append(str(e.get("to")))
    order = []
    seen = set()
    stack = [str(sid)]
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        order.append(cur)
        for ch in sorted(children.get(cur, []), reverse=True):
            if ch not in seen:
                stack.append(ch)
    by_sid = {str(r.get("sid")): r for r in recs if isinstance(r, dict) and r.get("sid") is not None}
    lines = ["BRANCH %s: nodes=%d" % (sid, len(order))]
    total_msgs = 0
    for node_sid in order:
        rec = by_sid.get(node_sid) or {}
        msgs = rec.get("messages") if isinstance(rec.get("messages"), list) else []
        if not msgs and rec.get("content"):
            msgs = [{"role": rec.get("role") or "user", "content": rec.get("content")}]
        total_msgs += len(msgs)
        title = _clean(rec.get("title") or "")[:120]
        lines.append("- %s%s (msgs=%d)" % (node_sid, (" — " + title) if title else "", len(msgs)))
        for m in msgs[:4]:
            if not isinstance(m, dict):
                continue
            role = str(m.get("role") or "")[:12]
            txt = _redact_summary_text(msg_text(m.get("content", "")))[:220].replace("\n", " ")
            if txt:
                lines.append("  %s: %s" % (role, txt))
        if len(msgs) > 4:
            last = msgs[-1]
            if isinstance(last, dict):
                txt = _redact_summary_text(msg_text(last.get("content", "")))[:220].replace("\n", " ")
                if txt:
                    lines.append("  last %s: %s" % (str(last.get("role") or "")[:12], txt))
    raw = "\n".join(lines)
    raw = _redact_summary_text(raw)
    summary = raw[:max(200, int(max_chars or 2000))]
    if callable(summarize_fn):
        try:
            out = summarize_fn(_redact_summary_text(raw))
            if isinstance(out, str) and out.strip():
                summary = _redact_summary_text(out.strip())[:max(200, int(max_chars or 2000))]
        except Exception as e:
            return {"ok": False, "err": "summarize_fn: %s" % type(e).__name__,
                    "sid": str(sid), "nodes": len(order), "messages": total_msgs,
                    "summary": _redact_summary_text(raw)[:max(200, int(max_chars or 2000))],
                    "redacted": True}
    return {"ok": True, "sid": str(sid), "nodes": len(order), "messages": total_msgs,
            "summary": summary, "redacted": True, "chars": len(summary)}


def build_tree(records: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    nodes, by_id, warnings = [], {}, []
    for rec in records or []:
        if not isinstance(rec, dict) or rec.get("sid") is None:
            warnings.append("ignored record without sid")
            continue
        sid = str(rec["sid"])
        node = {"sid": sid}
        for key in ("parent_sid", "ts", "title"):
            if key in rec and rec[key] is not None:
                node[key] = str(rec[key]) if key != "ts" else rec[key]
        if sid in by_id:
            warnings.append("duplicate sid: " + sid)
            continue
        by_id[sid] = node
        nodes.append(node)
    parent = {n["sid"]: n.get("parent_sid") for n in nodes if n.get("parent_sid") in by_id}
    # Iterative DFS (same one-back-edge-per-cycle result as recursive, no RecursionError).
    state, blocked = {}, set()
    for n in nodes:
        sid0 = n["sid"]
        if state.get(sid0) == 2:
            continue
        path = []
        on_path = set()
        cur = sid0
        while cur is not None and state.get(cur) != 2:
            if cur in on_path:
                # back-edge cur -> ... : remove edge at the node pointing to cur
                blocked.add(path[-1] if path else cur)
                break
            state[cur] = 1
            path.append(cur)
            on_path.add(cur)
            p = parent.get(cur)
            if not p:
                break
            if state.get(p) == 1:
                blocked.add(cur)
                break
            cur = p
        for x in path:
            state[x] = 2
    edges = []
    for n in nodes:
        sid = n["sid"]
        p = parent.get(sid)
        if p and sid not in blocked:
            edges.append({"from": p, "to": sid})
    roots = [n["sid"] for n in nodes if n["sid"] not in parent or n["sid"] in blocked]
    return {"ok": True, "count": len(nodes), "roots": roots, "nodes": nodes, "edges": edges,
            "warnings": warnings + (["cycle edge removed"] if blocked else [])}
