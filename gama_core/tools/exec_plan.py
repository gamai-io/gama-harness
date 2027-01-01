"""Extracted from gama_harness (gama_exec_plan); live harness context resolved at call time."""


def exec_plan(harness, goal, subs, max_workers=9, timeout=150, label="DAG"):
    h = harness
    SM = h.SM
    _external_profile = h._external_profile
    _run_sub = h._run_sub
    _truncate = h._truncate
    emit_gama = h.emit_gama
    json = h.json
    log = h.log
    os = h.os
    time = h.time
    t0 = time.time()
    # SWARM_NOCAP_V1 (B15 2026-10-10): swarm/DAG run on REMOTE nodes (HC/opencode) -> do NOT cap
    try:
        _swmax = int(os.environ.get("GAMA_SWARM_MAX", "32"))
        if _swmax and int(max_workers or 1) > _swmax:
            max_workers = _swmax
    except Exception:
        pass
    log("%s plan (%d podzadataka): %s" % (label, len(subs), [(s["node"], s["cmd"]) for s in subs]))
    try:
        emit_gama("🕸 %s: %d podzadataka" % (label, len(subs)))
        for _s in subs:
            emit_gama("👤 #%s [%s]: %s" % (_s.get("id"), _s.get("node"), _truncate(str(_s.get("cmd") or ""), 110)))
    except Exception:
        pass
    done, results, traj = set(), {}, []
    import concurrent.futures as _cf
    guard = 0
    with _cf.ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(subs) + 1))) as ex:
        while len(done) < len(subs) and guard < 12:
            guard += 1
            ready = [s for s in subs if s["id"] not in done and all(d in done for d in s["deps"])]
            if not ready:
                break
            futs = {}
            for s in ready:
                ctx = {}
                for d in s.get("deps", []):
                    rr = results.get(d) or {}
                    if rr:
                        ctx[str(d)] = rr.get("out") if rr.get("out") is not None else rr.get("err")
                futs[ex.submit(_run_sub, s, timeout, ctx)] = s
            for f in _cf.as_completed(futs):
                s = futs[f]
                try:
                    r = f.result()
                except Exception as e:
                    r = {"ok": False, "err": str(e)}
                results[s["id"]] = r
                done.add(s["id"])
                traj.append({"tool": "hc:" + str(s["node"]), "args": {"cmd": s["cmd"]}, "ok": bool(r.get("ok"))})
                try:
                    _oo = r.get("out") if r.get("out") is not None else r.get("err")
                    if isinstance(_oo, (dict, list)):
                        _oo = json.dumps(_oo, ensure_ascii=False)
                    emit_gama(("✓" if r.get("ok") else "✗") + " #%s [%s]: %s" % (s.get("id"), s.get("node"), _truncate(str(_oo or ""), 130)))
                except Exception:
                    pass
    okn = sum(1 for r in results.values() if r.get("ok"))
    lines = []
    for s in subs:
        r = results.get(s["id"]) or {}
        o = r.get("out")
        if s["node"] in ("all", "svi", "svima", "*") and isinstance(o, dict):
            ok2 = sum(1 for v in o.values() if (v or {}).get("ok"))
            lines.append("[%s] %s @all -> %d/%d cvorova OK" % ("OK" if r.get("ok") else "FAIL", s["cmd"], ok2, len(o)))
        else:
            if isinstance(o, (dict, list)):
                o = json.dumps(o, ensure_ascii=False)[:300]
            _v = " [verified]" if r.get("verified") else (" [NEVERIFIED]" if "verify_windows" in r else "")
            lines.append("[%s] %s @%s%s -> %s" % ("OK" if r.get("ok") else "FAIL", s["cmd"], s["node"], _v, str(o)[:220]))
    say = "%s izvrsen: %d/%d podzadataka OK (workers=%d).\n%s" % (label, okn, len(subs), max_workers, "\n".join(lines))
    try:
        if (not _external_profile()) and SM:
            SM.learn_from_trajectory(goal, traj, say)
    except Exception:
        pass
    return {"ok": okn == len(subs), "say": say, "steps": len(subs), "fastpath": label.lower(),
            "timing": {"exec": round(time.time() - t0, 2)},
            "plan": subs, "results": {str(k): v for k, v in results.items()}, "trajectory": traj}


