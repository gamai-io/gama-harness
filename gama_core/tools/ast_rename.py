"""Extracted from gama_harness (_ast_rename) into gama_core.tools.ast_rename; live harness context resolved at call time."""


def _ast_rename(harness, args):
    h = harness
    a = args or {}
    try:
        import gama_ast as _as
        return _as.rename_symbol(str(a.get("target") or ""), str(a.get("old") or ""),
                                 str(a.get("new") or ""),
                                 dry_run=not bool(a.get("apply")))
    except Exception as e:
        return {"ok": False, "err": "ast_rename: %s" % str(e)[:200]}

