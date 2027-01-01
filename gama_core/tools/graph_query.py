"""Extracted from gama_harness (graph_query) into gama_core.tools.graph_query; live harness context resolved at call time."""


def graph_query(harness, q, k=8):
    h = harness
    _graph_load = h._graph_load
    _re = h._re
    d=_graph_load()
    if not d: return {"ok":False,"err":"no graph.json (run: graphify extract <dir> --code-only)"}
    qt=[w for w in _re.findall(r"[a-zA-Z0-9_]{3,}",(q or "").lower())]
    nodes=d.get("nodes") or []
    links=d.get("links") or []
    nidx={n.get("id"):n for n in nodes}
    score={}
    for n in nodes:
        hay=(str(n.get("label") or "")+" "+str(n.get("id") or "")+" "+str(n.get("source_file") or "")).lower()
        sc=sum(1 for t in qt if t in hay)
        if sc: score[n.get("id")]=sc
    top=sorted(score.items(), key=lambda x:-x[1])[:int(k)]
    out=[]
    for nid,sc in top:
        n=nidx.get(nid) or {}
        nb=[l for l in links if l.get("source")==nid or l.get("target")==nid][:6]
        out.append({"label":n.get("label"),"file":n.get("source_file"),"loc":n.get("source_location"),
                    "community":n.get("community"),
                    "veze":[{"rel":l.get("relation"),"sa":(nidx.get(l.get("target")) or {}).get("label") if l.get("source")==nid else (nidx.get(l.get("source")) or {}).get("label")} for l in nb]})
    return ({"ok":True,"query":q,"rezultati":out,"count":len(out)} if out else {"ok":False,"query":q,"rezultati":[],"count":0,"err":"no results"})  # GRAPH_EMPTY_V1

