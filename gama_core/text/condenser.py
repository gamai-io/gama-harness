# -*- coding: utf-8 -*-
"""Multi-strategy context condenser (opt-in). Stdlib only, bez mreze.

condense(messages, strategy, max_chars, keep_recent, summarizer)
  -> (new_messages, info). Cuva system poruke, prvu user poruku i zadnjih
keep_recent poruka verbatim; tool parovi (assistant tool_calls + tool
rezultati) ostaju zajedno ili se uklanjaju zajedno. Ne mutira ulaz.
Batch 172: optional deterministic structured summary (GAMA_COMPACT_STRUCTURED=1).
"""
import copy
import hashlib
import json
import os
import re

STRATEGIES = ("observation_masking", "recent_n", "llm_summary", "structured")
MASK_MIN = 200       # kraci tool outputi se ne maskiraju
DIGEST_HEAD = 80
SUMMARY_MAX = 4000
STRUCTURED_SUMMARY_MAX = 4000
STRUCTURED_MAX_ARTIFACT_REFS = 12

__all__ = ["STRATEGIES", "condense"]

_PATH_RE = re.compile(r"(?:/[\w.@+-]+){2,}\.[A-Za-z0-9]{1,8}")
_ARTIFACT_REF_RE = re.compile(r"\[artifact:[^\]]+\]")
_ERROR_RE = re.compile(r"(?i)(traceback|exception|error|errno|failed|failure|fatal|panic|denied|blocked)")


def _env_on(name, default="0"):
    try:
        v = str(os.environ.get(name, default)).strip().lower()
        return v not in ("", "0", "false", "off", "no")
    except Exception:
        return False


def _env_int(name, default, lo=1):
    try:
        v = int(str(os.environ.get(name, default)).strip())
        return max(lo, v)
    except Exception:
        return default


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


def _msg_text(m):
    c = m.get("content")
    if isinstance(c, str):
        return c
    if c is None:
        return ""
    try:
        return json.dumps(c, ensure_ascii=False, default=str)
    except Exception:
        return str(c)


def _norm_ws(s, limit):
    try:
        t = " ".join(str(s or "").split())
    except Exception:
        t = ""
    return t[:limit]


def _structured_block(msgs, summary_max, max_refs):
    """Deterministic bounded structured summary compatible with Cilj/Stanje convention."""
    user_texts = []
    asst_texts = []
    tool_texts = []
    all_texts = []
    errors, files, refs = [], [], []
    seen_err, seen_files, seen_refs = set(), set(), set()
    for m in msgs:
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "")
        txt = _msg_text(m)
        if txt:
            all_texts.append(txt[:4000])
        if role == "user":
            t = _norm_ws(txt, 300)
            if t:
                user_texts.append(t)
        elif role == "assistant":
            t = _norm_ws(txt, 300)
            if t:
                asst_texts.append(t)
        elif role == "tool":
            tool_texts.append(txt[:4000])
        if role in ("tool", "assistant", "user", "system"):
            for ref in _ARTIFACT_REF_RE.findall(txt):
                r = _norm_ws(ref, 240)
                if r and r not in seen_refs:
                    seen_refs.add(r)
                    if len(refs) < max_refs:
                        refs.append(r)
            for fp in _PATH_RE.findall(txt):
                if fp not in seen_files:
                    seen_files.add(fp)
                    if len(files) < 12:
                        files.append(fp)
            for line in txt.splitlines():
                if _ERROR_RE.search(line):
                    e = _norm_ws(line, 200)
                    if e and e not in seen_err:
                        seen_err.add(e)
                        if len(errors) < 5:
                            errors.append(e)
    joined = "\n".join(all_texts)

    objective = user_texts[0] if user_texts else ""
    work_state = asst_texts[-1] if asst_texts else ""
    if not work_state and tool_texts:
        work_state = _norm_ws(tool_texts[-1], 300)
    decisions = []
    for t in user_texts[-3:]:
        if t and t not in decisions:
            decisions.append(t[:140])
    if not decisions and asst_texts:
        decisions.append(asst_texts[-1][:140])
    if not files:
        files = sorted(set(_PATH_RE.findall(joined)))[:12]
    next_move = user_texts[-1] if user_texts else "nastaviti po zadnjem zahtjevu"
    lines = [
        "Cilj: " + (objective or "-"),
        "Stanje: " + (work_state or "-"),
        "Odluke: " + ("; ".join(decisions) if decisions else "-"),
        "Datoteke: " + (", ".join(files) if files else "-"),
        "Otvorene greske: " + ("; ".join(errors) if errors else "-"),
        "Artifact refs: " + ("; ".join(refs) if refs else "-"),
        "Sljedece: " + (next_move or "-"),
    ]
    out = "\n".join(lines)
    if len(out) > summary_max:
        out = out[:max(0, summary_max - 3)] + "..."
    return out


def condense(messages, strategy="observation_masking", max_chars=60000,
             keep_recent=8, summarizer=None):
    msgs = [m for m in (messages or []) if isinstance(m, dict)]
    before = _total(msgs)
    notes = []
    used = strategy
    structured_flag = _env_on("GAMA_COMPACT_STRUCTURED", "0")
    if strategy not in STRATEGIES:
        notes.append("unknown strategy %r; using observation_masking" % (strategy,))
        used = "observation_masking"
    elif strategy == "structured":
        if not structured_flag:
            notes.append("structured compaction disabled; using observation_masking")
            used = "observation_masking"
    elif structured_flag and strategy in ("observation_masking", "llm_summary"):
        used = "structured"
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
    elif used == "structured":
        old = [i for i in range(len(msgs)) if i not in prot]
        if not old:
            new = [copy.deepcopy(m) for m in msgs]
            notes.append("nothing to summarize")
        else:
            try:
                summary_max = _env_int("GAMA_COMPACT_SUMMARY_MAX", STRUCTURED_SUMMARY_MAX, lo=64)
                max_refs = _env_int("GAMA_COMPACT_MAX_ARTIFACT_REFS", STRUCTURED_MAX_ARTIFACT_REFS, lo=1)
                s = _structured_block(msgs, summary_max, max_refs)
                marker = {"role": "system", "content": "[summary] " + s}
                new, placed = [], False
                for i, m in enumerate(msgs):
                    if i in prot:
                        new.append(copy.deepcopy(m))
                    elif not placed:
                        new.append(marker)
                        placed = True
                notes.append("structured summary of %d messages" % len(old))
            except Exception as exc:  # fail-safe: bez gubitka konteksta
                notes.append("structured failed (%s); fell back to observation_masking" % type(exc).__name__)
                info["strategy"] = "observation_masking"
                new = mask_path()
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
