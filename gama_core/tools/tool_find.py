"""Extracted from gama_harness (tool_find) into gama_core.tools.tool_find; live harness context resolved at call time."""


def tool_find(harness, query, machine="", ext="", recent=0, sort="name", directory="", limit=50):
    """GAMA_FIND_V1: file search via `gama-find` (Windows: Everything/es.exe; Linux: plocate/fd).
    Locally (localnode) or on the node via the fleet bridge. Returns JSON {results:[{path,name,size,mtime}]}."""
    h = harness
    _is_local_target = h._is_local_target
    fleet_shell = h.fleet_shell
    json = h.json
    import subprocess as _sp
    q = str(query or "").strip()
    if not q:
        return {"ok": False, "err": "query is required (e.g. '*.pdf' or 'invoice*')"}
    try:
        lim = int(limit or 50)
    except Exception:
        lim = 50
    argv = ["gama-find", q, "--json", "--limit", str(lim)]
    if ext:
        argv += ["--ext", str(ext)]
    if recent:
        argv += ["--recent", str(int(recent))]
    if sort:
        argv += ["--sort", str(sort)]
    if directory:
        argv += ["--dir", str(directory)]
    node = str(machine or "").strip().lower()
    try:
        if node and not _is_local_target(node):
            line = " ".join(('"%s"' % a if (" " in a or a.startswith("*")) else a) for a in argv)
            r = fleet_shell(node, line, timeout=90)
            out = str(r.get("out") or "")
            try:
                d = json.loads(out)
                d["node"] = node
                return d
            except Exception:
                return {"ok": bool(r.get("ok")), "node": node, "raw": out[:3000], "err": r.get("err", "")}
        p = _sp.run(argv, capture_output=True, text=True, timeout=90)
        try:
            return json.loads(p.stdout.strip() or "{}")
        except Exception:
            return {"ok": p.returncode == 0, "raw": (p.stdout or p.stderr)[:3000]}
    except Exception as e:
        return {"ok": False, "err": "find: %s" % str(e)[:150]}

