"""Extracted from gama_harness (_session_context_guard) into gama_core.sessions.session_context_guard; live harness context resolved at call time."""


def _session_context_guard(harness, say, text, sid):
    """SESSION_CONTEXT_GUARD_V1: if the session has messages, never deny context — show the last 6."""
    h = harness
    _SESS_DENY_RE = h._SESS_DENY_RE
    _re = h._re
    _sess_msgs = h._sess_msgs
    s = str(say or "")
    if not s or not _SESS_DENY_RE.search(s):
        return s, False
    msgs = _sess_msgs(sid)
    try:
        msgs = [m for m in msgs
                if str(m.get("content") or "").strip() != str(text or "").strip()
                and not _SESS_DENY_RE.search(str(m.get("content") or ""))]
    except Exception:
        pass
    if not msgs:
        _nl = ["Ova sesija je nova — nemam prethodnih poruka." if _SESS_DENY_RE.search(_l) else _l
               for _l in s.split("\n")]
        return "\n".join(_nl), True
    rec = []
    for m in msgs[-6:]:
        role = "ti" if m.get("role") == "user" else "ja"
        content = _re.sub(r"\s+", " ", str(m.get("content") or "")).strip()[:300]
        if content:
            rec.append("- %s: %s" % (role, content))
    block = ("Kontekst ove sesije (zadnjih %d poruka):\n%s" % (len(rec), "\n".join(rec))) if rec else "Ova sesija je nova — nemam prethodnih poruka."
    out_lines = []
    hit = False
    for line in s.split("\n"):
        if _SESS_DENY_RE.search(line):
            # (do not leave "I can't know —" fragments).
            hit = True
            out_lines.append(block)
        else:
            out_lines.append(line)
    if hit:
        out_lines = [l for l in out_lines
                     if not _re.search(r"(po[sš]alji|reci|napi[sš]i|ka[zž]i|ako mi ka[zž]e[sš]).{0,60}(dogovor|dogovoreno)", l, _re.I)]
    return "\n".join(out_lines), hit

