"""Extracted from gama_harness (list_models) into gama_core.llm.list_models; live harness context resolved at call time."""


def list_models(harness):
    h = harness
    WORKDIR = h.WORKDIR
    _models_map = h._models_map
    os = h.os
    mm=_models_map()
    ids=[]
    try:
        for line in open(os.path.join(WORKDIR,"models_cache.txt"),encoding="utf-8"):
            line=line.strip()
            if line and "/" in line:
                ids.append(line)
    except Exception:
        pass
    models=[]
    # i postojeci vLLM put :11436. Uvijek vidljivi u /models i bench-u (--model ollama/gama-ft).
    for _ft in ("ollama/gama-ft", "gama-ft-v1/gama-ft-v1"):
        if _ft not in ids:
            ids.append(_ft)
    for mid in ids:
        prov=mid.split("/",1)[0]
        models.append({"id":mid,"provider":prov,"ok":prov in mm})
    presets=[{"id":"default","label":"● Default (DeepSeek Flash)"},{"id":"low","label":"⚡ Low (Gemini Lite)"},{"id":"max","label":"✦ Max (Gemini 3.8)"}]
    return {"ok":True,"count":len(models),"presets":presets,"models":models}

