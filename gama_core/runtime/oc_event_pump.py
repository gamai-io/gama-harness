"""Extracted from gama_harness (_oc_event_pump) into gama_core.runtime.oc_event_pump; live harness context resolved at call time."""


def _oc_event_pump(harness):
    """Continuously reads opencode /event and fans out to all /stream clients (one connection, no reconnect stacking)."""
    h = harness
    _OC_BASE = h._OC_BASE
    emit_event = h.emit_event
    json = h.json
    requests = h.requests
    time = h.time
    if requests is None:
        return
    while True:
        try:
            r = requests.get(_OC_BASE + "/event", stream=True, timeout=(6, 3600))
            try:
                r.encoding = "utf-8"
            except Exception:
                pass
            for ln in r.iter_lines(decode_unicode=True):
                if not ln or not ln.startswith("data: "):
                    continue
                try:
                    d = json.loads(ln[6:])
                except Exception:
                    continue
                emit_event({"oc": d})
        except Exception:
            time.sleep(3)

