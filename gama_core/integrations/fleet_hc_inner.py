"""Extracted from gama_harness (_fleet_hc_inner) into gama_core.integrations.fleet_hc_inner; live harness context resolved at call time."""


def _fleet_hc_inner(harness, node, hccmd, timeout=120):
    h = harness
    CONFIG = h.CONFIG
    _direct_hc_node = h._direct_hc_node
    _is_local_target = h._is_local_target
    hc = h.hc
    os = h.os
    requests = h.requests
    if _is_local_target(node):
        r = hc(hccmd, timeout=timeout)
        ok = r.get("ok")
        if ok is None:
            ok = not r.get("err")
        return {"ok": bool(ok), "node": node, "out": r, "err": r.get("err", "")}
    # DIRECT_TCP_FIRST_V1 (B1/P2): udaljeni cvor -> direktni TCP :7100, pa remote1 most fallback.
    _dr = _direct_hc_node(node, hccmd, timeout)
    if isinstance(_dr, dict):
        return {"ok": bool((_dr.get("ok") is not False) and not _dr.get("err") and not _dr.get("denied")), "node": node,
                "out": _dr, "err": _dr.get("err", ""), "via": "direct"}
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    url = str(CONFIG.get("fleet_most") or "http://127.0.0.1:7200/fleet")
    try:
        r = requests.post(url, json={"cmd": hccmd, "to": node, "tok": str(os.environ.get("GAMA_HC_TOKEN") or CONFIG.get("hc_tok") or "")}, timeout=timeout)
        j = r.json() or {}
        _all = (j.get("results") or j.get("rezultati") or {})
        if isinstance(_all, dict) and node in _all:
            res = _all.get(node) or {}
        elif not _all:
            res = j  # bridge returned a direct answer (without node map)
        else:
            return {"ok": False, "node": node, "err": "node_not_in_results", "reachable": False}  # NODE_MISSING_V1
        return {"ok": bool(res.get("ok", False)) and not res.get("err"), "node": node,
                "out": res.get("out") if res.get("out") is not None else res,
                "err": res.get("err", "")}
    except Exception as e:
        return {"ok": False, "node": node, "err": "fleet(%s): %s" % (node, e)}

