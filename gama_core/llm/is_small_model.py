"""Extracted from gama_harness (_is_small_model) into gama_core.llm.is_small_model; live harness context resolved at call time."""


def _is_small_model(harness, mid):
    """SMALL_MODEL_MODE_V1: local/small models (1.5b-9b) get a short prompt, fewer tools, fewer steps."""
    h = harness
    _re = h._re
    try:
        m = str(mid or "").lower().strip()
        if not m:
            return False
        _prov = m.split("/", 1)[0]
        if _prov in ("remote1-ollama", "localnode-ollama", "vast-ollama", "nodec-4b", "gama-base7b",
                     "gama-ft-v1", "gama-local-9b", "vllm-local", "vast-local-model", "vast-vlm", "vast-vl"):
            return True
        return bool(_re.search(r"(?:^|[^a-z0-9])(?:0\.[5-9]b|1\.[0-9]b|[1-9]b)\b", m))
    except Exception:
        return False

