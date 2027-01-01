"""Extracted from gama_harness (_model_cheap) into gama_core.llm.model_cheap; live harness context resolved at call time."""


def _model_cheap(harness):
    h = harness
    _model_main = h._model_main
    _provider_list = h._provider_list
    os = h.os
    if str(os.environ.get("GAMA_ALLOW_WEAK", "0")).lower() in ("1", "true", "on", "yes"):
        for p in _provider_list("llm"):
            b = str(p.get("base") or "")
            if any(x in b for x in ("127.0.0.1", "100.109", "11434", "8100", "8070")):
                mm = str(p.get("model") or "")
                if mm:
                    return mm
    return _model_main()

