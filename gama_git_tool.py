"""Extracted from gama_harness (gama_git_tool); live harness context resolved at call time."""


def git_tool(harness, args):
    """GIT_TOOL_V1: safe git (repo allowlist, no force/push/reset hard, 1 command, timeout 20s)."""
    h = harness
    _NT_ROOTS = h._NT_ROOTS
    _GAMAOS_DIR = h._GAMAOS_DIR
    _GAMA_REPOS_DIR = h._GAMA_REPOS_DIR
    _git_default_repo = h._git_default_repo
    _rg2_commit_gate = h._rg2_commit_gate
    _truncate_middle = h._truncate_middle
    os = h.os
    subprocess = h.subprocess
    import shlex as _shlex
    if str(os.environ.get("GAMA_GIT_TOOL", "1")).lower() in ("0", "false", "off", "no"):
        return {"ok": False, "err": "git tool disabled (GAMA_GIT_TOOL=0)"}
    if not isinstance(args, dict):
        args = {}
    action = str(args.get("action") or "status").strip().lower()
    allowed = ("status", "diff", "log", "show", "add", "commit", "branch", "checkout", "restore", "revert", "apply", "stash")
    if action not in allowed:
        return {"ok": False, "err": "unknown action: %s (allowed: %s)" % (action, "|".join(allowed))}
    repo = str(args.get("repo") or _git_default_repo()).strip()
    roots = tuple(dict.fromkeys(tuple(_NT_ROOTS or ()) +
                                (_GAMA_REPOS_DIR, _GAMAOS_DIR, "workspace", "~/.gamacode-bot", "~")))
    try:
        real = os.path.realpath(repo)
        in_allow = any(real == os.path.realpath(_r) or real.startswith(os.path.realpath(_r).rstrip("/") + "/") for _r in roots)
    except Exception as _ge:
        return {"ok": False, "err": "repo: %s" % str(_ge)[:150]}
    if not in_allow:
        return {"ok": False, "err": "repo not in allowlist: %s (allowed: %s)" % (real, ", ".join(roots))}
    if not os.path.isdir(real):
        return {"ok": False, "err": "repo does not exist/not a folder: %s" % real}
    if not os.path.exists(os.path.join(real, ".git")):
        return {"ok": False, "action": action, "repo": real,
                "err": "not a git repo (allowed: %s)" % ", ".join(roots)}
    extra = str(args.get("args") or "").strip()
    try:
        toks = _shlex.split(extra) if extra else []
    except Exception as _se:
        return {"ok": False, "err": "args parse: %s" % str(_se)[:150]}
    low = " ".join(toks).lower()
    bad = [b for b in ("--force", "-f", "push", "--no-verify", "filter-branch") if b in toks]
    if bad:
        return {"ok": False, "err": "zabranjeni argument(i): %s" % ", ".join(bad)}
    for _p in ("reset --hard", "clean -fdx", "clean -fd", "filter-branch", "--no-verify"):
        if _p in low:
            return {"ok": False, "err": "zabranjena sekvenca: %s" % _p}
    path = str(args.get("path") or "").strip()
    msg = str(args.get("message") or "").strip()
    try:
        limit = max(1, min(5000, int(args.get("limit") or 200)))
    except Exception:
        limit = 200
    cmd = ["git", "-C", real]
    if action == "status":
        cmd += ["status"] + toks
    elif action == "diff":
        cmd += ["diff"] + ([path] if path else []) + toks
    elif action == "log":
        cmd += ["log"] + (toks or ["--oneline", "-n", "50"])
    elif action == "show":
        cmd += ["show"] + (toks or ["--stat", "HEAD"])
    elif action == "add":
        if not path and not toks:
            return {"ok": False, "err": "add trazi path ili args"}
        cmd += ["add"] + ([path] if path else []) + toks
    elif action == "commit":
        if not msg:
            return {"ok": False, "err": "commit trazi message"}
        _rgc = _rg2_commit_gate(real)
        if _rgc and _rgc.get("blocked"):
            return {"ok": False, "action": "commit", "repo": real,
                    "err": "review gate: P0 nalazi (enforce) — commit odbijen",
                    "review": _rgc}
        cmd += ["commit", "-m", msg] + toks
    elif action == "branch":
        cmd += ["branch"] + toks
    elif action == "checkout":
        if not toks:
            return {"ok": False, "err": "checkout trazi args (granu/putanju)"}
        cmd += ["checkout"] + toks
    elif action == "restore":
        if not path and not toks:
            return {"ok": False, "err": "restore trazi path ili args"}
        cmd += ["restore"] + ([path] if path else []) + toks
    elif action == "revert":
        if not toks:
            return {"ok": False, "err": "revert trazi args (commit)"}
        if "--no-edit" not in toks:
            toks = toks + ["--no-edit"]
        cmd += ["revert"] + toks
    elif action == "apply":
        if not path and not toks:
            return {"ok": False, "err": "apply trazi path ili args"}
        cmd += ["apply"] + ([path] if path else []) + toks
    elif action == "stash":
        cmd += ["stash"] + (toks or ["list"])
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_EDITOR"] = "true"
    env["GIT_PAGER"] = "cat"
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=20, cwd=real, env=env)
        out = (p.stdout or "") + (("\n" + p.stderr) if p.stderr else "")
        lines = out.splitlines()
        truncated = len(lines) > limit
        if truncated:
            out = "\n".join(lines[:limit]) + "\n... [truncated, %d lines]" % len(lines)
        return {"ok": p.returncode == 0, "action": action, "repo": real,
                "cmd": " ".join(cmd), "rc": p.returncode, "out": _truncate_middle(out, 60000), "truncated": truncated}
    except subprocess.TimeoutExpired:
        return {"ok": False, "err": "timeout 20s", "action": action, "repo": real}
    except Exception as _e:
        return {"ok": False, "err": "git: %s" % str(_e)[:200]}


