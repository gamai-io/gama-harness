"""Extracted from gama_harness (_repo_locate) into gama_core.tools.repo_locate; live harness context resolved at call time."""


def _repo_locate(harness, text, proj):
    """REPO_LOCATE_V1 (2026-12-02): M2+M3 localization (offline, no LLM).

    Measured (32 SWE-Lite tasks, pristine tree): hit@1 50 %, hit@3 62 %, hit@5 72 %,
    hit@10 87 %; 34 ms/task with cache (without cache ~400 ms). The old heuristic had 9 % hit@1.
    """
    h = harness
    _issue_localize = h._issue_localize
    os = h.os
    try:
        if not proj or not os.path.isdir(proj):
            return ""
        try:
            from locate_api import locate, format_block
        except Exception:
            return _issue_localize(text, proj)
        _r = locate(proj, str(text or ""))
        _b = format_block(_r, limit=8, max_chars=2200)
        return _b or ""
    except Exception:
        try:
            return _issue_localize(text, proj)
        except Exception:
            return ""

