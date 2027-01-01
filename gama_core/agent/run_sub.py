"""Extracted from gama_harness (_run_sub) into gama_core.agent.run_sub; live harness context resolved at call time."""


def _run_sub(harness, s, timeout=150, ctx=None, model=None):
    h = harness
    GUI_VERBS = h.GUI_VERBS
    _model_main = h._model_main
    _node_titles = h._node_titles
    _verify_branch = h._verify_branch
    claude_ask = h.claude_ask
    fleet_all = h.fleet_all
    fleet_hc = h.fleet_hc
    json = h.json
    llm_chat = h.llm_chat
    mcp_call = h.mcp_call
    node = s.get("node") or "auto"
    cmd = s.get("cmd") or ""
    if not cmd:
        return {"ok": False, "err": "empty command"}
    if node in ("all", "svi", "svima", "*"):
        r = fleet_all(cmd, timeout=timeout)
        res = r.get("results") or {}
        okc = sum(1 for v in res.values() if (v or {}).get("ok"))
        fails = r.get("fails") or [n for n, v in res.items() if not (v or {}).get("ok")]
        ok = bool(r.get("ok")) and okc > 0
        return {"ok": ok, "node": "all", "out": res, "partial": bool(fails), "fails": fails}
    if node in ("claude", "claude-code", "claude_code", "ai", "llm", "agent", "model", "gama"):
        data = ""
        if ctx:
            try:
                data = "\n\nPodaci iz prethodnih koraka (JSON):\n" + json.dumps(ctx, ensure_ascii=False)[:8000]
            except Exception:
                data = "\n\n" + str(ctx)[:4000]
        if node in ("claude", "claude-code", "claude_code", "ai"):
            r = claude_ask(cmd + data, timeout=max(timeout, 200))
            return {"ok": r.get("ok"), "node": "claude", "out": r.get("answer"), "err": r.get("err", "")}
        try:
            rr = llm_chat([{"role": "system", "content": "Ti si GAMA radnik. Zadatak odradi konkretno, kratko i tacno; iskoristi podatke iz konteksta ako ih ima."},
                           {"role": "user", "content": cmd + data}], model=model or _model_main(), timeout=max(timeout, 150))
            ans = (rr.get("message") or {}).get("content") if rr.get("ok") else None
            return {"ok": bool(ans and ans.strip()), "node": "llm", "out": ans, "err": rr.get("err", "")}
        except Exception as e:
            return {"ok": False, "node": "llm", "err": str(e)[:200]}
    if node in ("sql", "db"):  # SWARM_SQL_V1 (2026-10-31)
        try:
            _r = mcp_call("sql", {"query": cmd, "db": s.get("db") or "appdb"})
            _o = _r.get("result") if isinstance(_r, dict) and _r.get("result") is not None else _r
            return {"ok": bool(isinstance(_r, dict) and _r.get("ok")), "node": "sql", "out": _o}
        except Exception as e:
            return {"ok": False, "node": "sql", "err": str(e)[:200]}
    if node in ("auto", "kuca", "kuća", "local", "127.0.0.1", ""):
        node = "kuca"
    c = cmd.strip().lower()
    gui = any(c.startswith(v) for v in GUI_VERBS)
    pre = _node_titles(node) if gui else None
    res = fleet_hc(node, cmd, timeout=timeout)
    return _verify_branch(node, cmd, res, pre) if gui else res

