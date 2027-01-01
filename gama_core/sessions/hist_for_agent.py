"""Extracted from gama_harness (gama_hist_for_agent); live harness context resolved at call time."""


def hist_for_agent(harness, sid, keep=None, log_it=True):
    """CTX_AGENT_CAP_V1: agent branch sends a summary + the last `keep` (not the whole deque).

    Previously it sent `list(hist)` (up to HIST_MAX=200); a long task (77 steps) was consuming
    context unnecessarily, and compaction only reduced at 60 messages.
    """
    h = harness
    _ctx_stat = h._ctx_stat
    _hist_dedupe = h._hist_dedupe
    _hist_sig = h._hist_sig
    _sess_deque = h._sess_deque
    log = h.log
    os = h.os
    try:
        _k = int(keep if keep is not None else os.environ.get("GAMA_HIST_KEEP_AGENT", "24"))
    except Exception:
        _k = 40
    try:
        _d = list(_sess_deque(sid))
    except Exception:
        _d = []
    _out = []
    if (_d and isinstance(_d[0], dict) and _d[0].get("role") == "system"
            and str(_d[0].get("content") or "").startswith("SAZETAK")):
        _out.append(dict(_d[0]))
        _d = _d[1:]
    _seq = [m for m in _hist_dedupe(_d[-max(1, _k):])
            if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content")]
    try:
        _last_pair = {}
        for _i, _m in enumerate(_seq):
            if _m.get("role") == "user":
                _sig = _hist_sig(_m.get("content"))
                _asig = ""
                if _i + 1 < len(_seq) and _seq[_i + 1].get("role") == "assistant":
                    _asig = _hist_sig(_seq[_i + 1].get("content"))
                if _sig:
                    _last_pair[_sig] = (_i, _asig)
        _drop = set()
        for _i, _m in enumerate(_seq):
            if _m.get("role") == "user":
                _sig = _hist_sig(_m.get("content"))
                if _sig and _sig in _last_pair:
                    _li, _lasig = _last_pair[_sig]
                    _asig = _hist_sig(_seq[_i + 1].get("content")) if (_i + 1 < len(_seq) and _seq[_i + 1].get("role") == "assistant") else ""
                    if _li != _i and _asig and _asig == _lasig:
                        _drop.add(_i)
                        if _i + 1 < len(_seq) and _seq[_i + 1].get("role") == "assistant":
                            _drop.add(_i + 1)
        _seq = [_m for _i, _m in enumerate(_seq) if _i not in _drop]
    except Exception:
        pass
    for _m in _seq:
        _out.append({"role": _m["role"], "content": str(_m["content"])[:4000]})
    if log_it:
        try:
            log("CTX_AGENT_CAP_V1 sid=%s hist=%d->%d" % (str(sid or "")[:30], len(_d), len(_out)))
        except Exception:
            pass
    try:
        _ctx_stat(sid, list(_sess_deque(sid)), _out, "agent")
    except Exception:
        pass
    return _out


