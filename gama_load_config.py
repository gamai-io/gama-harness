"""Extracted from gama_harness (gama_load_config); live harness context resolved at call time."""


def load_config(harness):
    h = harness
    DATA_DIR = h.DATA_DIR
    DEFAULT_CONFIG = h.DEFAULT_CONFIG
    json = h.json
    log = h.log
    os = h.os
    cfg = dict(DEFAULT_CONFIG)
    path = os.path.join(DATA_DIR, "harness.json")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg.update(data)
        except Exception as e:
            log("harness.json greska: %s" % e, "warning")
    try:
        import gama_secrets as _gs
        _gs.ensure_loaded()
    except Exception:
        pass
    for _k, _envs in (
            ("token", ("GAMA_HARNESS_TOKEN", "GAMA_HC_TOKEN", "HARNESS_TOKEN")),
            ("hc_tok", ("GAMA_HC_TOKEN", "GAMA_HARNESS_TOKEN", "HARNESS_HC_TOKEN")),
            ("token_old", ("GAMA_HARNESS_TOKEN_OLD",)),
            ("bus_secret", ("GAMA_BUS_SECRET",)),
            ("gateway_token", ("GAMACODE_GATEWAY_TOKEN",)),
            ("waha_key", ("GAMA_WAHA_KEY",))):
        for _e in _envs:
            _v = os.environ.get(_e)
            if _v:
                cfg[_k] = _v
                break
    if os.environ.get("GAMA_LLM_KEY") and isinstance(cfg.get("llm"), list) and cfg["llm"]:
        try:
            cfg["llm"][0]["key"] = os.environ["GAMA_LLM_KEY"]
        except Exception:
            pass
    if os.environ.get("GAMA_VISION_KEY"):
        cfg["vision_key"] = os.environ["GAMA_VISION_KEY"]
    if os.environ.get("GAMA_VISION_KEY") and isinstance(cfg.get("vision"), list) and cfg["vision"]:
        try:
            cfg["vision"][0]["key"] = os.environ["GAMA_VISION_KEY"]
        except Exception:
            pass
    env_map = {"llm_base": "HARNESS_LLM_BASE", "llm_key": "HARNESS_LLM_KEY",
               "model": "HARNESS_MODEL", "vision_model": "HARNESS_VISION_MODEL",
               "token": "HARNESS_TOKEN", "hc_host": "HARNESS_HC_HOST",
               "searxng_url": "HARNESS_SEARXNG_URL"}
    for key, env in env_map.items():
        v = os.environ.get(env)
        if v:
            cfg[key] = v
    for key, env in (("port", "HARNESS_PORT"), ("hc_port", "HARNESS_HC_PORT")):
        v = os.environ.get(env)
        if v:
            try:
                cfg[key] = int(v)
            except Exception:
                pass
    return cfg


