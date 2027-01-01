# -*- coding: utf-8 -*-
"""Media payload recovery (OpenCode 2.4.6 parity). stdlib only.

When a provider rejects a request because inline media (images/audio/video) made the
payload too large, strip inline media from older messages and retry.
"""
import copy
import json
import re

_LIMIT_RE = re.compile(r"attachment|image|media|payload|size|too many|too large|request entity", re.I)
_PLACEHOLDER = "[older media removed to fit payload limit]"
_MEDIA_TYPES = {"image", "image_url", "input_image", "audio", "input_audio", "audio_url",
                "video", "video_url", "input_video"}


def is_media_limit_error(status_code, body_text):
    """413 -> always; 400 -> only when body mentions attachment/image/media/payload/size/too many."""
    try:
        code = int(status_code)
    except (TypeError, ValueError):
        return False
    if code == 413:
        return True
    if code == 400:
        return bool(_LIMIT_RE.search(str(body_text or "")))
    return False


def _is_inline(part):
    """True for a media content part carrying inline (base64/data URL) data."""
    if not isinstance(part, dict) or part.get("type") not in _MEDIA_TYPES:
        return False
    if part.get("type") == "input_audio":
        return True
    for key in ("image_url", "video_url", "audio_url"):
        v = part.get(key)
        if v is not None:
            url = v.get("url") if isinstance(v, dict) else v
            return isinstance(url, str) and url.startswith("data:")
    src = part.get("source")
    if isinstance(src, dict):
        return src.get("type") == "base64" or "data" in src
    if isinstance(part.get("data"), str) or isinstance(part.get("b64_json"), str):
        return True
    iu = part.get("url")
    return isinstance(iu, str) and iu.startswith("data:")


def _part_bytes(part):
    try:
        return len(json.dumps(part, ensure_ascii=False).encode("utf-8"))
    except Exception:
        return 0


def _iter_parts(msg):
    c = msg.get("content") if isinstance(msg, dict) else None
    if isinstance(c, list):
        for p in c:
            yield p


def estimate_media_bytes(messages):
    """Approximate bytes taken by inline media parts across all messages."""
    total = 0
    for m in messages or []:
        for p in _iter_parts(m):
            if _is_inline(p):
                total += _part_bytes(p)
    return total


def trim_old_media(messages, keep_last=1):
    """Deep-copy messages and drop inline media from all but the last `keep_last`
    media-bearing messages. Text, tool_calls and tool_call_id are preserved.
    Returns (new_messages, removed_count, saved_bytes). Input is not mutated."""
    new = copy.deepcopy(list(messages or []))
    keep_last = max(0, int(keep_last or 0))
    idxs = [i for i, m in enumerate(new) if any(_is_inline(p) for p in _iter_parts(m))]
    targets = idxs[:-keep_last] if keep_last else idxs
    removed = saved = 0
    for i in targets:
        m = new[i]
        kept = []
        for p in m["content"]:
            if _is_inline(p):
                removed += 1
                saved += _part_bytes(p)
            else:
                kept.append(p)
        if not any(isinstance(p, dict) and p.get("type") in ("text", "input_text") and p.get("text")
                   for p in kept):
            kept.append({"type": "text", "text": _PLACEHOLDER})
        m["content"] = kept
    return new, removed, saved


def recover_payload(messages, status_code=None, body_text="", keep_last=1, max_bytes=None):
    """Try to recover from a media-size error. Returns dict:
    {recovered, messages, removed, saved_bytes}. If status_code is given and is not a
    media-limit error, nothing is changed. Falls back to keep_last=0 when max_bytes
    is still exceeded."""
    if status_code is not None and not is_media_limit_error(status_code, body_text):
        return {"recovered": False, "messages": messages, "removed": 0, "saved_bytes": 0}
    new, n, saved = trim_old_media(messages, keep_last=keep_last)
    if max_bytes is not None and keep_last > 0 and estimate_media_bytes(new) > max_bytes:
        new, n, saved = trim_old_media(messages, keep_last=0)
    return {"recovered": n > 0, "messages": new if n else messages, "removed": n, "saved_bytes": saved}
