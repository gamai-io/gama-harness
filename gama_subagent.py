#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gama_subagent.py — N isolated subagents in parallel (stdlib only).

Purpose:
  Run N independent subagents in parallel, each in ITS OWN context folder
  (+ optional git-worktree), and return SUMMARY results.

Public API:
  run(tasks, max_workers=6, runner=None, isolated_dir="/tmp/gama_subagents")
      tasks = [{"id": <hashable>, "prompt": <str>}, ...]
      Each task gets its own dir + fresh isolation (thread; default runner
      starts a fresh subprocess). `runner(task, workdir)` is injected.
      Returns a list of [{id, result, ok, ms, dir}].

  worktree(path, name)
      If `path` is a git repo -> create `git worktree` and return its path.
      Otherwise -> create a plain dir and return it.

Features:
  - concurrency via ThreadPoolExecutor
  - per-task timeout (default 120s)
  - max_workers is capped
  - each result is truncated to 4000 characters (RESULT_CAP)

Standalone — imports nothing from GAMA code. Intentionally no external dependencies.
"""

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

__all__ = ["run", "worktree", "RESULT_CAP", "DEFAULT_TIMEOUT"]

RESULT_CAP = 4000          # max znakova po (kondenzovanom) rezultatu
DEFAULT_TIMEOUT = 120


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _safe_name(value):
    """Safe folder/file name from any id."""
    out = []
    for ch in str(value):
        if ch.isalnum() or ch in "-_.":
            out.append(ch)
        else:
            out.append("_")
    name = "".join(out).strip("._")
    return (name or "task")[:80]


def _condense(value):
    """Convert any result to string and truncate to RESULT_CAP."""
    if value is None:
        return ""
    if not isinstance(value, str):
        try:
            value = json.dumps(value, ensure_ascii=False, default=str)
        except Exception:
            value = str(value)
    if len(value) > RESULT_CAP:
        extra = len(value) - RESULT_CAP
        value = value[:RESULT_CAP] + "\n...[truncated %d chars]" % extra
    return value


def _is_git_repo(path):
    try:
        r = subprocess.run(
            ["git", "-C", path, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, timeout=15,
        )
        return r.returncode == 0 and r.stdout.strip() == "true"
    except Exception:
        return False


# ---------------------------------------------------------------------------
# worktree
# ---------------------------------------------------------------------------
def worktree(path, name):
    """
    Create an isolated workspace.

    - If `path` is a git repo: `git worktree add` into a new dir (new branch) and return it.
    - Otherwise: create a plain dir `<path>/<name>` and return it.

    Returns the full path.
    """
    base = os.path.abspath(path)
    safe = _safe_name(name)

    if os.path.isdir(base) and _is_git_repo(base):
        dest = os.path.join(os.path.dirname(base), "gama_wt_" + safe)
        branch = "gama/" + safe + "-" + str(int(time.time()))
        try:
            if os.path.isdir(dest):
                shutil.rmtree(dest, ignore_errors=True)
            subprocess.run(
                ["git", "-C", base, "worktree", "add", "-b", branch, dest],
                capture_output=True, text=True, timeout=60, check=True,
            )
            return dest
        except Exception:
            os.makedirs(dest, exist_ok=True)
            return dest

    if os.path.isfile(base):
        base = os.path.dirname(base)
    dest = os.path.join(base, safe)
    os.makedirs(dest, exist_ok=True)
    return dest


# ---------------------------------------------------------------------------
# default runner — svjez subprocess po zadatku (stub: echo)
# ---------------------------------------------------------------------------
def _default_runner(task, workdir):
    """
    Stub runner: starts a FRESH subprocess in `workdir` and returns its stdout.
    At runtime it can be replaced with a real agent via `runner=`.
    """
    prompt = str(task.get("prompt", ""))
    script = (
        "import os, sys\n"
        "print('echo:' + sys.argv[1])\n"
        "print('cwd:' + os.getcwd())\n"
        "print('pid:' + str(os.getpid()))\n"
    )
    p = subprocess.run(
        [sys.executable, "-c", script, prompt],
        cwd=workdir, capture_output=True, text=True, timeout=DEFAULT_TIMEOUT,
    )
    return (p.stdout or "") + (p.stderr or "")


# ---------------------------------------------------------------------------
# per-task invoke with hard timeout
# ---------------------------------------------------------------------------
def _invoke(runner, task, workdir, timeout):
    """
    Run runner(task, workdir) in an isolated (daemon) thread;
    return (result, err, ok, ms). Thread timeout does not kill the thread but frees
    the worker and the process can exit (daemon=True).
    """
    box = {}
    t0 = time.time()

    def _target():
        try:
            box["res"] = runner(task, workdir)
            box["ok"] = True
        except Exception:
            box["err"] = traceback.format_exc()
            box["ok"] = False

    th = threading.Thread(target=_target, daemon=True)
    th.start()
    th.join(timeout)
    ms = int((time.time() - t0) * 1000)

    if th.is_alive():
        return None, "timeout after %ss" % timeout, False, ms
    if not box.get("ok", False):
        return None, box.get("err", "unknown error"), False, ms
    return box.get("res"), None, True, ms


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
def run(tasks, max_workers=6, runner=None, isolated_dir="/tmp/gama_subagents",
        timeout=DEFAULT_TIMEOUT):
    """
    Run N isolated subagents in parallel.

    Args:
      tasks:        [{"id": <hashable>, "prompt": <str>}, ...]
      max_workers:  max parallel subagents (capped at >=1)
      runner:       runner(task, workdir) -> result (injected).
                    Default: _default_runner (fresh subprocess, echo stub).
      isolated_dir: base dir; each task gets its own subdir.
      timeout:      seconds per task.

    Returns:
      [{"id", "result" (str, <=4000), "ok" (bool), "ms" (int), "dir" (str)}, ...]
    """
    runner = runner or _default_runner
    try:
        max_workers = int(max_workers)
    except Exception:
        max_workers = 6
    max_workers = max(1, max_workers)
    try:
        timeout = float(timeout)
    except Exception:
        timeout = DEFAULT_TIMEOUT

    os.makedirs(isolated_dir, exist_ok=True)

    # 1) pripremi zadatke + njihove izolovane foldere
    prepared = []
    stamp = int(time.time() * 1000)
    used_dirs = set()
    for i, t in enumerate(tasks or []):
        tid = t.get("id", i)
        wd = os.path.join(isolated_dir, _safe_name(tid))
        if wd in used_dirs:
            wd = "%s__%d" % (wd, stamp + i)
        used_dirs.add(wd)
        os.makedirs(wd, exist_ok=True)
        prepared.append((tid, t, wd))

    if not prepared:
        return []

    n = min(max_workers, len(prepared))
    results = {}
    ex = ThreadPoolExecutor(max_workers=n)
    futs = {}
    for tid, t, wd in prepared:
        futs[ex.submit(_invoke, runner, t, wd, timeout)] = (tid, t, wd)

    try:
        for f in as_completed(futs):
            tid, t, wd = futs[f]
            try:
                res, err, ok, ms = f.result()
            except Exception as e:
                res, err, ok, ms = None, "future error: %s" % e, False, -1
            results[tid] = {
                "id": tid,
                "result": _condense(res if ok else ("ERROR: %s" % err)),
                "ok": bool(ok),
                "ms": int(ms),
                "dir": wd,
            }
    finally:
        ex.shutdown(wait=False, cancel_futures=True)

    out = []
    for tid, t, wd in prepared:
        r = results.get(tid) or {"id": tid, "result": "", "ok": False, "dir": wd}
        out.append({
            "id": r["id"],
            "result": r["result"],
            "ok": r["ok"],
            "ms": r.get("ms", 0),
            "dir": r["dir"],
        })
    return out


# ---------------------------------------------------------------------------
# self-test
# ---------------------------------------------------------------------------
def self_test():
    """Stub runner returns 'res-<id>' for 5 tasks; verify dirs + all OK."""
    tasks = [{"id": "t%d" % i, "prompt": "zadatak %d" % i} for i in range(1, 6)]

    def stub(task, workdir):
        assert os.path.isdir(workdir), "nema workdir %r" % workdir
        with open(os.path.join(workdir, "ctx.txt"), "w") as fh:
            fh.write("prompt=%s" % task.get("prompt"))
        time.sleep(0.05)
        return "res-%s" % task["id"]

    import tempfile
    base = tempfile.mkdtemp(prefix="gama_subagent_selftest_")
    try:
        res = run(tasks, max_workers=3, runner=stub, isolated_dir=base)

        assert len(res) == 5, "ocekivano 5 rezultata, dobiveno %d" % len(res)
        ids = [r["id"] for r in res]
        assert ids == ["t1", "t2", "t3", "t4", "t5"], "redoslijed/id: %r" % ids

        dirs = set()
        for r in res:
            assert r["ok"] is True, "%s nije ok: %s" % (r["id"], r["result"])
            assert r["result"] == "res-%s" % r["id"], "pogresan rezultat: %r" % r
            assert r["dir"] and os.path.isdir(r["dir"]), "task bez svog dir-a: %r" % r
            dirs.add(r["dir"])
            assert os.path.isfile(os.path.join(r["dir"], "ctx.txt"))
        assert len(dirs) == 5, "dir-ovi nisu izolovani: %d" % len(dirs)

        print("SELF-TEST OK: %d/%d zadataka, svaki sa svojim dir-om"
              % (sum(1 for r in res if r["ok"]), len(res)))
        for r in res:
            print("  [%s] %-8s %-40s dir=%s"
                  % ("OK" if r["ok"] else "FAIL", r["id"], r["result"], r["dir"]))
        return True
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    ok = self_test()
    sys.exit(0 if ok else 1)
