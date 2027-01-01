"""Extracted from gama_harness (_provider_name_or_base_is_local) into gama_core.llm.provider_name_or_base_is_local; live harness context resolved at call time."""


def _provider_name_or_base_is_local(harness, base, name="", model=""):
    h = harness
    _provider_base_local = h._provider_base_local
    try:
        if _provider_base_local(base):
            return True
    except Exception:
        pass
    _b = str(base or "").lower()
    if any(x in _b for x in ("127.0.0.1", "localhost", "0.0.0.0", "11434", "ollama", "llama.cpp", "llamacpp", "lmstudio")):
        return True
    _nm = (str(name or "") + " " + str(model or "")).lower()
    return any(x in _nm for x in ("ollama", "local-model", "llama.cpp", "llamacpp", "lmstudio", ":latest", "local"))

