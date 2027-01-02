# -*- coding: utf-8 -*-
"""Context: one token budget + compaction that preserves evidence (last N tool results)."""
import os
import re


def limit_tokens():
    try:
        return int(os.environ.get("GAMA_CTX_TOKENS") or "120000")
    except Exception:
        return 120000


def budget(model="", reserve_tokens=8000):
    """P2 compaction char budget: model-aware window (gama_compaction), env overrides win."""
    try:
        import gama_compaction as _CMP
        return _CMP.budget_chars(model=model, reserve_tokens=reserve_tokens)
    except Exception:
        try:
            return max(4000, int((limit_tokens() - int(reserve_tokens)) * 4))
        except Exception:
            return 384000


def compact(messages, max_chars=None, keep_recent=8, protect_tools=6):
    try:
        import gama_ctx as _C
        return _C.compact(messages, max_chars=int(max_chars or budget()),
                          keep_recent=int(keep_recent), protect_tools=int(protect_tools))
    except Exception:
        return list(messages or []), {}


COMPACT_MARK = "[compact] "
_DIGEST_HEAD = 200
_DIGEST_TAIL = 300
_DIGEST_MAX = 600
_ARTIFACT_REF_RE = re.compile(r"\[artifact:[^\]]+\]")


def _digest(c, include_artifact_refs=True):
    """COMPACT_DIGEST_V1: bounded evidence digest: head + marker + tail (paths/numbers/errors
    are often at the end). Deterministic; total <= _DIGEST_MAX characters.
    Batch 172: preserves [artifact: ...] refs when include_artifact_refs is on."""
    mid = "\n...[skraceno %d znakova]...\n" % (len(c) - _DIGEST_HEAD - _DIGEST_TAIL)
    d = COMPACT_MARK + c[:_DIGEST_HEAD] + mid + c[-_DIGEST_TAIL:]
    base = d[:_DIGEST_MAX]
    if not include_artifact_refs:
        return base
    refs = []
    seen = set()
    try:
        max_refs = max(1, int(os.environ.get("GAMA_COMPACT_MAX_ARTIFACT_REFS") or 12))
    except Exception:
        max_refs = 12
    for ref in _ARTIFACT_REF_RE.findall(c):
        r = " ".join(str(ref).split())[:240]
        if r and r not in seen:
            seen.add(r)
            if len(refs) < max_refs:
                refs.append(r)
    if not refs:
        return base
    ref_block = "Artifacts: " + " ; ".join(refs)
    if len(base) + 1 + len(ref_block) <= _DIGEST_MAX:
        return base + "\n" + ref_block
    # Reserve room for artifact refs, trim rest while keeping the [compact] marker.
    room = _DIGEST_MAX - len(ref_block) - 1
    if room < len(COMPACT_MARK):
        ref_block = ref_block[:max(0, _DIGEST_MAX - len(COMPACT_MARK) - 1)]
        room = _DIGEST_MAX - len(ref_block) - 1
    if room <= len(COMPACT_MARK):
        return (COMPACT_MARK + ref_block)[:_DIGEST_MAX]
    return (base[:room].rstrip() + "\n" + ref_block)[:_DIGEST_MAX]


def compact_messages(messages, max_chars=60000, keep_recent=8, include_artifact_refs=True):
    """P2_COMPACT_V1 + COMPACT_DIGEST_V1: if total chars > max_chars, replace older tool messages
    with a bounded evidence digest (head ~200 + tail ~300, <=600 characters).
    Preserves: system (index 0), first user message, all system/user and last keep_recent verbatim.
    Idempotent: already compacted messages (prefix '[compact] ') are left untouched.
    Returns (messages, number_compacted)."""
    try:
        msgs = list(messages or [])
        total = sum(len(str(m.get("content") or "")) for m in msgs if isinstance(m, dict))
        if total <= int(max_chars or 60000):
            return msgs, 0
        first_user = next((i for i, m in enumerate(msgs) if isinstance(m, dict) and m.get("role") == "user"), None)
        tail_start = max(0, len(msgs) - int(keep_recent or 8))
        out = []
        n = 0
        for i, m in enumerate(msgs):
            if not isinstance(m, dict):
                out.append(m); continue
            if i == 0 or i == first_user or i >= tail_start or m.get("role") in ("system", "user"):
                out.append(m); continue
            if m.get("role") == "tool":
                c = str(m.get("content") or "")
                if len(c) > _DIGEST_MAX and not c.startswith(COMPACT_MARK):
                    nm = dict(m)
                    nm["content"] = _digest(c, include_artifact_refs=include_artifact_refs)
                    out.append(nm); n += 1; continue
            out.append(m)
        return out, n
    except Exception:
        return list(messages or []), 0
