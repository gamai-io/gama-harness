"""Extracted from gama_harness (_lsp_warm) into gama_core.tools.lsp_warm; live harness context resolved at call time."""


def _lsp_warm(harness):
    """LSP_WARMUP_V1: sacekaj da serena bude spojena, pa zagrij indeks u pozadini (greske ignorisi)."""
    h = harness
    _lsp_req = h._lsp_req
    _mcp_mgr = h._mcp_mgr
    log = h.log
    time = h.time
    for _i in range(12):
        try:
            if _i:
                time.sleep(5)
            mm = None
            try:
                mm = _mcp_mgr()
            except Exception:
                mm = None
            if not mm or "get_symbols_overview" not in getattr(mm, "tool_map", {}):
                if _i in (0, 5, 11):
                    log("LSP_WARMUP_V1: cekam serena (%d/12)" % (_i + 1))
                continue
            _ok, _d, _ms, _e = _lsp_req("get_symbols_overview",
                                        {"relative_path": "gama_harness.py", "depth": 0, "max_answer_chars": 1500},
                                        timeout=40)
            log("LSP_WARMUP_V1: ok=%s ms=%s %s" % (_ok, _ms, str(_e or "")[:120]))
            if _ok:
                return
        except Exception as _we:
            log("LSP_WARMUP_V1 greska: %s" % str(_we)[:120], "warning")

