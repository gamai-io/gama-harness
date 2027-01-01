"""Extracted from gama_harness (try_fast_vast_models) into gama_core.fastpath.try_fast_vast_models; live harness context resolved at call time."""


def try_fast_vast_models(harness, text):
    h = harness
    _fastpath_off = h._fastpath_off
    _re = h._re
    _vast_state_live = h._vast_state_live
    if _fastpath_off(): return None
    t = str(text or "").lower()
    if _re.search(r"\b(obrisi|obri[\u0161]i|delete|remove|rm|uninstall|stop|restart|shutdown|reboot)\b", t): return None
    if not _re.search(r"\b(vast\w*|nodev2)\b", t): return None
    if not _re.search(r"\b(model\w*|gpu|cpu|vram|ucit\w*|u\u010dit\w*|memorij\w*)\b", t): return None
    st = _vast_state_live()
    lines = []
    for name, title in (("vast","Vast GPU (ebe88a874e2e)"),("nodev2","Vast CPU / nodev2")):
        x = st.get(name) or {}
        lines.append(title + ":")
        lines.append("  GPU: " + str(x.get("gpu") or x.get("err") or "nepoznato"))
        ms = x.get("ollama") or []
        if ms:
            lines.append("  Ollama: " + ", ".join((m.get("name") or "?") + " (" + str(round((m.get("size_vram") or 0)/1e9,1)) + " GB VRAM)" for m in ms))
        else:
            lines.append("  Ollama: nema učitanih modela")
        lines.append("  vLLM: " + (x.get("vllm") or "nema aktivnog vLLM modela"))
        if x.get("err"): lines.append("  greška: " + str(x.get("err")))
    return {"ok": True, "say": "\n".join(lines), "steps": 0, "fastpath": "vast_models", "trajectory": []}

