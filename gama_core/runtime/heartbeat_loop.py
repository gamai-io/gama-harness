"""Extracted from gama_harness (heartbeat_loop) into gama_core.runtime.heartbeat_loop; live harness context resolved at call time."""


def heartbeat_loop(harness):
    h = harness
    CONFIG = h.CONFIG
    bus_send = h.bus_send
    json = h.json
    time = h.time
    while True:
        try:
            hv = {"service": "gama-harness", "node": "kuca", "port": CONFIG.get("port"),
                  "model": CONFIG.get("model"), "hc": "%s:%s" % (CONFIG.get("hc_host"), CONFIG.get("hc_port"))}
            bus_send(json.dumps(hv, ensure_ascii=False), kind="status", to="dispatcher")
        except Exception:
            pass
        time.sleep(600)

