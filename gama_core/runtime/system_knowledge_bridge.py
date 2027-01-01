"""Extracted from gama_harness (gama_system_knowledge_bridge); live harness context resolved at call time."""


def system_knowledge_bridge(harness):
    """OPENCODE_BRAIN_BRIDGE_V1: same system sources that opencode sees (AGENTS.md + system map).

    Caches 300s, filters secrets, cap per file. Goal: harness knows the fleet, tools, rules and maps,
    without the user having to force it to read files.
    """
    h = harness
    WORKDIR = h.WORKDIR
    _SYS_KNOW_CACHE = h._SYS_KNOW_CACHE
    _external_profile = h._external_profile
    _re = h._re
    os = h.os
    time = h.time
    if _external_profile():
        return ""
    now = time.time()
    try:
        if _SYS_KNOW_CACHE.get("txt") and (now - float(_SYS_KNOW_CACHE.get("at") or 0) < 300):
            return _SYS_KNOW_CACHE["txt"]
    except Exception:
        pass
    paths = [
        ("workspace/config/AGENTS.md", 9000),
        ("workspace/C:/Users/User/Documents/Default Project/AGENTS.md", 7000),
        ("workspace/shared/GAMA_SYSTEM_MAP.md", 12000),
        ("workspace/AGENTS.md", 7000),
    ]
    try:
        paths = [(os.path.join(WORKDIR, fp) if not os.path.isabs(fp) and not os.path.isfile(fp) else fp, cap)
                 for fp, cap in paths]
    except Exception:
        pass
    out = []
    seen = set()
    for fp, cap in paths:
        try:
            if not os.path.isfile(fp):
                continue
            key = os.path.realpath(fp)
            if key in seen:
                continue
            seen.add(key)
            raw = open(fp, encoding="utf-8", errors="replace").read()
            lines = []
            for ln in raw.splitlines():
                if _re.search(r"(?i)(api[_-]?key|secret|password|passwd|bearer\s+[a-z0-9]|sk-[a-z0-9]{12,}|token\s*[:=])", ln):
                    continue
                lines.append(ln)
            txt = "\n".join(lines).strip()
            if not txt:
                continue
            if len(txt) > cap:
                txt = txt[:cap] + "\n...[trimmed]"
            out.append("### " + os.path.basename(fp) + "\n" + txt)
        except Exception:
            continue
    res = ""
    if out:
        res = ("\n\nSISTEMSKO ZNANJE (isti izvori kao opencode: pravila, remote, alati, mape; "
               "koristi ovo za pitanja o sistemu i procedurama):\n" + "\n\n".join(out))
    try:
        _SYS_KNOW_CACHE["at"] = now
        _SYS_KNOW_CACHE["txt"] = res
    except Exception:
        pass
    return res


