# -*- coding: utf-8 -*-
"""Safe read-only git info (stdlib only) for the GAMACODE worktree panel."""
import os
import subprocess
import time

_GIT_ENV_DROP = frozenset({
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
    "GIT_PREFIX", "GIT_SHALLOW_FILE", "GIT_GRAFT_FILE", "GIT_CEILING_DIRECTORIES",
    "GIT_DISCOVERY_ACROSS_FILESYSTEM", "GIT_CONFIG", "GIT_CONFIG_COUNT",
})


def _safe_env():
    env = {}
    for k, v in os.environ.items():
        if k in _GIT_ENV_DROP:
            continue
        if k.startswith("GIT_CONFIG_"):
            continue
        env[k] = v
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_ATTR_NOSYSTEM": "1",
        "LC_ALL": "C",
    })
    return env


def _run(repo, args, timeout):
    cmd = ["git", "-C", repo, "-c", "core.hooksPath=/dev/null",
           "-c", "core.fsmonitor=false", "-c", "core.attributesFile=/dev/null",
           "--no-pager"] + list(args)
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                          timeout=timeout, env=_safe_env(), shell=False)


def _check_repo(repo):
    if not isinstance(repo, str) or not repo:
        return None, "invalid repo path"
    if not os.path.isdir(repo):
        return None, "repo path is not a directory"
    return os.path.realpath(repo), None


def _err(r):
    msg = (r.stderr or r.stdout or "").strip().splitlines()
    return (msg[-1] if msg else "git failed")[:200]


def _parse_branch(line):
    b = line[3:].strip() if line.startswith("## ") else line.strip()
    if b.startswith("No commits yet on "):
        return b[len("No commits yet on "):].strip() or "(detached)"
    if b.startswith("HEAD (no branch)"):
        return "(detached)"
    if b.startswith("Initial commit on "):
        return b[len("Initial commit on "):].strip() or "(detached)"
    b = b.split(" [", 1)[0]
    b = b.split("...", 1)[0]
    return b or "(detached)"


def git_status(repo, limit=50, timeout=5):
    t0 = time.time()
    try:
        path, e = _check_repo(repo)
        if e:
            return {"ok": False, "err": e}
        try:
            limit = max(0, int(limit))
        except (TypeError, ValueError):
            limit = 50
        r = _run(path, ["status", "--porcelain=v1", "-z", "-b"], timeout)
        if r.returncode != 0:
            return {"ok": False, "err": _err(r)}
        tokens = (r.stdout or "").split("\0")
        branch, entries = "(detached)", []
        i = 0
        if tokens and tokens[0].startswith("## "):
            branch = _parse_branch(tokens[0])
            i = 1
        while i < len(tokens):
            tok = tokens[i]
            i += 1
            if not tok or len(tok) < 3:
                continue
            if len(tok) < 4:
                # space-only status entry with empty path: ignore
                continue
            status = tok[:2]
            p = tok[3:]
            item = {"status": status, "path": p[:200]}
            if status[0] in "RC" or status[1] in "RC":
                if i < len(tokens):
                    orig = tokens[i]
                    i += 1
                    item["from"] = orig[:200]
            entries.append(item)
        staged = sum(1 for c in entries if c["status"][0] not in " ?")
        unstaged = sum(1 for c in entries if c["status"][1] not in " ?")
        untracked = sum(1 for c in entries if c["status"] == "??")
        head = ""
        elapsed = time.time() - t0
        remaining = max(0.05, float(timeout) - elapsed)
        h = _run(path, ["rev-parse", "--short", "HEAD"], remaining)
        if h.returncode == 0:
            head = (h.stdout or "").strip()
        total = len(entries)
        return {"ok": True, "repo": path, "branch": branch, "head": head,
                "clean": total == 0, "changes": entries[:limit],
                "counts": {"staged": staged, "unstaged": unstaged,
                           "untracked": untracked, "total": total},
                "truncated": total > limit,
                "ms": int((time.time() - t0) * 1000)}
    except subprocess.TimeoutExpired:
        return {"ok": False, "err": "git timed out"}
    except FileNotFoundError:
        return {"ok": False, "err": "git not installed"}
    except Exception as ex:
        return {"ok": False, "err": str(ex)[:200] or "git error"}


def diff_stat(repo, timeout=3):
    try:
        path, e = _check_repo(repo)
        if e:
            return {"ok": False, "err": e}
        r = _run(path, ["diff", "--stat"], timeout)
        if r.returncode != 0:
            return {"ok": False, "err": _err(r)}
        return {"ok": True, "stat": (r.stdout or "")[:3000]}
    except subprocess.TimeoutExpired:
        return {"ok": False, "err": "git timed out"}
    except FileNotFoundError:
        return {"ok": False, "err": "git not installed"}
    except Exception as ex:
        return {"ok": False, "err": str(ex)[:200] or "git error"}
