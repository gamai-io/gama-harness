"""Extracted from gama_harness (_hybrid_fallback) into gama_core.llm.hybrid_fallback; live harness context resolved at call time."""


def _hybrid_fallback(harness, text, sid, why="", read_only=False, out=None):
    """HYBRID_V1: if our loop gets stuck -> try the opencode server (as the main agent).
    read_only=True when the task has already touched mutating tools (mail/offer/send) -> DO NOT re-execute.
    ESCALATE_CAP_V1: cap per request; local test proof skips delegation."""
    h = harness
    _ESC_SPENT = h._ESC_SPENT
    _esc_begin = h._esc_begin
    _esc_finish = h._esc_finish
    _esc_req_id = h._esc_req_id
    _oc_ask = h._oc_ask
    _toolset_current = h._toolset_current
    log = h.log
    os = h.os
    try:
        if _toolset_current():
            log("TOOLSET_V1: hybrid/delegacija preskocena (allowlist aktivan)")
            return None
    except Exception:
        pass
    try:
        _allowed, _reason = _esc_begin(out or {}, text)
        if not _allowed:
            log("ESCALATE_CAP_V1 hybrid skip=%s" % _reason)
            return None
    except Exception:
        _allowed = True
    try:
        _prompt = ("ANALIZIRAJ I PREDLOZI (NE izvrsavaj, NE salji, NE mijenjaj nista; akcija je vec pokusana): " + text) if read_only else text
        # NO_EXTERNAL_AGENT_V1: no opencode delegation
        log("NO_EXTERNAL_AGENT_V1: hybrid/delegacija onemogucena (korisnik)")
        return None
        _oc = _oc_ask(_prompt, sid, timeout=int(os.environ.get("GAMA_OC_TIMEOUT", "90")))
        if _oc and _oc.get("say"):
            _oc["hybrid"] = "opencode (%s)" % why
            try:
                _esc_finish(_oc, _ESC_SPENT.get(_esc_req_id()))
            except Exception:
                pass
            return _oc
    except Exception:
        pass
    return None

