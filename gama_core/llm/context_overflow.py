# -*- coding: utf-8 -*-
"""Reactive context-overflow detection + deterministic message recovery.

Pure stdlib (no network, no global state). Never mutates its input and never raises.

Public API:
  is_overflow(err_text, status=None) -> bool
  recover(messages, model="", level=0, keep_recent=4, hard_chars=None)
      -> (new_messages, info) with info={changed, level, chars_before, chars_after}
"""
import copy
import json
import os
import re

__all__ = ["is_overflow", "recover"]

# Provider overflow wording: OpenAI, Anthropic, DeepSeek, OpenRouter, Ollama, vLLM, ...
_OVERFLOW_RE = re.compile(
    r"(?:"
    r"maximum\s+context\s+length"
    r"|context[_\s-]?length[_\s-]?exceeded"
    r"|context\s+length"
    r"|prompt\s+is\s+too\s+long"
    r"|reduce\s+the\s+length\s+of\s+the\s+messages"
    r"|too\s+many\s+tokens"
    r"|exceeds?\s+(?:the\s+)?(?:available\s+)?context"
    r"|\bn_ctx\b"
    r"|max_model_len"
    r"|input\s+is\s+too\s+long"
    r"|tokens?\s*>\s*.*?maximum"
    r"|context\s+window.{0,30}?exceed"
    r"|max_tokens.*?context"
    r"|exceed(?:s|ed)?\s+.{0,20}?context\s+(?:length|window|limit)"
    r"|context\s+(?:window|length)\s+(?:is\s+)?(?:exceeded|too\s+small)"
    r")",
    re.I | re.S,
)

_NON_OVERFLOW_STATUS = (400, 413, 422)

# Auth / rate-limit / 5xx / timeout wording must never be treated as overflow.
_HARD_NON_OVERFLOW_RE = re.compile(
    r"(?i)(?:"
    r"unauthorized|authentication|invalid\s+api\s+key|incorrect\s+api\s+key|"
    r"rate[\s_-]?limit|too\s+many\s+requests|\b429\b|"
    r"\b(?:timeout|timed[\s_-]?out)\b|\b5\d\d\b|"
    r"internal\s+server\s+error|bad\s+gateway|service\s+unavailable"
    r")"
)


def _err_text_to_str(err_text):
    if err_text is None:
        return ""
    if isinstance(err_text, str):
        return err_text
    if isinstance(err_text, (bytes, bytearray)):
        try:
            return err_text.decode("utf-8", "replace")
        except Exception:
            return str(err_text)
    if isinstance(err_text, dict):
        try:
            return json.dumps(err_text, ensure_ascii=False, default=str)
        except Exception:
            return str(err_text)
    try:
        return str(err_text)
    except Exception:
        return ""


def is_overflow(err_text, status=None):
    """True when an error payload/status indicates a context-window overflow."""
    try:
        if err_text is None and status is None:
            return False
        sc = None
        if status is not None:
            try:
                sc = int(status)
            except Exception:
                m = re.search(r"\d+", str(status))
                if not m:
                    return False
                sc = int(m.group(0))
            if sc not in _NON_OVERFLOW_STATUS:
                return False
        text = _err_text_to_str(err_text)
        if not text:
            return False
        if not _OVERFLOW_RE.search(text):
            return False
        if sc is None and _HARD_NON_OVERFLOW_RE.search(text):
            return False
        return True
    except Exception:
        return False


def _msg_chars(m):
    if not isinstance(m, dict):
        return 0
    c = m.get("content")
    if c is None:
        n = 0
    elif isinstance(c, str):
        n = len(c)
    else:
        try:
            n = len(json.dumps(c, ensure_ascii=False, default=str))
        except Exception:
            n = len(str(c))
    tc = m.get("tool_calls")
    if tc:
        try:
            n += len(json.dumps(tc, ensure_ascii=False, default=str, sort_keys=True))
        except Exception:
            n += len(str(tc))
    return n


def _total(msgs):
    try:
        return sum(_msg_chars(m) for m in (msgs or []))
    except Exception:
        return 0


