"""Extracted from gama_harness (_pr_review) into gama_core.validation.pr_review; live harness context resolved at call time."""


def _pr_review(harness, args):
    h = harness
    a = args or {}
    act = str(a.get("action") or "review").lower()
    try:
        import gama_pr as _pr
        if act == "collect":
            return _pr.collect(a.get("repo") or ".", pr=a.get("pr"), base=a.get("base"))
        if act == "review":
            return _pr.review(a.get("repo") or ".", pr=a.get("pr"), base=a.get("base"),
                              run_tests=bool(a.get("run_tests")))
        if act == "post":
            return _pr.post(a.get("repo") or ".", a.get("pr"), a.get("body") or "",
                            confirm=bool(a.get("confirm")))
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "pr_review: %s" % str(e)[:200]}

