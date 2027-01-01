"""Extracted from gama_harness (_session_lines) into gama_core.sessions.session_lines; live harness context resolved at call time."""


def _session_lines(harness, sid, n=6):
    h = harness
    SESS_DIR = h.SESS_DIR
    _safe_sid = h._safe_sid
    os = h.os
    if not sid:
        return []
    try:
        fp = os.path.join(SESS_DIR, _safe_sid(sid) + ".md")
        if not os.path.exists(fp):
            return []
        ls = [x.strip() for x in open(fp, encoding="utf-8", errors="replace").read().splitlines() if x.strip()]
        return ls[-max(1, int(n)):]
    except Exception:
        return []

