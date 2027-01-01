"""Extracted from gama_harness (_crawl4ai_on) into gama_core.integrations.crawl4ai_on; live harness context resolved at call time."""


def _crawl4ai_on(harness):
    h = harness
    os = h.os
    try:
        _on = str(os.environ.get("GAMA_CRAWL4AI", "1")).lower() in ("1", "true", "yes", "on")
        _ins = str(os.environ.get("GAMA_CRAWL4AI_INSECURE", "0")).lower() in ("1", "true", "yes", "on")
        return bool(_on and _ins)
    except Exception:
        return False

