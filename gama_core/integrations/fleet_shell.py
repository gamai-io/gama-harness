"""Extracted from gama_harness (fleet_shell) into gama_core.integrations.fleet_shell; live harness context resolved at call time."""


def fleet_shell(harness, node, shellcmd, timeout=200):
    h = harness
    CONFIG = h.CONFIG
    _is_local_target = h._is_local_target
    hc = h.hc
    os = h.os
    requests = h.requests
    if _is_local_target(node) or str(node).lower() == "":
        r = hc("shell " + str(shellcmd), timeout=timeout)
        return {"ok": bool(r.get("ok")), "out": r.get("out", r), "node": node, "err": r.get("err", "")}
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    url = str(CONFIG.get("fleet_most") or "http://127.0.0.1:7200/fleet")
    try:
        r = requests.post(url, json={"to": node, "cmd": "shell " + shellcmd,
                                     "tok": str(os.environ.get("GAMA_HC_TOKEN") or CONFIG.get("hc_tok") or "")}, timeout=timeout)
        r.raise_for_status()
        j = r.json() or {}
        res = (j.get("results") or {}).get(node) or {}
        return {"ok": bool(res.get("ok")), "out": res.get("out", ""), "node": node,
                "err": res.get("err", "")}
    except Exception as e:
        return {"ok": False, "err": "fleet(%s): %s" % (node, e)}

