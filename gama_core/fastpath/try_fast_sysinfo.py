"""Extracted from gama_harness (gama_try_fast_sysinfo); live harness context resolved at call time."""


def try_fast_sysinfo(harness, text):
    """SYSINFO_FASTPATH_V1: local disk/ram/cpu/uptime <200ms, real numbers, no network/LLM."""
    h = harness
    _fmt_uptime = h._fmt_uptime
    _sysinfo_kinds = h._sysinfo_kinds
    _sysinfo_query = h._sysinfo_query
    os = h.os
    shutil = h.shutil
    time = h.time
    if not _sysinfo_query(text):
        return None
    _t0 = time.time()
    kinds = _sysinfo_kinds(text)
    lines, ev = [], []
    try:
        if "disk" in kinds:
            du = shutil.disk_usage("/")
            used_pct = 100.0 * du.used / max(1, du.total)
            lines.append("Disk (/): %.1f GB ukupno, %.1f GB slobodno, %.1f%% zauzeto"
                         % (du.total / 1024.0 ** 3, du.free / 1024.0 ** 3, used_pct))
            ev.append({"type": "sysinfo", "metric": "disk", "total_gb": round(du.total / 1024.0 ** 3, 1),
                       "free_gb": round(du.free / 1024.0 ** 3, 1), "used_pct": round(used_pct, 1)})
        if "ram" in kinds:
            mem = {}
            try:
                with open("/proc/meminfo", encoding="utf-8") as _mf:
                    for _ln in _mf:
                        if ":" in _ln:
                            _k, _v = _ln.split(":", 1)
                            mem[_k.strip()] = int((_v.strip().split() or ["0"])[0]) * 1024
            except Exception:
                mem = {}
            if mem.get("MemTotal"):
                _tot = mem.get("MemTotal") or 0
                _av = mem.get("MemAvailable") or mem.get("MemFree") or 0
                _used = max(0, _tot - _av)
                _pct = 100.0 * _used / max(1, _tot)
                lines.append("RAM: %.1f GB ukupno, %.1f GB slobodno, %.1f%% zauzeto"
                             % (_tot / 1024.0 ** 3, _av / 1024.0 ** 3, _pct))
                ev.append({"type": "sysinfo", "metric": "ram", "total_gb": round(_tot / 1024.0 ** 3, 1),
                           "free_gb": round(_av / 1024.0 ** 3, 1), "used_pct": round(_pct, 1)})
            else:
                try:
                    import psutil as _psu
                    _vm = _psu.virtual_memory()
                    lines.append("RAM: %.1f GB ukupno, %.1f GB slobodno, %.1f%% zauzeto"
                                 % (_vm.total / 1024.0 ** 3, _vm.available / 1024.0 ** 3, _vm.percent))
                    ev.append({"type": "sysinfo", "metric": "ram", "used_pct": float(_vm.percent)})
                except Exception:
                    lines.append("RAM: nije dostupno (/proc/meminfo i psutil nisu dostupni)")
        if "cpu" in kinds:
            _ncpu = os.cpu_count() or 1
            try:
                _la = os.getloadavg()
            except Exception:
                _la = (0.0, 0.0, 0.0)
            _pct = 100.0 * (_la[0] / max(1, _ncpu))
            lines.append("CPU: %d jezgri, load %.2f %.2f %.2f (%.0f%% po jezgru)"
                         % (_ncpu, _la[0], _la[1], _la[2], _pct))
            ev.append({"type": "sysinfo", "metric": "cpu", "cpus": _ncpu,
                       "load": [round(float(x), 2) for x in _la], "pct": round(_pct, 1)})
        if "uptime" in kinds:
            _up = 0.0
            try:
                with open("/proc/uptime", encoding="utf-8") as _uf:
                    _up = float((_uf.read().split() or ["0"])[0])
            except Exception:
                pass
            lines.append("Uptime: %s" % _fmt_uptime(_up))
            ev.append({"type": "sysinfo", "metric": "uptime", "seconds": int(_up)})
    except Exception as _e:
        return {"ok": False, "say": "Sysinfo error: %s" % str(_e)[:160],
                "engine": "sysinfo", "fastpath": "sysinfo", "steps": 0}
    if not lines:
        return None
    _ms = int((time.time() - _t0) * 1000)
    return {"ok": True, "say": "\n".join(lines), "engine": "sysinfo", "fastpath": "sysinfo",
            "steps": 0, "ms": _ms, "verified": True, "evidence_sources": ev,
            "trajectory": [{"tool": "sysinfo", "args": {"metrics": kinds}, "ok": True}]}


