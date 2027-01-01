"""Extracted from gama_harness (bus_send) into gama_core.runtime.bus_send; live harness context resolved at call time."""


def bus_send(harness, text, kind="note", to="dispatcher", frm="harness@kuca"):
    h = harness
    CONFIG = h.CONFIG
    json = h.json
    url = str(CONFIG.get("bus_url") or "").rstrip("/")
    sec = str(CONFIG.get("bus_secret") or "")
    if not url or not sec:
        return {"ok": False, "err": "bus not configured"}
    try:
        import urllib.request
        data = json.dumps({"secret": sec, "to": to, "from": frm, "text": text, "kind": kind}).encode()
        req = urllib.request.Request(url + "/send", data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        return {"ok": False, "err": str(e)}