def _copy_msgs(msgs):
    try:
        return copy.deepcopy(list(msgs or []))
    except Exception:
        out = []
        for m in (msgs or []):
            try:
                out.append(copy.deepcopy(m))
            except Exception:
                out.append(m)
        return out


def _env_int(name, default, lo=None, hi=None):
    try:
        v = int(os.environ.get(name, "") or default)
    except Exception:
        try:
            v = int(default)
        except Exception:
            v = 0
    if lo is not None and v < lo:
        v = lo
    if hi is not None and v > hi:
        v = hi
    return v


def _budget_chars(model=""):
    try:
        from gama_agent.context import budget as _budget
        b = int(_budget(model=model) or 0)
        if b > 0:
            return b
    except Exception:
        pass
    try:
        import gama_compaction as _CMP
        b = int(_CMP.budget_chars(model=model) or 0)
        if b > 0:
            return b
    except Exception:
        pass
    try:
        return max(4000, int(os.environ.get("GAMA_CTX_TOKENS", "120000") or 120000) * 4)
    except Exception:
        return 480000


def _truncate_str(c, hard):
    if not isinstance(c, str):
        return c
    try:
        hard = int(hard)
    except Exception:
        hard = 2000
    if hard <= 0 or len(c) <= hard:
        return c
    marker = "\n...[truncated]...\n"
    if hard <= len(marker) + 8:
        return c[:hard]
    keep = hard - len(marker)
    head = keep // 2
    tail = keep - head
    return c[:head] + marker + c[-tail:]


def _truncate_content(c, hard):
    if c is None:
        return c
    if isinstance(c, str):
        return _truncate_str(c, hard)
    if isinstance(c, list):
        out = []
        for part in c:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                np = dict(part)
                np["text"] = _truncate_str(part["text"], hard)
                out.append(np)
            else:
                out.append(part)
        return out
    return c


def _tool_groups(msgs):
    """Assistant tool_calls + its contiguous tool results = one group of indices."""
    groups = []
    i = 0
    n = len(msgs)
    while i < n:
        m = msgs[i]
        if isinstance(m, dict) and m.get("role") == "assistant" and m.get("tool_calls"):
            ids = set()
            for tc in (m.get("tool_calls") or []):
                if isinstance(tc, dict) and tc.get("id"):
                    ids.add(tc.get("id"))
            g = [i]
            j = i + 1
            while j < n and isinstance(msgs[j], dict) and msgs[j].get("role") == "tool":
                tcid = msgs[j].get("tool_call_id")
                if ids and tcid and tcid not in ids:
                    break
                g.append(j)
                j += 1
            groups.append(g)
            i = j if len(g) > 1 else i + 1
        else:
            i += 1
    return groups


def _level3_hard(msgs, hard_chars, keep_recent):
    src = [m for m in msgs if isinstance(m, dict)]
    n = len(src)
    keep = set()
    first_user = None
    last_user = None
    for i, m in enumerate(src):
        role = m.get("role")
        if role == "system":
            keep.add(i)
        elif role == "user":
            if first_user is None:
                first_user = i
            last_user = i
    if first_user is not None:
        keep.add(first_user)
    if last_user is not None:
        keep.add(last_user)
    kr = max(0, int(keep_recent or 0))
    if kr:
        # keep_recent here is intentionally small; keep last kr messages as well
        # only when there is no explicit last-user anchor beyond it.
        pass
    groups = _tool_groups(src)
    for g in groups[-2:]:
        keep.update(g)
    if not keep:
        if not n:
            return []
        keep.add(min(n - 1, 0))
    out = []
    for i in sorted(keep):
        if i < 0 or i >= n:
            continue
        m = copy.deepcopy(src[i])
        if m.get("role") != "system":
            if "content" in m:
                m["content"] = _truncate_content(m.get("content"), hard_chars)
        out.append(m)
    return out


