"""Extracted from gama_harness (_git_pr) into gama_core.tools.git_pr; live harness context resolved at call time."""


def _git_pr(harness, args):
    h = harness
    args = args or {}
    try:
        import gama_git_native as _GN
        return _GN.pr(repo=args.get("repo"), title=args.get("title"),
                      body=args.get("body") or "", base=args.get("base"),
                      head=args.get("head"), draft=bool(args.get("draft")),
                      confirm=bool(args.get("confirm")))
    except Exception as e:
        return {"ok": False, "err": "git_pr: %s" % str(e)[:200]}

