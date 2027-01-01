"""Extracted from gama_harness (fleet_all) into gama_core.integrations.fleet_all; live harness context resolved at call time."""


def fleet_all(harness, hccmd, timeout=120):
    """Posalji HC komandu SVIM cvorovima paralelno (remote1 most)."""
    h = harness
    CONFIG = h.CONFIG
    os = h.os
    requests = h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    url = str(CONFIG.get("fleet_most") or "http://127.0.0.1:7200/fleet")
    try:
        r = requests.post(url, json={"cmd": hccmd, "tok": str(os.environ.get("GAMA_HC_TOKEN") or CONFIG.get("hc_tok") or "")}, timeout=timeout)
        j = r.json() or {}
        res = j.get("results") or j.get("rezultati") or {}
        return {"ok": True, "results": res, "fails": j.get("fails") or [n for n, v in res.items() if not (v or {}).get("ok")]}
    except Exception as e:
        return {"ok": False, "err": "fleet_all: %s" % e}

