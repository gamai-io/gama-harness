"""Extracted from gama_harness (gama_memory_context); live harness context resolved at call time."""


def memory_context(harness, text, max_chars=7000):
    """INTERNAL_CONTEXT_V2: internal questions get the RIGHT GAMA memory topics first."""
    h = harness
    _INTERNAL_RE = h._INTERNAL_RE
    _MEM_GAMA_DIR = h._MEM_GAMA_DIR
    _external_profile = h._external_profile
    _folda = h._folda
    _re = h._re
    os = h.os
    if _external_profile():
        return ""
    try:
        q = _folda(str(text or "").lower())
        if not _INTERNAL_RE.search(q):
            return ""
        # GAMAI_LABS_CONTEXT_V1: questions about "gamai lab projekti" read the actual repo.
        if _re.search(r"gamai|lab|labs|projekat|projekt|project|proofgate|immunity|crossnode|polymorph|guard|trust", q):
            _root = "workspace/gamai-labs"
            try:
                _readme = open(os.path.join(_root, "README.md"), encoding="utf-8", errors="replace").read()
                _dirs = []
                for _n in sorted(os.listdir(_root)):
                    if _n.startswith(".") or _n in ("__pycache__",):
                        continue
                    if os.path.isdir(os.path.join(_root, _n)):
                        _dirs.append(_n)
                _labs = ("\n\nPROJEKTI U workspace/gamai-labs (stvarni folderi): " + ", ".join(_dirs) +
                         "\n\nREADME (prvi dio):\n" + _readme[:6000])
                return ("\n\nINTERNO ZNANJE IZ GAMA MEMORIJE (OBAVEZNO koristi ove sekcije; ne izmisljaj):"
                        + _labs)
            except Exception:
                pass
        preferred = []
        if _re.search(r"protean|proetan", q):
            preferred += ["protean-plugin.md", "protean-fitness-nodev2.md", "protean-tamper-2026-10-23.md"]
        if _re.search(r"protokol|protocol|a2a|acp|ag-ui|utcp|x402|mcp", q):
            preferred += ["proto-lab-2026-10-23.md"]
        if _re.search(r"gama8b|gama-8b|model|modelu|lora|gguf", q):
            preferred += ["gama8b-model-v3.md", "gama8b-serving-vast-gpu.md"]
        if _re.search(r"vast|gpu|vllm|ollama", q):
            preferred += ["gama8b-serving-vast-gpu.md", "vast-plugin-service-map.md"]
        out, used, seen = [], 0, set()
        for fn in preferred:
            if fn in seen: continue
            seen.add(fn)
            pth = os.path.join(_MEM_GAMA_DIR, fn)
            try:
                body = open(pth, encoding="utf-8", errors="replace").read()
            except Exception:
                continue
            block = "### %s\n%s" % (fn, body[:2400].strip())
            if used + len(block) <= max_chars:
                out.append(block); used += len(block)
        if not out:
            return ""
        return ("\n\nINTERNO ZNANJE IZ GAMA MEMORIJE (OBAVEZNO koristi ove sekcije za odgovor; ne izmisljaj):\n"
                + "\n\n".join(out))
    except Exception:
        return ""


