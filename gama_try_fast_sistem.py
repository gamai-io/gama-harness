"""Extracted from gama_harness (gama_try_fast_sistem); live harness context resolved at call time."""


def try_fast_sistem(harness, text):
    h = harness
    MCP_TOOLS = h.MCP_TOOLS
    PLUGINS = h.PLUGINS
    PLUGIN_TOOLS = h.PLUGIN_TOOLS
    TOOLS = h.TOOLS
    _MCPM = h._MCPM
    _brain_hdr = h._brain_hdr
    _brain_url = h._brain_url
    _fastcheck = h._fastcheck
    _fastpath_off = h._fastpath_off
    _gamacode_web_url = h._gamacode_web_url
    _mcp_is_mgr = h._mcp_is_mgr
    _profile = h._profile
    _re = h._re
    _typo_fix = h._typo_fix
    log = h.log
    os = h.os
    requests = h.requests
    socket = h.socket
    time = h.time
    if _fastpath_off():
        return None
    try:
        t = _fastcheck(_typo_fix(text) or "").lower()
        _lnk = _gamacode_web_url()
        # CHANGELOG_FAST_V1 (20.10.2026): "last N events / change-log" -> directly from :7123 (no LLM)
        if _re.search(r"(change.?log|dogadjaj|doga\u0111aj|istorij izmjena|zadnjih \d+ (?:dogadjaja|doga\u0111aja|stvari))", t):
            try:
                import urllib.request as _u, json as _js
                _m = _re.search(r"(\d+)", t)
                _nn = min(int(_m.group(1)) if _m else 5, 20)
                with _u.urlopen("http://127.0.0.1:7123/events?limit=%d" % _nn, timeout=5) as _r:
                    _ev = _js.loads(_r.read().decode("utf-8", "ignore"))
                _items = _ev.get("events") if isinstance(_ev, dict) else _ev
                _items = _items or []
                _lines = []
                for _e in _items[-_nn:]:
                    if isinstance(_e, dict):
                        _lines.append("- %s [%s] %s" % (str(_e.get("t") or "")[:19], str(_e.get("where") or ""), str(_e.get("what") or "")[:170]))
                if _lines:
                    return {"ok": True, "say": "Zadnjih %d dogadjaja (change-log):\n%s" % (len(_lines), "\n".join(_lines)), "steps": 1, "fastpath": "changelog"}
                return {"ok": True, "say": "Change log is empty (no events).", "steps": 1, "fastpath": "changelog"}
            except Exception as _ce:
                return {"ok": False, "say": "Change-log nedostupan: %s" % str(_ce)[:120], "steps": 0, "fastpath": "changelog"}
        # local_MEM_FASTPATH_V1 (2026-11-15): pitanja o local/EFP pristupu i certu
        # -> deterministic from shared memory (no agent wandering and no fabrication).
        if _re.search(r"\b(local|sshca|efp|cluster)\b", t) and _re.search(r"(cert\w*|pristup|ssh|token|obnov\w*|istek\w*|koliko\w*\s+(je\s+)?ostalo|vazi\w*)", t):
            try:
                import urllib.request as _u2, urllib.parse as _up2, json as _js2
                _qs = _up2.urlencode({"q": "local cert pristup remote1 token obnova", "k": 4})
                with _u2.urlopen(requests.Request(_brain_url() + "/search?" + _qs, headers=_brain_hdr()), timeout=6) as _r2:
                    _b2 = _js2.loads(_r2.read().decode("utf-8", "ignore"))
                _hits2 = _b2.get("hits") or []
            except Exception:
                _hits2 = []
            _l2 = []
            for _h2 in _hits2[:4]:
                _tx2 = str(_h2.get("text") or "").strip().replace("\n", " ")
                if _tx2:
                    _l2.append("- " + _tx2[:300])
            if _l2:
                return {"ok": True,
                        "say": "Iz zajednicke memorije (zapis, ne svjezi podatak):\n" + "\n".join(_l2) +
                               "\n\nUzivo stanje se dobija samo sa remote1a: `gama_run(remote1, 'ssh-keygen -L -f ~/.ssh/id_efp.local.csc.fi-cert.pub')`.",
                        "steps": 1, "fastpath": "local-mem"}
        if _re.search(r"\b(hc|hcd|human.?compute)\b", t) and _re.search(r"(novo|nova|novi|a[z\u017e]urir|update|changelog|istorij|promjen|verzij|danas)", t):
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

                def _caps(_pp):
                    try:
                        _src = open(_pp, encoding="utf-8", errors="replace").read()
                        _mm = _re.search(r"_HC_CAPS\s*=\s*\[(.*?)\]", _src, _re.S)
                        if not _mm:
                            return None
                        return set(_re.findall(r'"([a-z0-9_]+)"', _mm.group(1)))
                    except Exception:
                        return None

                _cur = _caps("workspace/gama_hc_daemon.py")
                _old = None
                for _m3, _nm3, _sz3 in _files:
                    if _nm3.startswith("gama_hc_daemon.py.bak") and _m3 < _now - 3600:
                        _old = _caps(os.path.join("~", _nm3))
                        if _old:
                            break
                _lines = []
                if _today:
                    _lines.append("Danas izmijenjeno (mtime):")
                    for _m3, _nm3, _sz3 in _today[:6]:
                        _lines.append("- %s  %s  %.1f KB" % (time.strftime("%H:%M", time.localtime(_m3)), _nm3, _sz3 / 1024.0))
                else:
                    _lines.append("Nema HC fajlova izmijenjenih danas (na ovoj masini).")
                if _cur:
                    _lines.append("")
                    _lines.append("Trenutno HC podrzava %d komandi." % len(_cur))
                if _cur and _old:
                    _newc = sorted(_cur - _old)
                    _gone = sorted(_old - _cur)
                    if _newc:
                        _lines.append("Novo: " + ", ".join(_newc[:20]))
                    if _gone:
                        _lines.append("Uklonjeno: " + ", ".join(_gone[:20]))
                return {"ok": True, "fastpath": "hc-news",
                        "say": "HC status (stvarni podaci sa masine, %s):\n%s" % (socket.gethostname(), "\n".join(_lines))}
            except Exception:
                pass
        if ("link" in t and _re.search(r"koji|koja|koje|glavn|vodj|vo\u0111|ulaz|sistem|tvoj|vas|va\u0161|web|ui", t)) or ("gdje" in t and ("vodj" in t or "vo\u0111" in t)):
            return {"ok": True, "say": "Main link (ONE entry, all capabilities):\n**%s**" % _lnk, "steps": 1, "fastpath": "sistem"}
        if ("ko si" in t or "identitet" in t or "koja firma" in t or "ko ste" in t or "ko je vod" in t):
            _n = len(TOOLS) + len(MCP_TOOLS)
            _mt = _ma = 0
            try:
                _mg = _MCPM[0]
                if _mcp_is_mgr(_mg):
                    _st = _mg.status() or {}
                    _mt = len(_st)
                    _ma = sum(1 for _v in _st.values() if (_v or {}).get("alive"))
            except Exception:
                pass
            try:
                _pn, _pt = len(PLUGINS), len(PLUGIN_TOOLS)
            except Exception:
                _pn, _pt = 0, 0
            return {"ok": True, "say": ("Ja sam GAMACODE — AI coding agent na vlastitoj infrastrukturi "
                    "(kod, istrazivanje, dokumenti, agentni alati). Imam %d alata, %d MCP servera (%d/%d zivih), "
                    "%d pluginova (%d alata); profil: %s. Glavni ulaz: **%s**.")
                    % (_n, _mt, _ma, _mt, _pn, _pt, _profile() or "default", _lnk), "steps": 1, "fastpath": "sistem"}
        # (third-party event details removed from public build)

    except Exception as e:
        log("try_fast_sistem greska: %s" % str(e)[:120])
    return None


