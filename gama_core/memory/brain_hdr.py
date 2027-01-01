"""Extracted from gama_harness (_brain_hdr) into gama_core.memory.brain_hdr; live harness context resolved at call time."""


def _brain_hdr(harness):
    h = harness
    os = h.os
    try:
        _t = str(os.environ.get("GAMA_BRAIN_TOKEN") or "").strip()
        if not _t:
            for _p in ("/etc/memory.token", "/etc/memory.env"):
                try:
                    if _p.endswith(".token"):
                        _t = open(_p, encoding="utf-8").readline().strip()
                    else:
                        for _ln in open(_p, encoding="utf-8"):
                            if _ln.startswith("GAMA_BRAIN_TOKEN="):
                                _t = _ln.split("=", 1)[1].strip().strip("'\"")
                                break
                    if _t:
                        break
                except Exception:
                    continue
        return {"X-GAMA-Brain-Token": _t} if _t else {}
    except Exception:
        return {}

