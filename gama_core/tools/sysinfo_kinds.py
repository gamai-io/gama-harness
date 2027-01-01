"""Extracted from gama_harness (_sysinfo_kinds) into gama_core.tools.sysinfo_kinds; live harness context resolved at call time."""


def _sysinfo_kinds(harness, text):
    h = harness
    _SYSINFO_CPU_RE = h._SYSINFO_CPU_RE
    _SYSINFO_DISK_RE = h._SYSINFO_DISK_RE
    _SYSINFO_RAM_RE = h._SYSINFO_RAM_RE
    _SYSINFO_UPTIME_RE = h._SYSINFO_UPTIME_RE
    _folda = h._folda
    try:
        t = _folda(str(text or "").lower())
    except Exception:
        t = str(text or "").lower()
    kinds = []
    if _SYSINFO_DISK_RE.search(t):
        kinds.append("disk")
    if _SYSINFO_RAM_RE.search(t):
        kinds.append("ram")
    if _SYSINFO_CPU_RE.search(t):
        kinds.append("cpu")
    if _SYSINFO_UPTIME_RE.search(t):
        kinds.append("uptime")
    return kinds

