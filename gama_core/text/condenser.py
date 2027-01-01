# -*- coding: utf-8 -*-
"""Multi-strategy context condenser (opt-in). Stdlib only, bez mreze.

condense(messages, strategy, max_chars, keep_recent, summarizer)
  -> (new_messages, info). Cuva system poruke, prvu user poruku i zadnjih
keep_recent poruka verbatim; tool parovi (assistant tool_calls + tool
rezultati) ostaju zajedno ili se uklanjaju zajedno. Ne mutira ulaz.
"""
import copy
import hashlib
import json

STRATEGIES = ("observation_masking", "recent_n", "llm_summary")
MASK_MIN = 200       # kraci tool outputi se ne maskiraju
DIGEST_HEAD = 80
SUMMARY_MAX = 4000

__all__ = ["STRATEGIES", "condense"]


def _clen(m):
    c = m.get("content")
    if isinstance(c, str):
        n = len(c)
    elif c is None:
        n = 0
    else:
        n = len(json.dumps(c, ensure_ascii=False, default=str))
    if m.get("tool_calls"):
        n += len(json.dumps(m["tool_calls"], ensure_ascii=False, default=str, sort_keys=True))
    return n


def _total(msgs):
    return sum(_clen(m) for m in msgs)


def _call_ids(m):
    ids = set()
    for tc in m.get("tool_calls") or []:
        if isinstance(tc, dict) and tc.get("id"):
            ids.add(tc["id"])
    return ids


def _groups(msgs):
    """Grupe indeksa; assistant tool_calls + njegovi tool odgovori = jedna grupa."""
    groups, owner = [], {}
    for i, m in enumerate(msgs):
        tcid = m.get("tool_call_id") if m.get("role") == "tool" else None
        if tcid is not None and tcid in owner:
            groups[owner[tcid]].append(i)
            continue
        groups.append([i])
        for cid in _call_ids(m):
            owner[cid] = len(groups) - 1
    return groups


def _protected(msgs, keep_recent):
    prot = set()
    first_user = False
    for i, m in enumerate(msgs):
        if m.get("role") == "system":
            prot.add(i)
        elif m.get("role") == "user" and not first_user:
            prot.add(i)
            first_user = True
    k = max(0, int(keep_recent))
    if k:
        prot.update(range(max(0, len(msgs) - k), len(msgs)))
    for g in _groups(msgs):  # pairing: grupa je zasticena ako je bilo koji clan
        if any(i in prot for i in g):
            prot.update(g)
    return prot


def _mask(msgs, prot):
    out, n = [], 0
    for i, m in enumerate(msgs):
        m = copy.deepcopy(m)
        c = m.get("content")
        if i not in prot and m.get("role") == "tool" and isinstance(c, str) and len(c) > MASK_MIN:
            head = " ".join(c[:DIGEST_HEAD].split())
            sha = hashlib.sha256(c.encode("utf-8")).hexdigest()[:8]
            m["content"] = "[observation masked: %d chars, sha256:%s, head: %s]" % (len(c), sha, head)
            n += 1
        out.append(m)
    return out, n


def condense(messages, strategy="observation_masking", max_chars=60000,
             keep_recent=8, summarizer=None):
    msgs = [m for m in (messages or []) if isinstance(m, dict)]
    before = _total(msgs)
    notes = []
    used = strategy
    if strategy not in STRATEGIES:
        notes.append("unknown strategy %r; using observation_masking" % (strategy,))
        used = "observation_masking"
    info = {"strategy": used, "compacted": False, "chars_before": before,
            "chars_after": before, "notes": notes}
    if before <= max_chars:
        return copy.deepcopy(msgs), info
    prot = _protected(msgs, keep_recent)

    def mask_path():
        new, n = _mask(msgs, prot)
        notes.append("masked %d tool outputs" % n)
        return new

    if used == "observation_masking":
        new = mask_path()
    elif used == "recent_n":
        drop = set()
        for g in _groups(msgs):
            if not any(i in prot for i in g):
                drop.update(g)
        new = [copy.deepcopy(m) for i, m in enumerate(msgs) if i not in drop]
        notes.append("dropped %d messages" % len(drop))
    else:  # llm_summary
        old = [i for i in range(len(msgs)) if i not in prot]
        if not callable(summarizer):
            notes.append("summarizer not callable; fell back to observation_masking")
            info["strategy"] = "observation_masking"
            new = mask_path()
        elif not old:
            new = [copy.deepcopy(m) for m in msgs]
            notes.append("nothing to summarize")
        else:
            try:
                s = summarizer(copy.deepcopy([msgs[i] for i in old]))
                if not isinstance(s, str):
                    raise TypeError("summarizer must return str")
            except Exception as exc:  # fail-safe: bez gubitka konteksta
                notes.append("summarizer failed (%s); fell back to observation_masking" % type(exc).__name__)
                info["strategy"] = "observation_masking"
                new = mask_path()
            else:
                if len(s) > SUMMARY_MAX:
                    s = s[:SUMMARY_MAX - 3] + "..."
                marker = {"role": "system", "content": "[summary] " + s}
                new, placed = [], False
                for i, m in enumerate(msgs):
                    if i in prot:
                        new.append(copy.deepcopy(m))
                    elif not placed:
                        new.append(marker)
                        placed = True
                notes.append("summarized %d messages" % len(old))
    info["chars_after"] = _total(new)
    info["compacted"] = new != msgs
    return new, info
