"""Extracted from gama_harness (_ci_status) into gama_core.tools.ci_status; live harness context resolved at call time."""


def _ci_status(harness, args):
    """CI_STATUS_V1: gh run list --json (status/conclusion/url)."""
    h = harness
    WORKDIR = h.WORKDIR
    json = h.json
    os = h.os
    a = args or {}
    repo = str(a.get("repo") or "").strip()
    try:
        limit = max(1, min(20, int(a.get("limit") or 5)))
    except Exception:
        limit = 5
    try:
        import shutil as _sh, subprocess as _sp
        if not _sh.which("gh"):
            return {"ok": False, "err": "gh is not installed"}
        cwd = repo if repo else WORKDIR
        if not os.path.isdir(cwd):
            return {"ok": False, "err": "repo does not exist: %s" % cwd[:160]}
        q = _sp.run(["gh", "run", "list", "--limit", str(limit), "--json",
                     "status,conclusion,displayTitle,headBranch,url,createdAt"],
                    cwd=cwd, capture_output=True, text=True, timeout=25)
        if q.returncode != 0:
            return {"ok": False, "err": (q.stderr or q.stdout or "gh greska")[:300]}
        return {"ok": True, "repo": cwd, "runs": json.loads(q.stdout or "[]")}
    except Exception as e:
        return {"ok": False, "err": "ci_status: %s" % str(e)[:200]}

