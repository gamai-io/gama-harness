"""Extracted from gama_harness (_nt5_docx_template) into gama_core.tools.nt5_docx_template; live harness context resolved at call time."""


def _nt5_docx_template(harness, args):
    h = harness
    _mcp_bridge = h._mcp_bridge
    _nt5_docx_template_core = h._nt5_docx_template_core
    _nt5_out_path = h._nt5_out_path
    _nt5_sha = h._nt5_sha
    _nt_in_roots = h._nt_in_roots
    def _cache_clear():
        try:
            _mcp_bridge.cache_clear()
        except Exception:
            pass
    return _nt5_docx_template_core(args, _nt5_out_path, _nt_in_roots, _nt5_sha,
                                   cache_clear_fn=_cache_clear)

