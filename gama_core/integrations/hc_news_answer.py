"""Extracted from gama_harness (_hc_news_answer) into gama_core.integrations.hc_news_answer; live harness context resolved at call time."""


def _hc_news_answer(harness):
    """Hc status from REAL files/caps (grounded, no LLM)."""
    h = harness
    _re = h._re
    os = h.os
    socket = h.socket
    time = h.time
    try:
        import glob as _gl
        _now = time.time()
        _files = []
        for _pat in ("workspace/gama_hc_daemon.py*", "workspace/gama_hc_core.py*", "workspace/gama_fleet_most.py*"):
            for _fp3 in _gl.glob(_pat):
                try:
                    _files.append((os.path.getmtime(_fp3), os.path.basename(_fp3), os.path.getsize(_fp3)))
                except Exception:
                    pass
        _files.sort(reverse=True)
        _day = time.strftime("%Y-%m-%d")
        _today = [_f for _f in _files if time.strftime("%Y-%m-%d", time.localtime(_f[0])) == _day]
        _src = ""
        try:
            _src = open("workspace/gama_hc_daemon.py", encoding="utf-8", errors="replace").read()
        except Exception:
            _src = ""
        _caps = set()
        _mm = _re.search(r"_HC_CAPS\s*=\s*\[(.*?)\]", _src, _re.S)
        if _mm:
            _caps = set(_re.findall(r'"([a-z0-9_]+)"', _mm.group(1)))
        _lines = []
        if _today:
            _lines.append("Danas izmijenjeno (mtime):")
            for _m3, _nm3, _sz3 in _today[:6]:
                _lines.append("- %s  %s  %.1f KB" % (time.strftime("%H:%M", time.localtime(_m3)), _nm3, _sz3 / 1024.0))
        else:
            _lines.append("Nema HC fajlova izmijenjenih danas.")
        if _caps:
            _lines.append("")
            _lines.append("HC podrzava %d komandi." % len(_caps))
        return {"ok": True, "fastpath": "hc-news",
                "say": "HC status (stvarni podaci, %s):\n%s" % (socket.gethostname(), "\n".join(_lines))}
    except Exception:
        return None

