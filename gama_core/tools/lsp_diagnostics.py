"""Extracted from gama_harness (_lsp_diagnostics) into gama_core.tools.lsp_diagnostics; live harness context resolved at call time."""


def _lsp_diagnostics(harness, args):
    h = harness
    os = h.os
    args = args or {}
    f = str(args.get("file") or args.get("path") or "").strip()
    if not f:
        return {"ok": False, "err": "file ili folder je obavezan"}
    try:
        import gama_lsp_manager as _LM
        if os.path.isdir(os.path.expanduser(f)):
            r = _LM.diagnostics_workspace(f, exts=args.get("exts"),
                                          limit=int(args.get("limit") or 200),
                                          timeout=float(args.get("timeout") or 30))
        else:
            r = _LM.diagnostics(f)
        out = dict(r or {})
        out["ok"] = bool(out.get("ok", True))
        return out
    except Exception as e:
        return {"ok": False, "err": "lsp_diagnostics: %s" % str(e)[:200]}

