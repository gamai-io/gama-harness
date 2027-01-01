"""Extracted from gama_harness (_ms_task_resume_text) into gama_core.memory.ms_task_resume_text; live harness context resolved at call time."""


def _ms_task_resume_text(harness, sid):
    h = harness
    _PUBMEM = h._PUBMEM
    _external_profile = h._external_profile
    os = h.os
    try:
        if _external_profile():
            _st = _PUBMEM.load_task(sid) if _PUBMEM is not None else None
        else:
            import gama_memory_service as _MSt
            _st = _MSt.task_load(sid)
        if not _st:
            return ""
        _goal = str(_st.get("goal") or "").strip()
        if not _goal:
            return ""
        if str(_st.get("status") or "") == "completed":
            return "ZADATAK_JE_ZAVRSEN:" + _goal
        lines = ["NASTAVAK ISTOG ZADATKA: " + _goal, "STANJE DO SADA (task_state):"]
        if _st.get("plan"):
            lines.append("plan: " + "; ".join("%s [%s]" % (x.get("text"), x.get("status"))
                                               for x in _st["plan"][:8]))
        if _st.get("last_tool"):
            lt = _st["last_tool"]
            lines.append("zadnji alat: %s ok=%s %s" % (lt.get("name"), lt.get("ok"),
                                                       str(lt.get("args") or "")[:160]))
        if _st.get("files_touched"):
            lines.append("fajlovi: " + ", ".join(os.path.basename(str(x)) for x in _st["files_touched"][:10]))
        if _st.get("last_test") and _st["last_test"].get("cmd"):
            lt2 = _st["last_test"]
            lines.append("zadnji test: %s rc=%s ok=%s" % (lt2.get("cmd"), lt2.get("rc"), lt2.get("ok")))
        if _st.get("open_items"):
            lines.append("otvoreno: " + "; ".join(str(x) for x in _st["open_items"][:8]))
        lines.append("Nastavi od mjesta gdje je stalo; ne ponavljaj zavrsene izmjene i ne trazi da korisnik ponovo zada zadatak.")
        return "\n".join(lines)
    except Exception:
        return ""

