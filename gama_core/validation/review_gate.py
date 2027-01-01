"""Extracted from gama_harness (_review_gate) into gama_core.validation.review_gate; live harness context resolved at call time."""


def _review_gate(harness, text, out):
    """REVIEW_GATE_V1: code task + git diff -> ONE review via sister; P0/P1 blocks only in enforce."""
    h = harness
    _GATE_CODE_RE = h._GATE_CODE_RE
    _GATE_SKIP_RE = h._GATE_SKIP_RE
    _gate_fail = h._gate_fail
    _gate_git_diff = h._gate_git_diff
    _gate_mode = h._gate_mode
    _gate_review_call = h._gate_review_call
    _gate_touched_paths = h._gate_touched_paths
    _review_blocked = h._review_blocked
    log = h.log
    os = h.os
    try:
        mode = _gate_mode("GAMA_REVIEW_GATE")
        if mode == "off" or not isinstance(out, dict) or not out.get("ok"):
            return
        t = str(text or "")
        if not _GATE_CODE_RE.search(t):
            return
        if _GATE_SKIP_RE.search(t):
            out["review_gate"] = "skipped"
            out["review_note"] = "non-code intent (sql/hc/doc/media/chat)"
            return
        paths = _gate_touched_paths(out)
        if not paths:
            out["review_gate"] = "skipped"
            out["review_note"] = "nema diranih izvrsnih fajlova"
            return
        diff = _gate_git_diff(paths)
        if not diff.strip():
            out["review_gate"] = "skipped"
            out["review_note"] = "nema git diff-a"
            return
        prompt = ("Ti si strogi code reviewer. Analiziraj SAMO ovaj git diff i vrati kratku listu nalaza. "
                  "Ako nema ozbiljnih problema, odgovori tacno: PASS\n\nDIFF:\n" + diff)
        finding = _gate_review_call(prompt, timeout=int(os.environ.get("GAMA_REVIEW_TIMEOUT", "60") or 60))
        if not finding.strip():
            out["review_gate"] = "unavailable"
            log("REVIEW_GATE_V1 unavailable (reviewer prazan/pao), ne blokira", "warn")
            return
        if _review_blocked(finding):
            out["review_gate"] = "block"
            out["review_findings"] = finding[:1200]
            log("REVIEW_GATE_V1 block: %s" % " ".join(finding.split())[:200], "warn")
            if mode == "enforce":
                out["ok"] = False
                out["say"] = (str(out.get("say") or "") + "\n\n\u26a0\ufe0f Review gate (P0/P1): " + " ".join(finding.split())[:500]).strip()
                _gate_fail(out, "review_block")
        else:
            out["review_gate"] = "pass"
    except Exception as _e:
        log("REVIEW_GATE_V1 skip: %s" % str(_e)[:160], "warn")

