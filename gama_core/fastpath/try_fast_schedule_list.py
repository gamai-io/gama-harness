"""Extracted from gama_harness (gama_try_fast_schedule_list); live harness context resolved at call time."""


def try_fast_schedule_list(harness, text):
    """SCHEDULE_LIST_FP_V1: 'lista zakazanih poslova' -> nas schedule list (NIKAD systemd timeri)."""
    h = harness
    _folda = h._folda
    _nt3_schedule = h._nt3_schedule
    _re = h._re
    # SCHEDULE_FP_DIRECT_V1: grounded (nas scheduler), ne zavisi od agent_first
    t = _folda(str(text or "").lower())
    if not _re.search(r"\b(zakaz\w*|schedule|poslov\w*|poslova)\b", t):
        return None
    _list_word = bool(_re.search(r"\b(lista|listu|prikaz\w*|pokaz\w*|pregled\w*)\b", t))
    _asked = bool(_re.search(r"\b(zakazan\w*|zakazani|zakazano|schedule)\b", t)) and \
        bool(_re.search(r"\b(koji|koje|ima\s+li|sta\s+je|šta\s+je)\b", t))
    if not (_list_word or _asked):
        return None
    try:
        r = _nt3_schedule({"action": "list"})
    except Exception as _e:
        return {"ok": False, "say": "Cannot read scheduled jobs: %s" % str(_e)[:160],
                "err": str(_e)[:160], "steps": 0, "fastpath": "schedule_list"}
    jobs = (r or {}).get("jobs") or []
    if not jobs:
        say = "Nema zakazanih **harness** poslova (0). (Systemd timeri se ne računaju — to je OS, ne naš scheduler.)"
    else:
        lines = []
        for j in jobs[:10]:
            try:
                _in = int(j.get("in_s") or 0)
            except Exception:
                _in = 0
            _st = str(j.get("status") or "active").lower()
            if _st == "done":
                _when = "izvršeno"
            elif _st == "cancelled":
                _when = "otkazano"
            elif _st == "running":
                _when = "izvršava se sada"
            else:
                _when = "za %ss" % max(0, _in)
            _kind = "jednokratno" if j.get("once") else ("svakih %ss" % j.get("every_s"))
            _flag = "" if j.get("enabled", True) else " [neaktivno]"
            _task = str(j.get("text") or "").replace("\n", " ")[:90]
            lines.append("- **%s** — %s (%s) — \"%s\"%s" % (
                j.get("name"), _when, _kind, _task, _flag))
        say = "Zakazani harness poslovi (%d):\n%s" % (len(jobs), "\n".join(lines))
    return {"ok": True, "say": say, "steps": 1, "fastpath": "schedule_list",
            "trajectory": [{"tool": "schedule", "args": {"action": "list"}, "ok": True}]}