def recover(messages, model="", level=0, keep_recent=4, hard_chars=None):
    """Deterministically shrink messages for a context-overflow retry.

    level 1: mild compact (~0.5 budget, keep_recent) via compact_messages/condenser
    level 2: aggressive compact (~0.25 budget, keep 2, protect_tools=0)
    level 3: keep system + first/last user + last 2 tool pairs, hard-truncate content
    Never mutates input; returns original copy with changed=False if nothing shrinks.
    """
    try:
        lv = int(level or 0)
    except Exception:
        lv = 0
    if lv <= 0:
        lv = 1
    if lv > 3:
        lv = 3
    try:
        before = _total(messages)
    except Exception:
        before = 0
    fail_info = {"changed": False, "level": lv, "chars_before": before, "chars_after": before}
    try:
        orig_msgs = [m for m in (messages or []) if isinstance(m, dict)]
        if not orig_msgs:
            return _copy_msgs(messages), fail_info
        kr = _env_int("GAMA_OVERFLOW_KEEP_RECENT", keep_recent, lo=0, hi=64)
        if hard_chars is None:
            hc = _env_int("GAMA_OVERFLOW_HARD_CHARS", 2000, lo=64, hi=1000000)
        else:
            try:
                hc = max(64, int(hard_chars))
            except Exception:
                hc = _env_int("GAMA_OVERFLOW_HARD_CHARS", 2000, lo=64, hi=1000000)
        budget = _budget_chars(model=model)
        base_cap = min(int(budget), int(before)) if before > 0 else int(budget)

        new = None
        used_lv = lv
        for _lvl in range(lv, 4):
            if _lvl == 1:
                target = max(64, int(base_cap * 0.5))
                cand_msgs = _copy_msgs(messages)
                try:
                    from gama_agent.context import compact_messages as _cm
                    cand, _n = _cm(cand_msgs, max_chars=target, keep_recent=kr)
                    cand = _copy_msgs(cand)
                    if _total(cand) < before:
                        cand_msgs = cand
                except Exception:
                    pass
                if _total(cand_msgs) >= before:
                    try:
                        from gama_core.text.condenser import condense as _condense
                        cand, _ci = _condense(cand_msgs, strategy="observation_masking",
                                              max_chars=target, keep_recent=kr)
                        cand = _copy_msgs(cand)
                        if _total(cand) < before:
                            cand_msgs = cand
                    except Exception:
                        pass
            elif _lvl == 2:
                target = max(64, int(base_cap * 0.25))
                kr2 = min(kr, 2) if kr else 2
                cand_msgs = _copy_msgs(orig_msgs)
                try:
                    from gama_agent.context import compact_messages as _cm
                    cand, _n = _cm(cand_msgs, max_chars=target, keep_recent=kr2)
                    cand = _copy_msgs(cand)
                    if _total(cand) < before:
                        cand_msgs = cand
                except Exception:
                    pass
                if _total(cand_msgs) >= before:
                    try:
                        from gama_agent.context import compact as _compact
                        cand, _st = _compact(cand_msgs, max_chars=target, keep_recent=kr2, protect_tools=0)
                        cand = _copy_msgs(cand)
                        if _total(cand) < before:
                            cand_msgs = cand
                    except Exception:
                        pass
                if _total(cand_msgs) >= before:
                    try:
                        from gama_core.text.condenser import condense as _condense
                        cand, _ci = _condense(cand_msgs, strategy="recent_n",
                                              max_chars=target, keep_recent=kr2)
                        cand = _copy_msgs(cand)
                        if _total(cand) < before:
                            cand_msgs = cand
                    except Exception:
                        pass
                if _total(cand_msgs) >= before:
                    try:
                        from gama_core.text.condenser import condense as _condense
                        cand, _ci = _condense(cand_msgs, strategy="observation_masking",
                                              max_chars=target, keep_recent=kr2)
                        cand = _copy_msgs(cand)
                        if _total(cand) < before:
                            cand_msgs = cand
                    except Exception:
                        pass
            else:
                cand_msgs = _level3_hard(orig_msgs, hc, kr)
            if _total(cand_msgs) < before:
                new = cand_msgs
                used_lv = _lvl
                break
        if new is None:
            new = _copy_msgs(messages)

        after = _total(new)
        if after < before:
            return new, {"changed": True, "level": used_lv,
                         "chars_before": before, "chars_after": after}
        return _copy_msgs(messages), fail_info
    except Exception:
        return _copy_msgs(messages), fail_info
