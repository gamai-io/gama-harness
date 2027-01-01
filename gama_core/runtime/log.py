"""Extracted from gama_harness (log) into gama_core.runtime.log; live harness context resolved at call time."""


def log(harness, msg, level="info"):
    h = harness
    LOG = h.LOG
    os = h.os
    try:
        level = "warning" if str(level).lower() == "warn" else level
        # (grep was reporting "binary file matches").
        _m = str(msg).replace("\x00", "")
        _m = "".join(ch if (ch >= " " or ch in "\t\n") else " " for ch in _m)
        if len(_m) > 6000:
            _m = _m[:6000] + " ...[log skracen]"
        _ext_log = (str(os.environ.get("GAMA_PROFILE", "") or "").strip().lower() in ("external", "")
                    or str(os.environ.get("GAMA_PUBLIC", "0")).strip().lower() in ("1", "true", "on", "yes"))
        if str(os.environ.get("GAMA_VERBOSE_LOG", "0")).strip().lower() in ("1", "true", "on", "yes"):
            _ext_log = False
        if _ext_log and str(level).lower() not in ("warning", "error", "critical"):
            if not (_m.startswith("GAMACODE start") or _m.startswith("GAMACODE ready")):
                return
        if _ext_log and _m.startswith(("PREAGENT_BUDGET_V1", "FTV_NONE", "MODELS_MAP_FALLBACK_V1",
                                       "PROV_FALLBACK_V1", "CASCADE_METRIC_V1")):
            return
        getattr(LOG, level, LOG.info)("%s" % _m)
    except Exception:
        pass

