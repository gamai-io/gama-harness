"""Extracted from gama_harness (gama_try_fast_multi_agent); live harness context resolved at call time."""


def try_fast_multi_agent(harness, text):
    """MULTI_AGENT_ORCH_V1: 'orchestriraj + 3 podagenta + sestre' -> batch+sister pa sinteza."""
    h = harness
    _MA_CACHE = h._MA_CACHE
    _MA_INFLIGHT = h._MA_INFLIGHT
    _re = h._re
    _sane_model = h._sane_model
    _threading = h._threading
    hashlib = h.hashlib
    llm_chat = h.llm_chat
    log = h.log
    os = h.os
    sister_agent = h.sister_agent
    time = h.time
    tool_subagent_batch = h.tool_subagent_batch
    try:
        _t = str(text or "")
        try:
            _ck = hashlib.sha256(_t.strip().encode("utf-8")).hexdigest()[:16]
            _hit = _MA_CACHE.get(_ck)
            if _hit and (time.time() - _hit[0]) < 900:
                log("MULTI_AGENT_CACHE_V1: hit (%d s stari)" % int(time.time() - _hit[0]))
                return _hit[1]
            _ev = _MA_INFLIGHT.get(_ck)
            if _ev is not None:
                log("MULTI_AGENT_INFLIGHT_V1: cekam prvi rezultat")
                _ev.wait(timeout=420)
                _hit2 = _MA_CACHE.get(_ck)
                if _hit2:
                    return _hit2[1]
                return None
        except Exception:
            _ck = None
        # was hijacked in 97s into a multi_agent+Codex/Claude flow with a shortened /tmp/harness_cha path.
        if not _re.search(r"(?i)(orchestr\w*|orkestrir\w*|multi[\s_-]?agent|\b(?:3|tri)\s+(?:podagenta|subagenta|agentа|agenta)\b|fanout_all)", _t):
            return None
        if not _re.search(r"(?i)(podagent|subagent|multi[\s_-]?agent|sestr|claude|codex)", _t):
            return None
        if _re.search(r"(?i)(nemoj|ne\s+koristi|ne\s+zovi|bez\s+(?:multi|orkestr|sestr)|samo\s+(?:jedan|1)\s+(?:subagent|podagent))", _t):
            return None
        _tasks = []
        _m = _re.search(r"\((.*?)\)", _t)
        if _m:
            _raw = _m.group(1)
            _parts = [x.strip() for x in _re.split(r",|;", _raw) if len(x.strip()) > 3]
            if len(_parts) < 3:
                _parts = [x.strip() for x in _re.split(r"\s+i\s+", _raw) if len(x.strip()) > 3]
            _tasks = _parts
        if len(_tasks) < 2:
            _tasks = ["Istraži temu i navedi 3 relevantna izvora ili alata.",
                      "Predloži arhitekturu i 4 konkretne komande.",
                      "Napravi test plan i 5 rizika (tehnickih i pravnih)."]
        _tasks = _tasks[:3]
        _topic = _re.sub(r"(?i)^.*?brief\s+(za\s+)?", "", _t)[:160].strip() or _t[:160]
        _topic = _re.sub(r"\s*\(.*?\)\s*", " ", _topic).strip(" .,:;-")[:160]
        _tasks = [("%s: %s" % (_topic, x)) if _topic else x for x in _tasks]
        _LEAN = ["web_search", "web_fetch", "fs_read", "fs_grep", "fs_glob", "memory_search", "sql", "zbroj"]
        _tasks = [{"task": "Odgovori direktno, max 5 bulleta, bez lutanja; alate koristi samo ako je neophodno. " + t,
                   "max_steps": 4, "tools_allow": _LEAN,
                   "isolation": ("worktree" if _re.search(r"(?i)(fajl|file|kod|code|refaktor|patch|bug|repo)", t) else "none")}
                  for t in _tasks]
        log("MULTI_AGENT_ORCH_V1: start (%d podagenata + sestre)" % len(_tasks))
        try:
            if _ck:
                _ev0 = _MA_INFLIGHT.get(_ck)
                if _ev0 is None:
                    _ev0 = _threading.Event()
                    _MA_INFLIGHT[_ck] = _ev0
        except Exception:
            _ev0 = None
        _batch = tool_subagent_batch({"tasks": _tasks, "max_steps": 6})
        _res = []
        _failed = []
        for _x in (_batch.get("results") or []):
            log("MULTI_AGENT_SUB_V1 ok=%s steps=%s err=%s task=%s" % (_x.get("ok"), _x.get("steps"), str(_x.get("err"))[:120], str(_x.get("task"))[:70]))
            if _x.get("ok") and str(_x.get("say") or "").strip():
                _res.append("PODAGENT [%s]:\n%s" % (str(_x.get("task"))[:80], str(_x.get("say") or "")[:1800]))
            else:
                _failed.append(str(_x.get("task") or ""))
        if _failed:
            try:
                import concurrent.futures as _cfp
                def _plain(_t):
                    try:
                        _lr = llm_chat([{"role": "system", "content": "Ti si istrazivac. Daj 4-5 konkretnih bulleta sa cinjenicama; oznaci nesigurno sa 'provjeriti'; bez izmisljanja."},
                                        {"role": "user", "content": _t[:1200]}],
                                       timeout=90, model=_sane_model(os.environ.get("GAMA_CODE_MODEL") or "deepseek/deepseek-flash"))
                        _tx = ((_lr or {}).get("message") or {}).get("content") or ""
                        return _t, str(_tx).strip()
                    except Exception as _e:
                        return _t, "greska: %s" % str(_e)[:80]
                with _cfp.ThreadPoolExecutor(max_workers=min(3, len(_failed))) as _exp:
                    for _t, _tx in _exp.map(_plain, _failed[:3]):
                        if _tx:
                            _res.append("PODAGENT [%s] (LLM fallback, bez alata):\n%s" % (_t[:80], _tx[:1800]))
            except Exception:
                pass
        _sis = []
        try:
            import concurrent.futures as _cf
            def _one(_ag):
                try:
                    _r = sister_agent("Kratko (max 4 bulleta): dopuni ili ospori za: %s. Fokus rizici i propusti." % _topic[:140],
                                      prefer=_ag, kind="review")
                    return _ag, _r
                except Exception as _e:
                    return _ag, {"ok": False, "err": str(_e)[:120]}
            with _cf.ThreadPoolExecutor(max_workers=2) as _ex:
                for _ag, _r in _ex.map(_one, ["claude", "codex"]):
                    if isinstance(_r, dict) and _r.get("ok") and _r.get("out"):
                        _sis.append("SESTRA %s: %s" % (_ag, str(_r.get("out"))[:800]))
        except Exception:
            pass
        if not _res and not _sis:
            return None
        _body = "Tema: %s\n\n%s\n\n%s\n\nSintetizuj finalni tehnicki brief: 3 sekcije, tabela rizika (rizik/uticaj/mjera), 3 preporuke. " \
                "Obavezno navedi doprinos po izvoru: PODAGENT 1/2/3 i SESTRE (Claude/Codex) — sta je ko dodao i gdje se ne slazu. " \
                "Ako neki podagent nije dao nalaz, reci to iskreno." % (_topic, "\n\n".join(_res), "\n\n".join(_sis))
        _llm = llm_chat([{"role": "system", "content": "Ti si tehnicki lead. Sažmi nalaze podagenata i sestara, bez izmisljanja; "
                                                      "navedi neslaganja i dokaze."},
                         {"role": "user", "content": _body}],
                        timeout=45, model=_sane_model(os.environ.get("GAMA_CODE_MODEL") or "deepseek/deepseek-flash"))
        _say = ((_llm or {}).get("message") or {}).get("content") or ""
        if not str(_say).strip():
            return None
        _out = {"ok": True, "say": str(_say).strip()[:14000], "steps": 1, "engine": "multi_agent",
                "fastpath": "multi_agent",
                "subagents": [{"task": str(x.get("task"))[:120], "ok": x.get("ok"), "steps": x.get("steps")} for x in (_batch.get("results") or [])],
                "fallbacks": len(_failed),
                "sisters": [s.split(":")[0] for s in _sis]}
        try:
            if _ck:
                _MA_CACHE[_ck] = (time.time(), _out)
                if len(_MA_CACHE) > 32:
                    for _k in list(_MA_CACHE)[:-16]:
                        _MA_CACHE.pop(_k, None)
        except Exception:
            pass
        try:
            if _ck and _ev0 is not None:
                _ev0.set()
                _MA_INFLIGHT.pop(_ck, None)
        except Exception:
            pass
        return _out
    except Exception:
        try:
            if _ck and _ev0 is not None:
                _ev0.set()
                _MA_INFLIGHT.pop(_ck, None)
        except Exception:
            pass
        return None


