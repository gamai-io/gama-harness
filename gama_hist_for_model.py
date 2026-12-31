"""Extracted from gama_harness (gama_hist_for_model); live harness context resolved at call time."""


def hist_for_model(harness, sid, keep=None, max_chars=4000):
    """CTX_HIST_V1: summary (if any) + last `keep` + HARD DATA.

    Before, the chat-only branch did `deque[-20:]`, so the SUMMARY (first element of the deque)
    always fell out when the session had >20 messages -> the model lost the entire earlier context.
    """
    h = harness
    _ctx_stat = h._ctx_stat
    _hard_facts = h._hard_facts
    _hist_dedupe = h._hist_dedupe
    _sess_deque = h._sess_deque
    log = h.log
    os = h.os
    if keep is None:
        try:
            keep = int(os.environ.get("GAMA_HIST_KEEP_MODEL", os.environ.get("GAMA_HIST_KEEP_AGENT", "80")) or 80)
        except Exception:
            keep = 80
    try:
        _d = list(_sess_deque(sid))
    except Exception:
        _d = []
    _out = []
    _has_sum = False
    if (_d and isinstance(_d[0], dict) and _d[0].get("role") == "system"
            and str(_d[0].get("content") or "").startswith("SAZETAK")):
        _out.append({"role": "system", "content": str(_d[0].get("content") or "")[:9000]})
        _d = _d[1:]
        _has_sum = True
    try:
        _budget = int(os.environ.get("GAMA_HIST_CHARS", "36000"))
    except Exception:
        _budget = 60000
    _used = 0
    _picked = []
    for _m in reversed(_hist_dedupe(_d[-max(1, int(keep)):])):
        if not (isinstance(_m, dict) and _m.get("role") in ("user", "assistant") and _m.get("content")):
            continue
        _c = str(_m["content"])[:int(max_chars)]
        if _picked and (_used + len(_c)) > _budget:   # HIST_CHAR_BUDGET_V1
            break
        _picked.append({"role": _m["role"], "content": _c})
        _used += len(_c)
    _out.extend(reversed(_picked))
    _hf = _hard_facts(sid)
    if _hf:
        _out.insert(1 if _has_sum else 0,
                    {"role": "system", "content": "TVRDI PODACI (deterministicki; ne mijenjaj):\n" + _hf})
    try:
        log("CTX_HIST_V1 sid=%s msgs=%d summary=%d hard=%d" % (
            str(sid or "")[:30], len(_out), 1 if _has_sum else 0, 1 if _hf else 0))
    except Exception:
        pass
    try:
        _ctx_stat(sid, list(_sess_deque(sid)), _out, "chat")
    except Exception:
        pass
    return _out


