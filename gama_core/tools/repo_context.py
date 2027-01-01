"""Extracted from gama_harness (_repo_context) into gama_core.tools.repo_context; live harness context resolved at call time."""


def _repo_context(harness, args):
    h = harness
    a = args or {}
    try:
        import gama_repoctx as _rc
        ctx = _rc.build_context(str(a.get("repo") or "."),
                                max_files=int(a.get("max_files") or 200))
        if a.get("markdown"):
            ctx = dict(ctx)
            ctx["markdown"] = _rc.to_markdown(ctx)
        return ctx
    except Exception as e:
        return {"ok": False, "err": "repo_context: %s" % str(e)[:200]}

