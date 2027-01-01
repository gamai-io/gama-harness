"""Extracted from gama_harness (_review_diff) into gama_core.validation.review_diff; live harness context resolved at call time."""


def _review_diff(harness, args):
    h = harness
    a = args or {}
    try:
        import gama_coding as _gc
        return _gc.review_diff(str(a.get("repo") or ""), str(a.get("base") or "HEAD~1"))
    except Exception as e:
        return {"ok": False, "err": "review_diff: %s" % str(e)[:200]}

