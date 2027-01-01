"""Extracted from gama_harness (gama_try_fast_file_delete); live harness context resolved at call time."""


def try_fast_file_delete(harness, text):
    """FILE_DELETE_FAST_V1 (2026-11-27): "delete file /tmp/x.txt" -> unlink + verification.

    Before: agent loop 33 s and 10 steps (checked 5 times). This way: ~0.05 s, equally proven.
    Safety: only ONE file (not a folder), no -rf/wildcard, only in /tmp or the working folder
    (or anywhere for the owner) — otherwise returns None and goes through the normal (blocking) path.
    """
    h = harness
    WORKDIR = h.WORKDIR
    _fs_ok = h._fs_ok
    _owner_active = h._owner_active
    _re = h._re
    exec_tool = h.exec_tool
    log = h.log
    os = h.os
    try:
        t = str(text or "").strip()
        if not (8 <= len(t) <= 160):
            return None
        if _re.search(r"(?i)(-r[f]?\b|\*|--no-preserve-root|rmdir|mkfs|dd\s+if=|/\s*$)", t):
            return None
        m = _re.match(r"(?i)^\s*(?:obrisi|obri\u0161i|ukloni|izbrisi|rm)\s+(?:mi\s+)?"
                      r"(?:fajl|file|datoteku)?\s*(/[^\s\"'`]+)\s*(?:[.!]|$|\s+(?:jer|zato|posto|po\u0161to|"
                      r"ne treba|nepotreban|nepotrebno|vise|vi\u0161e).*)$", t)
        if not m:
            return None
        _p = m.group(1)
        if len(_p.strip("/").split("/")) < 2:
            return None
        _safe = _p.startswith("/tmp/") or _p.startswith(WORKDIR.rstrip("/") + "/")
        if not (_safe or _owner_active()):
            return None
        if not os.path.isfile(_p):
            return {"ok": True, "engine": "file_io", "fastpath": "file_delete", "steps": 1,
                    "say": "File `%s` does not exist (checked on disk) — nothing to delete." % _p,
                    "trajectory": [{"tool": "fs_delete", "args": {"path": _p}, "ok": True}]}
        _sz = os.path.getsize(_p)
        if not _fs_ok(_p, create=False):
            return None
        try:
            _dr = exec_tool("fs_delete", {"path": _p})
        except Exception as _de:
            _dr = {"ok": False, "err": str(_de)[:160]}
        if not isinstance(_dr, dict) or not _dr.get("ok"):
            return {"ok": False, "engine": "file_io", "fastpath": "file_delete", "steps": 1,
                    "say": "Brisanje je odbijeno: %s" % str((_dr or {}).get("err") or _dr)[:300],
                    "trajectory": [{"tool": "fs_delete", "args": {"path": _p}, "ok": False}]}
        _gone = not os.path.exists(_p)
        log("FILE_DELETE_FAST_V1 %s (%d B) gone=%s" % (_p, _sz, _gone))
        return {"ok": bool(_gone), "engine": "file_io", "fastpath": "file_delete", "steps": 1,
                "verified": bool(_gone),
                "say": ("Fajl obrisan i provjereno da ga nema.\n\n- **Putanja:** `%s`\n- **Bilo:** %d B\n"
                        "- **Provjera:** `os.path.exists` → %s" % (_p, _sz, "False" if _gone else "True")),
                "trajectory": [{"tool": "fs_delete", "args": {"path": _p}, "ok": bool(_gone)}]}
    except Exception as _fdel:
        log("FILE_DELETE_FAST_V1 greska: %s" % str(_fdel)[:120])
    return None


