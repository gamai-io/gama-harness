"""Extracted from gama_harness (_git_push) into gama_core.tools.git_push; live harness context resolved at call time."""


def _git_push(harness, args):
    h = harness
    args = args or {}
    try:
        import gama_git_native as _GN
        return _GN.push(repo=args.get("repo"), remote=args.get("remote") or "origin",
                        branch=args.get("branch"), set_upstream=bool(args.get("set_upstream")),
                        confirm=bool(args.get("confirm")))
    except Exception as e:
        return {"ok": False, "err": "git_push: %s" % str(e)[:200]}

