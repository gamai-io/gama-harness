"""Extracted from gama_harness (gama_model_override_validate); live harness context resolved at call time."""


def model_override_validate(harness, mid):
    """MODEL_OVERRIDE_V1: return a normalized model for per-request override or None
    if the model is not supported. 'auto' = no override (None)."""
    h = harness
    PROVIDERS = h.PROVIDERS
    _TIER_MODEL = h._TIER_MODEL
    _free_model_id = h._free_model_id
    _model_canonical = h._model_canonical
    _models_map = h._models_map
    os = h.os
    resolve_model = h.resolve_model
    m = str(mid or "").strip()
    if not m:
        return None
    ml = m.lower()
    if ml in ("auto", ""):
        return None
    if ml in _TIER_MODEL:
        return m
    if ml in ("deepseek/deepseek-v4-pro", "deepseek/deepseek-pro"):
        return "deepseek/deepseek-v4-pro"
    if ml in ("deepseek-flash", "deepseek-v4-flash", "deepseek-v4-pro", "deepseek-pro",
              "flash", "pro", "gama", "harness", "default", "deepseek/deepseek-v4-pro", "deepseek/deepseek-pro"):
        # MODEL_ALIAS_PRO_FIRST_V1: "pro" aliases must not be collapsed into the default flash model
        if "pro" in ml:
            return "deepseek/deepseek-v4-pro"
        try:
            _dm = str(os.environ.get("GAMA_DEFAULT_MODEL") or "").strip()
            if _dm and resolve_model(_dm):
                return _dm
        except Exception:
            pass
        try:
            _mm = _models_map()
            _dp = _mm.get("deepseek") or {}
            if _dp.get("base"):
                return "deepseek/" + "deepseek-flash"
        except Exception:
            pass
        try:
            _c = _model_canonical()
        except Exception:
            _c = ""
        return _c or "deepseek/deepseek-flash"
    f = _free_model_id(m)
    if f:
        return f
    # MODEL_OVERRIDE_ENV_V1: accept the configured default model id (BYOK / custom deployments)
    try:
        for _em in (os.environ.get("HARNESS_MODEL"), os.environ.get("GAMA_DEFAULT_MODEL")):
            if _em and str(_em).strip().lower() == ml and len(m) <= 120 and not any(c in m for c in "/\\\r\n"):
                return str(_em).strip()
    except Exception:
        pass
    for p in PROVIDERS:
        if str(p.get("model") or "").strip().lower() == ml:
            return m
    if "/" in m:
        prov = m.split("/", 1)[0]
        if (not PROVIDERS) and prov in ("deepseek", "openai", "anthropic", "google"):
            return m  # NO_PROVIDERS_ALLOW_V1
        names = {str(p.get("name") or "") for p in PROVIDERS}
        if prov in names or prov in _models_map():
            return m
        try:
            if resolve_model(m):
                return m
        except Exception:
            pass
    return None


