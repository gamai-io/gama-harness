"""Extracted from gama_harness (_litellm_master_key) into gama_core.llm.litellm_master_key; live harness context resolved at call time."""


def _litellm_master_key(harness):
    """LITELLM_KEY_V1: env LITELLM_MASTER_KEY or master_key from litellm_config.yaml."""
    h = harness
    WORKDIR = h.WORKDIR
    os = h.os
    _k = str(os.environ.get("LITELLM_MASTER_KEY") or "").strip()
    if _k:
        return _k
    try:
        with open(os.path.join(WORKDIR, "litellm_config.yaml"), "r", encoding="utf-8", errors="replace") as _f:
            for _ln in _f:
                _s = _ln.strip()
                if _s.startswith("master_key:"):
                    return _s.split(":", 1)[1].strip().strip('"').strip("'")
    except Exception:
        pass
    return ""

