"""Extracted from gama_harness (_lsp_warmup) into gama_core.tools.lsp_warmup; live harness context resolved at call time."""


def _lsp_warmup(harness):
    h = harness
    WORKDIR = h.WORKDIR
    _ORIG_EXEC_TOOL = h._ORIG_EXEC_TOOL
    _external_profile = h._external_profile
    log = h.log
    os = h.os
    if _external_profile() and str(os.environ.get("GAMA_LSP_SERENA_WARM", "0")).lower() not in ("1", "true", "on", "yes"):
        return
    import time as _t
    _t.sleep(float(os.environ.get("GAMA_LSP_WARMUP_DELAY") or 8))
    try:
        _d = os.path.join(WORKDIR, "_lsp_warm")
        os.makedirs(_d, exist_ok=True)
        _p = os.path.join(_d, "warm.py")
        with open(_p, "w", encoding="utf-8") as _f:
            _f.write("x = 1\n")
        _ORIG_EXEC_TOOL("lsp_diagnostics", {"file": _p, "timeout": 40})
        try:
            os.remove(_p)
        except Exception:
            pass
        log("LSP_WARMUP_V1: pyright zagrijan", "info") if False else None
    except Exception:
        pass

