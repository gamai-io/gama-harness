"""Extracted from gama_harness (_verify_branch) into gama_core.agent.verify_branch; live harness context resolved at call time."""


def _verify_branch(harness, node, cmd, res, pre=None):
    """Verification per branch: GUI action -> read windows, confirm new window or alias."""
    h = harness
    APP_ALIASES = h.APP_ALIASES
    GUI_VERBS = h.GUI_VERBS
    _folda = h._folda
    _node_titles = h._node_titles
    time = h.time
    if not isinstance(res, dict) or not res.get("ok"):
        return res
    c = (cmd or "").strip().lower()
    if not any(c.startswith(v) for v in GUI_VERBS):
        return res
    _oo = res.get("out") if isinstance(res.get("out"), dict) else res
    if isinstance(_oo, dict) and _oo.get("opened"):
        _r = dict(res); _r["verify_windows"] = []; _r["verified"] = True
        return _r
    token = ""
    parts = c.split(" ", 1)
    if len(parts) == 2 and parts[1].strip():
        token = parts[1].strip().split()[0]
    aliases = APP_ALIASES.get(token, [token]) if token else []
    titles, verified = [], False
    for attempts in range(2):  # GUI_VERIFY_2X_V1: 2 attempts (was 3)
        titles = _node_titles(node)
        low = [_folda(t.lower()) for t in titles]
        if token:
            verified = any(any(a and _folda(a) in t for a in aliases) for t in low)
        elif titles:
            verified = True
        if not verified and pre is not None:
            verified = any(t for t in titles if t not in pre)
        if verified:
            break
        time.sleep(0.3)  # poll 0.3 (was 1.5) - less lag
    res = dict(res)
    res["verify_windows"] = titles[:8]
    res["verified"] = bool(verified)
    return res

