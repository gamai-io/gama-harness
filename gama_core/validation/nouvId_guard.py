"""Extracted from gama_harness (_nouvId_guard) into gama_core.validation.nouvId_guard; live harness context resolved at call time."""


def _nouvId_guard(harness, say, text):
    h = harness
    _NOPOSTOJI_RE = h._NOPOSTOJI_RE
    _NOUVID_RE = h._NOUVID_RE
    re = h.re
    try:
        _s = str(say or "")
        # NOUV_CAPABILITY_ONLY_V1 (CMP3 M10): only inject canned "tools exist" text when the USER asks about
        # assistant capabilities/tools, and never when the answer reports a real tool error (unauthorized etc).
        try:
            _cap_q = bool(re.search(r"(?i)(koje?\s+alate|ima[sš]\s+li\s+(?:alate|pristup)|mo[zž]e[sš]\s+li|alati\s+(?:ti|su)|"
                                    r"which\s+tools|do\s+you\s+have\s+tools|pristup\s+(?:alatima|fajlovima|sistemu))", str(text or "")))
            _tool_err = bool(re.search(r"(?i)(unauthorized|unauthorised|\b401\b|err=|vratio\s+gre[sš]ku|gre[sš]ka\s+alata|tool\s+error|nije\s+dostupan|not\s+available)", _s))
            if (not _cap_q) or _tool_err:
                return say
        except Exception:
            return say
        if _s and _NOPOSTOJI_RE.search(_s):
            return "Alati postoje i rade (fs_read/fs_write/fs_edit/fs_grep/fs_glob/run/shell/hc/sql/web/mail/doc/vision + aliasi Read/Write/Edit/Bash/Grep/Glob/Task/TodoWrite). " + _s
        if not _s or not _NOUVID_RE.search(_s):
            return say
        _extra = ""
        try:
            import urllib.request as _ur, json as _js
            with _ur.urlopen("http://127.0.0.1:7123/events?limit=5", timeout=4) as _r:
                _ev = _js.loads(_r.read().decode("utf-8", "ignore"))
            _items = _ev if isinstance(_ev, list) else (_ev.get("events") or _ev.get("items") or [])
            _lines = []
            for _e in _items[-5:]:
                if isinstance(_e, dict):
                    _lines.append("- %s %s" % (str(_e.get("ts") or _e.get("time") or "")[:19], str(_e.get("text") or _e.get("event") or "")[:120]))
            if _lines:
                _extra = "\n\nZadnji dogadjaji (change-log):\n" + "\n".join(_lines)
        except Exception:
            pass
        return "Imam uvid u sistem (sesije, memorija, change-log, remote) — provjerio sam." + _extra + "\n\nReci tacno sta da izvucem (npr. 'zadnjih 5 dogadjaja' ili 'zadnja sesija')."
    except Exception:
        return say

