"""Extracted from gama_harness (gama_swarm_fast); live harness context resolved at call time."""


def swarm_fast(harness, goal, agents=4):
    """SWARM_FAST_V1.1: orchestration WITHOUT sequential LLM merge (concat) and without 'claude'.
    Plan (fast) -> N workers in parallel -> local concat.
    'turbo' in the text = no planner (deterministic angles, fastest).
    'lokalni swarm' or CONFIG swarm_worker_model = workers on a fast/local model."""
    h = harness
    CONFIG = h.CONFIG
    RES = h.RES
    SWARM_FAST_SYS = h.SWARM_FAST_SYS
    TURBO_ANGLES = h.TURBO_ANGLES
    _folda = h._folda
    _model_main = h._model_main
    _provider_list = h._provider_list
    _re = h._re
    _run_sub = h._run_sub
    _swarm_evidence = h._swarm_evidence
    _truncate = h._truncate
    emit_gama = h.emit_gama
    fleet_summary = h.fleet_summary
    is_machine_goal = h.is_machine_goal
    llm_chat = h.llm_chat
    log = h.log
    os = h.os
    plan_dag = h.plan_dag
    swarm = h.swarm
    time = h.time
    t0 = time.time()
    try:
        goal = _re.sub(r'^\s*(?:fastswarm|swarm[- ]?fast|brzi swarm|swarm brzo|turbo swarm|swarm turbo|swarm)\s*\d*\s*agenata\s*:?\s*',
                       '', str(goal or ''), flags=_re.I).strip() or goal
    except Exception:
        pass
    _gl0 = _folda(str(goal).lower())
    _biz0 = any(k in _gl0 for k in ("kupac", "kupci", "sql", "baza", "pdv", "cijen", "ponud", "faktur", "gpu", "disk", "prostor", "marz"))
    if is_machine_goal(goal) and not _biz0:  # SWARM_LOOPFIX_V1 (2026-10-31): ne rekurziraj za B2B
        return swarm(goal, agents=agents)
    n = max(2, min(int(os.environ.get("GAMA_SWARM_MAX", "32")), int(agents or 4)))  # SWARM_32_V1 (B15): do 32 radnika
    wmodel = None
    try:
        if _re.search(r'(cloud|deepseek)\s+swarm|swarm\s+(cloud|deepseek)', str(goal), _re.I):
            wmodel = None
        elif _re.search(r'(gpu|lokaln[io]?)\s+swarm|swarm\s+(gpu|lokaln)', str(goal), _re.I):
            wmodel = None  # QUALITY_V1: radnici na glavnom modelu (ne slab 7B)
        else:
            wmodel = str(CONFIG.get("swarm_worker_model") or "") or None
    except Exception:
        wmodel = None
    _local_workers = False
    try:
        if wmodel:
            for _p in _provider_list("llm"):
                if str(_p.get("model")) == str(wmodel) and str(_p.get("tier")) == "local":
                    _local_workers = True
                    break
    except Exception:
        pass
    try:
        if RES is not None and _local_workers and str(os.environ.get("GAMA_FORCE_SWARM", "0")).lower() not in ("1", "true", "on", "yes"):
            _cn, _ov = RES.cap_workers(n)
            if _cn < n:
                log("OVERLOAD_GUARD_V1 swarm_fast workers %d->%d (local; %s)" % (n, _cn, "; ".join(_ov.get("why") or [])))
                n = max(2, _cn)
    except Exception:
        pass
    turbo = bool(_re.search(r'\b(turbo|bez plana)\b', str(goal), _re.I))
    if turbo:
        subs, err = None, "turbo"
    else:
        # SWARM_FAST_V13: planer na Vast GPU (kratak JSON), cloud swarm ga drzi na glavnom modelu.
        _pm = None  # QUALITY_V1: planner uvijek jak model (ne slab 7B)
        subs, err = plan_dag(goal, sys_prompt=SWARM_FAST_SYS.replace("{N}", str(n)), timeout=25, model=_pm)
    t_plan = time.time() - t0
    if not subs:
        subs = [{"id": i + 1, "node": "llm", "deps": [],
                 "cmd": ("Obradi dio '%s' za zadatak; konkretno i kratko: %s" % (TURBO_ANGLES[i % len(TURBO_ANGLES)], goal))}
                for i in range(n)]
    workers = [s for s in subs if str(s.get("node")) in ("llm", "agent", "model", "gama")]
    if not workers:
        workers = subs
    workers = [{"id": w.get("id", i + 1), "node": "llm", "cmd": w.get("cmd", ""), "deps": []}
               for i, w in enumerate(workers)]
    _wi = 0
    while len(workers) < n:
        _ang = TURBO_ANGLES[_wi % len(TURBO_ANGLES)]; _wi += 1
        workers.append({"id": len(workers) + 1, "node": "llm", "deps": [],
                        "cmd": "Obradi aspekt '%s' za zadatak; konkretno i kratko: %s" % (_ang, goal)})
    try:
        _gl = _folda(str(goal).lower())
        _bizx = any(x in _gl for x in ("kupac", "sql", "baza", "pdv", "cijen", "ponud", "faktur", "gpu", "disk", "servis", "mrez", "koliko"))
        if (not _bizx) and (("flot" in _gl) or ("cvor" in _gl) or ("hostname" in _gl) or (" who " in _gl) or ("ping" in _gl) or (("masin" in _gl or "masina" in _gl) and any(x in _gl for x in ("nas", "nasa", "nase", "nasih", "lista", "koje", "online", "cvor")))):
            _fc = fleet_summary() or ""
            _nodes = [ln.split("=")[0].strip(" -").strip() for ln in _fc.splitlines() if "=" in ln]
            if _fc:
                for _i, _w in enumerate(workers):
                    if _nodes:
                        _nd = _nodes[_i % len(_nodes)]
                        _w["cmd"] = ("KONTEKST (STVARNO stanje nase remote, koristi OVE podatke, NE izmisljaj):\n" + _fc[:2400]
                                     + "\n\nTVOJ ZADATAK: za cvor \u201e" + _nd + "\u201c vrati TACNO hostname i OS iz konteksta (kratko, jedan red).")
                    else:
                        _w["cmd"] = ("KONTEKST (STVARNO stanje nase remote):\n" + _fc[:2000] + "\n\nZADATAK: " + str(_w.get("cmd") or ""))
                log("SWARM_CTX_V2: %d radnika, cvorova=%d" % (len(workers), len(_nodes)))
    except Exception:
        pass
    try:
        _g2 = _folda(str(goal).lower())
        _tt = []
        if any(k in _g2 for k in ("kupac", "kupci", "konto")) and any(k in _g2 for k in ("koliko", "broj", "count")):
            _tt.append({"node": "sql", "cmd": "SELECT COUNT(*) AS n FROM customers", "deps": [], "db": "appdb"})
        if "gpu" in _g2:
            _tt.append({"node": "vast", "cmd": "shell nvidia-smi", "deps": []})
        if any(k in _g2 for k in ("flot", "cvor", "who")):
            _tt.append({"node": "all", "cmd": "who", "deps": []})
        if any(k in _g2 for k in ("disk", "prostor")):
            _tt.append({"node": "localnode", "cmd": "inventory", "deps": []})
        if _tt:
            _keep = [w for w in workers if str(w.get("node")) == "llm"][:max(0, n - len(_tt))]
            workers = _tt + _keep
            for _i, _w in enumerate(workers):
                _w["id"] = _i + 1
            log("SWARM_TOOLS_V1: %d tool + %d llm" % (len(_tt), len(_keep)))
    except Exception:
        pass
    t1 = time.time()
    results = {}
    try:
        emit_gama("🐝 swarm: %d radnika (plan %.1fs)" % (len(workers), t_plan))
        for _w in workers:
            emit_gama("👤 radnik %s: %s" % (_w.get("id"), _truncate(str(_w.get("cmd") or ""), 110)))
    except Exception:
        pass
    import concurrent.futures as _cf
    with _cf.ThreadPoolExecutor(max_workers=max(1, len(workers))) as ex:
        futs = {ex.submit(_run_sub, w, 90, None, wmodel): w for w in workers}
        for f in _cf.as_completed(futs):
            w = futs[f]
            try:
                r = f.result()
            except Exception as e:
                r = {"ok": False, "err": str(e)}
            results[w["id"]] = r
            try:
                _oo = r.get("out") if r.get("out") is not None else r.get("err")
                emit_gama(("✓" if r.get("ok") else "✗") + " radnik %s: %s" % (w.get("id"), _truncate(str(_oo or ""), 130)))
            except Exception:
                pass
    t_workers = time.time() - t1
    parts = []
    for w in workers:
        r = results.get(w["id"]) or {}
        o = r.get("out") if r.get("out") is not None else r.get("err")
        parts.append("## %s\n%s" % (_truncate(str(w.get("cmd") or ""), 90), str(o or "")[:6000]))
    say = "\n\n".join(parts)
    okn = sum(1 for r in results.values() if r.get("ok"))
    _ev = _swarm_evidence(workers, results) if okn > 0 else []  # SWARM_EVIDENCE_V1 (2026-10-31)
    if _ev:
        _extra = []
        for _w in workers:
            _c = str(_w.get("cmd") or "").lower()
            if str(_w.get("node")) == "llm" and any(_k in _c for _k in ("pdv", "izracun", "marz", "porez")):
                _r = results.get(_w.get("id")) or {}
                if _r.get("ok") and _r.get("out"):
                    _extra.append(str(_r.get("out"))[:700])
        say = "**DOKAZI (alati):**\n" + "\n".join(_ev)
        try:
            _mp = _re.search(r"pdv\s*(\d+(?:[.,]\d+)?)\s*%\s*(?:na|od)\s*(\d+(?:[.,]\d+)?)", str(goal), _re.I)
            if _mp:
                _pp = float(_mp.group(1).replace(",", ".")); _bb = float(_mp.group(2).replace(",", "."))
                _pd = _bb * _pp / 100.0
                say += "\nPDV %s%% na %s: PDV=%.2f, ukupno=%.2f" % (_mp.group(1), _mp.group(2), _pd, _bb + _pd)
        except Exception:
            pass
        if _extra:
            say += "\n\n**Izracun:**\n" + "\n".join(_extra)
    elif len(parts) > 1 and okn > 0:
        try:
            _sm = [{"role": "system", "content": "Ti si GAMA koordinator. Odgovori ISKLJUCIVO na osnovu EVIDENCE ispod. NE koristi vanjsko znanje i NE izmisljaj cjenovnike, specifikacije ni brojeve. Ako podatak nije u EVIDENCE, reci 'nije provjereno'. Zadrzi tacne brojeve iz EVIDENCE; kratko, po tackama."},
                   {"role": "user", "content": "CILJ: " + str(goal) + "\n\nEVIDENCE (STVARNI IZLAZI ALATA; koristi SAMO ovo):\n" + "\n\n".join(parts)[:12000]}]
            _sr = llm_chat(_sm, timeout=60)
            if _sr.get("ok"):
                _sc = ((_sr.get("message") or {}).get("content") or "").strip()
                if _sc:
                    say = _sc
        except Exception:
            pass
    return {"ok": okn == len(workers), "say": say, "steps": len(workers),
            "fastpath": "swarm-turbo" if turbo else "swarm-fast", "worker_model": wmodel or _model_main(),
            "timing": {"plan": round(t_plan, 2), "workers": round(t_workers, 2),
                       "merge": 0.0, "total": round(time.time() - t0, 2)},
            "plan": workers, "results": {str(k): v for k, v in results.items()}}


