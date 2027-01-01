"""Extracted from gama_harness (remember_scoped) into gama_core.memory.remember_scoped; live harness context resolved at call time."""


def remember_scoped(harness, text, kind="fact", topic=None, sid=None, source="harness"):
    """SID-scoped write: sid -> per-session file (private); no sid -> global brain+log."""
    h = harness
    SESS_DIR = h.SESS_DIR
    _safe_sid = h._safe_sid
    _x5_on = h._x5_on
    exec_tool = h.exec_tool
    os = h.os
    time = h.time
    t = str(text or "").strip()
    if not t:
        return {"ok": False, "err": "empty"}
    if sid and _x5_on():
        try:
            os.makedirs(SESS_DIR, exist_ok=True)
            fp = os.path.join(SESS_DIR, _safe_sid(sid) + ".md")
            line = "- [%s] [%s] [sid:%s]: %s" % (time.strftime("%Y-%m-%d"), source, sid, t.replace("\n", " "))
            with open(fp, "a", encoding="utf-8") as f:
                f.write(line + "\n")
            return {"ok": True, "scope": "sid:%s" % sid, "file": fp}
        except Exception as e:
            return {"ok": False, "err": "%s: %s" % (type(e).__name__, e)}
    try:
        return exec_tool("memory_write", {"topic": str(topic or t[:40]).strip() or "zapis", "fact": t, "kind": kind})
    except Exception as e:
        return {"ok": False, "err": str(e)}

