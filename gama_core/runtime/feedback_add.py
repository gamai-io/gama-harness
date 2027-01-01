"""Extracted from gama_harness (_feedback_add) into gama_core.runtime.feedback_add; live harness context resolved at call time."""


def _feedback_add(harness, payload):
    """POST /feedback: upisi jedan signal (max 5000 linija, trim najstarije)."""
    h = harness
    FEEDBACK_PATH = h.FEEDBACK_PATH
    _FEEDBACK_KINDS = h._FEEDBACK_KINDS
    _FEEDBACK_LOCK = h._FEEDBACK_LOCK
    _FEEDBACK_MAX = h._FEEDBACK_MAX
    json = h.json
    os = h.os
    time = h.time
    p = payload if isinstance(payload, dict) else {}
    kind = str(p.get("kind") or "").strip()
    sid = str(p.get("sid") or "").strip()
    tool = str(p.get("tool") or "").strip()
    if kind not in _FEEDBACK_KINDS:
        return {"ok": False, "err": "kind must be: code_accept|code_reject|edit"}
    if not sid:
        return {"ok": False, "err": "sid is required"}
    rec = {"ts": int(time.time()), "sid": sid[:160], "kind": kind, "tool": tool[:120]}
    if p.get("path"):
        rec["path"] = str(p.get("path"))[:500]
    if p.get("detail") is not None:
        rec["detail"] = str(p.get("detail"))[:2000]
    with _FEEDBACK_LOCK:
        try:
            os.makedirs(os.path.dirname(FEEDBACK_PATH) or ".", exist_ok=True)
            lines = []
            if os.path.exists(FEEDBACK_PATH):
                try:
                    with open(FEEDBACK_PATH, encoding="utf-8", errors="replace") as fh:
                        lines = fh.readlines()
                except OSError:
                    lines = []
            lines = [ln for ln in lines if ln.strip()][-(_FEEDBACK_MAX - 1):]
            lines.append(json.dumps(rec, ensure_ascii=False) + "\n")
            tmp = FEEDBACK_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.writelines(lines)
            os.replace(tmp, FEEDBACK_PATH)
        except OSError as e:
            return {"ok": False, "err": "feedback write: %s" % str(e)[:160]}
    return {"ok": True, "kind": kind, "tool": tool, "count": len(lines)}

