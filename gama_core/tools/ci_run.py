"""Extracted from gama_harness (_ci_run) into gama_core.tools.ci_run; live harness context resolved at call time."""


def _ci_run(harness, args):
    h = harness
    a = args or {}
    act = str(a.get("action") or "branch").lower()
    try:
        import gama_cirunner as _cr
        rt = bool(a.get("run_tests", True))
        if act == "pr":
            r = _cr.run_pr(a.get("repo") or ".", pr=a.get("pr"),
                           base=a.get("base"), run_tests=rt)
        else:
            r = _cr.run_branch(a.get("repo") or ".",
                               base=str(a.get("base") or "HEAD~1"), run_tests=rt)
        if isinstance(r, dict) and r.get("ok") and a.get("out"):
            try:
                r["report_path"] = _cr.emit(r, str(a.get("out")))
            except Exception as _e:
                r["emit_err"] = str(_e)[:200]
        return r
    except Exception as e:
        return {"ok": False, "err": "ci_run: %s" % str(e)[:200]}

