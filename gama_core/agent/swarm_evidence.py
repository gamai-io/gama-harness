"""Extracted from gama_harness (_swarm_evidence) into gama_core.agent.swarm_evidence; live harness context resolved at call time."""


def _swarm_evidence(harness, workers, results):
    h = harness
    _re = h._re
    json = h.json
    out = []
    for w in workers:
        r = results.get(w.get("id")) or {}
        node = str(w.get("node") or "")
        cmd = str(w.get("cmd") or "")
        o = r.get("out")
        try:
            if node == "sql":
                txt = json.dumps(o, ensure_ascii=False) if isinstance(o, (dict, list)) else str(o)
                out.append("SQL `%s` -> %s" % (cmd[:80], txt[:500]))
            elif node == "all" and "who" in cmd:
                if isinstance(o, dict):
                    ok = [k for k, v in o.items() if isinstance(v, dict) and v.get("ok")]
                    out.append("remote (%d): %s" % (len(ok), ", ".join(ok)))
                else:
                    out.append("remote: %s" % str(o)[:500])
            elif "nvidia-smi" in cmd:
                t = str(o)
                _m = _re.findall(r"(Quadro[^\n]{0,80}|RTX[^\n]{0,80}|[0-9]{4,6}\s*MiB)", t)
                out.append("GPU: %s" % ((_m[0].strip() if _m else t[:250])))
            elif "inventory" in cmd and isinstance(o, dict):
                out.append("%s: disk_free=%s/%s GB, RAM=%s GB, cores=%s" % (node, o.get("disk_free_gb"), o.get("disk_total_gb"), o.get("ram_gb"), o.get("cores")))
        except Exception:
            pass
    return out

