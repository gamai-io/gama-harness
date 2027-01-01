"""Extracted from gama_harness (_graph_load) into gama_core.memory.graph_load; live harness context resolved at call time."""


def _graph_load(harness):
    h = harness
    WORKDIR = h.WORKDIR
    _GR = h._GR
    json = h.json
    os = h.os
    if _GR[0] is not None: return _GR[0]
    try:
        fp=os.path.join(WORKDIR,"graphify-out","graph.json")
        _GR[0]=json.load(open(fp,encoding="utf-8")) if os.path.exists(fp) else False
    except Exception:
        _GR[0]=False
    return _GR[0]

