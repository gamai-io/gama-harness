"""Extracted from gama_harness (_conv_mem_line) into gama_core.memory.conv_mem_line; live harness context resolved at call time."""


def _conv_mem_line(harness, it):
    h = harness
    time = h.time
    try:
        _ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(it.get("ts") or 0)))
    except Exception:
        _ts = ""
    _u = str(it.get("u") or "")[:180]
    _a = str(it.get("a") or "")[:260]
    _sid = str(it.get("sid") or "")[:8]
    _tp = str(it.get("topic") or "")[:70]
    return "- [%s · sid %s%s] K: %s | A: %s" % (_ts, _sid, (" · " + _tp) if _tp else "", _u, _a)

