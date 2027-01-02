# -*- coding: utf-8 -*-
"""Session worktree actions (diff, test, merge, reject) — stdlib only.

All git invocations go through ``_git`` with a sanitized environment, no shell,
bounded outputs and hard timeouts. Public helpers never raise; they return
structured dicts with ``ok`` plus error details on failure.
"""
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time

_OUT_CAP = 200000
_ERR_CAP = 20000
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]{1,80}$")

_GIT_ENV_DROP = frozenset({
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
    "GIT_PREFIX", "GIT_SHALLOW_FILE", "GIT_GRAFT_FILE", "GIT_CEILING_DIRECTORIES",
    "GIT_DISCOVERY_ACROSS_FILESYSTEM", "GIT_CONFIG", "GIT_CONFIG_COUNT",
})


def _git_env():
    env = {}
    for k, v in os.environ.items():
        if k in _GIT_ENV_DROP:
            continue
        if k.startswith("GIT_CONFIG_"):
            continue
        env[k] = v
    env.update({
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_PAGER": "cat",
        "GIT_OPTIONAL_LOCKS": "0",
        "LC_ALL": "C",
    })
    return env


def _cap(text, limit):
    s = str(text or "")
    if len(s) <= limit:
        return s
    return s[:limit]


def _git(args, cwd, timeout=30, extra_env=None):
    """Run git with sanitized env; return (rc, out, err), never raises."""
    try:
        cmd = ["git", "-C", str(cwd), "-c", "core.hooksPath=/dev/null",
               "-c", "core.fsmonitor=false", "--no-pager"] + [str(a) for a in (args or [])]
        env = _git_env()
        if extra_env:
            env.update({str(k): str(v) for k, v in extra_env.items() if v is not None})
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                           timeout=timeout, env=env, shell=False)
        return (r.returncode, _cap(r.stdout, _OUT_CAP), _cap(r.stderr, _ERR_CAP))
    except subprocess.TimeoutExpired:
        return (124, "", "git timed out after %ss" % timeout)
    except FileNotFoundError:
        return (127, "", "git not installed")
    except Exception as ex:
        return (1, "", str(ex)[:300] or "git error")


def _err_text(rc, out, err):
    msg = (err or out or "").strip()
    if not msg:
        return "git failed (rc=%s)" % rc
    return msg[:300]


def _valid_dir_git(path):
    if not isinstance(path, str) or not path.strip():
        return None, "invalid path"
    if not os.path.isdir(path):
        return None, "path is not a directory"
    real = os.path.realpath(path)
    rc, out, err = _git(["rev-parse", "--is-inside-work-tree"], real, timeout=10)
    if rc != 0 or out.strip().lower() != "true":
        return None, "not a git worktree: %s" % real[:160]
    return real, None


def worktree_diff(wt, max_chars=20000):
    """Return stat/diff/files using an isolated temporary index (never mutates wt index)."""
    tmp_idx = None
    try:
        try:
            max_chars = max(1, int(max_chars))
        except (TypeError, ValueError):
            max_chars = 20000
        real, e = _valid_dir_git(wt)
        if e:
            return {"ok": False, "err": e}
        fd, tmp_idx = tempfile.mkstemp(prefix="gama_wt_diff_idx_")
        os.close(fd)
        try:
            os.unlink(tmp_idx)
        except Exception:
            pass
        ex_env = {"GIT_INDEX_FILE": tmp_idx}
        # Seed temp index from HEAD when available so deletions are detected.
        _git(["read-tree", "HEAD"], real, timeout=15, extra_env=ex_env)
        rc, out, err = _git(["add", "-A"], real, timeout=30, extra_env=ex_env)
        if rc != 0:
            return {"ok": False, "err": _err_text(rc, out, err)}
        rc_ns, out_ns, err_ns = _git(["diff", "--cached", "--name-status"], real, timeout=30, extra_env=ex_env)
        if rc_ns != 0:
            return {"ok": False, "err": _err_text(rc_ns, out_ns, err_ns)}
        files = []
        for line in (out_ns or "").splitlines():
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            path = parts[-1].strip()
            if path and path not in files:
                files.append(path[:400])
        rc_st, out_st, err_st = _git(["diff", "--cached", "--stat"], real, timeout=30, extra_env=ex_env)
        stat = (out_st or "")[:8000] if rc_st == 0 else ""
        rc_d, out_d, err_d = _git(["diff", "--cached"], real, timeout=30, extra_env=ex_env)
        if rc_d != 0:
            return {"ok": False, "err": _err_text(rc_d, out_d, err_d)}
        full = out_d or ""
        truncated = len(full) > max_chars
        if truncated:
            diff = full[:max_chars] + "\n... [truncated %d chars]" % (len(full) - max_chars)
        else:
            diff = full
        return {"ok": True, "changed": bool(files), "stat": stat,
                "diff": diff, "files": files, "truncated": bool(truncated)}
    except Exception as ex:
        return {"ok": False, "err": str(ex)[:300] or "diff failed"}
    finally:
        if tmp_idx:
            try:
                if os.path.exists(tmp_idx):
                    os.unlink(tmp_idx)
            except Exception:
                pass


def _parse_test_timeout(timeout):
    raw = timeout
    if raw is None:
        raw = os.environ.get("GAMA_WORKTREE_TEST_TIMEOUT", "120")
    try:
        val = int(float(str(raw).strip()))
    except Exception:
        val = 120
    return max(5, min(600, val))


def worktree_test(wt, cmd=None, timeout=None):
    """Run the worktree test command (explicit, env, or pytest auto-detect)."""
    try:
        to = _parse_test_timeout(timeout)
        if not isinstance(wt, str) or not wt.strip() or not os.path.isdir(wt):
            return {"ok": False, "err": "worktree path is not a directory", "rc": None,
                    "cmd": [], "timeout": False, "ms": 0,
                    "stdout_tail": "", "stderr_tail": ""}
        real = os.path.realpath(wt)
        argv = None
        if cmd is not None:
            if not isinstance(cmd, str):
                return {"ok": False, "err": "cmd must be a string", "rc": None,
                        "cmd": [], "timeout": False, "ms": 0,
                        "stdout_tail": "", "stderr_tail": ""}
            try:
                argv = shlex.split(cmd)
            except ValueError as ex:
                return {"ok": False, "err": "invalid cmd: %s" % str(ex)[:160], "rc": None,
                        "cmd": [], "timeout": False, "ms": 0,
                        "stdout_tail": "", "stderr_tail": ""}
            if not argv:
                return {"ok": False, "err": "empty test command", "rc": None,
                        "cmd": [], "timeout": False, "ms": 0,
                        "stdout_tail": "", "stderr_tail": ""}
        else:
            env_cmd = str(os.environ.get("GAMA_WORKTREE_TEST_CMD") or "").strip()
            if env_cmd:
                try:
                    argv = shlex.split(env_cmd)
                except ValueError as ex:
                    return {"ok": False, "err": "invalid GAMA_WORKTREE_TEST_CMD: %s" % str(ex)[:160],
                            "rc": None, "cmd": [], "timeout": False, "ms": 0,
                            "stdout_tail": "", "stderr_tail": ""}
                if not argv:
                    argv = None
            if not argv:
                markers = ("pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini")
                has_marker = any(os.path.isfile(os.path.join(real, m)) for m in markers)
                has_tests = os.path.isdir(os.path.join(real, "tests"))
                if has_marker or has_tests:
                    argv = [sys.executable, "-m", "pytest", "-q"]
                else:
                    return {"ok": False,
                            "err": "no test command detected (set GAMA_WORKTREE_TEST_CMD or pass cmd)",
                            "rc": None, "cmd": [], "timeout": False, "ms": 0,
                            "stdout_tail": "", "stderr_tail": ""}
        env = dict(os.environ)
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_PAGER"] = "cat"
        env["PYTHONUNBUFFERED"] = "1"
        t0 = time.time()
        timed_out = False
        out, err = "", ""
        try:
            proc = subprocess.Popen(
                argv, cwd=real, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, errors="replace", env=env, shell=False,
                start_new_session=(os.name == "posix"))
            try:
                out, err = proc.communicate(timeout=to)
                rc = proc.returncode
            except subprocess.TimeoutExpired:
                timed_out = True
                rc = 124
                try:
                    if os.name == "posix":
                        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                    else:
                        proc.kill()
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                try:
                    out, err = proc.communicate(timeout=0.5)
                except subprocess.TimeoutExpired:
                    try:
                        if os.name == "posix":
                            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                        else:
                            proc.kill()
                    except Exception:
                        pass
                    try:
                        out, err = proc.communicate(timeout=2)
                    except Exception:
                        out, err = "", ""
                err = ((err or "") + "\ntest timed out after %ss" % to).strip()
            out = out or ""
            err = err or ""
        except FileNotFoundError as ex:
            rc = 127
            out = ""
            err = "command not found: %s" % str(ex)[:200]
        ms = int((time.time() - t0) * 1000)
        return {"ok": (rc == 0 and not timed_out), "rc": rc, "cmd": argv,
                "timeout": bool(timed_out), "ms": ms,
                "stdout_tail": str(out)[-4000:], "stderr_tail": str(err)[-2000:]}
    except Exception as ex:
        return {"ok": False, "err": str(ex)[:300] or "test failed", "rc": None,
                "cmd": [], "timeout": False, "ms": 0,
                "stdout_tail": "", "stderr_tail": ""}


def _valid_branch(branch):
    if not isinstance(branch, str) or not branch:
        return False
    if not _BRANCH_RE.match(branch):
        return False
    if ".." in branch or branch.startswith("-") or branch.startswith("/") or branch.endswith("/"):
        return False
    return True


def _cleanup_worktree(repo, wt, branch):
    """Remove worktree + prune + delete branch; return cleaned bool."""
    cleaned = False
    try:
        rc, out, err = _git(["worktree", "remove", "--force", wt], repo, timeout=60)
        if rc != 0:
            try:
                _git(["worktree", "prune"], repo, timeout=30)
            except Exception:
                pass
        try:
            if not os.path.exists(wt):
                cleaned = True
            elif rc == 0:
                cleaned = True
        except Exception:
            cleaned = rc == 0
        if branch:
            try:
                _git(["branch", "-D", branch], repo, timeout=30)
            except Exception:
                pass
    except Exception:
        pass
    return bool(cleaned)


def worktree_merge(repo, wt, branch, message=None, cleanup=False):
    """Commit pending wt changes and merge branch into repo (--no-ff)."""
    try:
        if not _valid_branch(branch):
            return {"ok": False, "conflict": False, "dirty": False,
                    "err": "invalid branch name", "cleaned": False}
        rrepo, er = _valid_dir_git(repo)
        if er:
            return {"ok": False, "conflict": False, "dirty": False,
                    "err": "repo: %s" % er, "cleaned": False}
        rwt, ew = _valid_dir_git(wt)
        if ew:
            return {"ok": False, "conflict": False, "dirty": False,
                    "err": "worktree: %s" % ew, "cleaned": False}
        msg = str(message).strip() if message is not None else ""
        if not msg:
            msg = "merge worktree branch %s" % branch
        msg = msg[:500]
        rc, out, err = _git(["status", "--porcelain"], rrepo, timeout=30)
        if rc != 0:
            return {"ok": False, "conflict": False, "dirty": False,
                    "err": _err_text(rc, out, err), "cleaned": False}
        if (out or "").strip():
            return {"ok": False, "conflict": False, "dirty": True,
                    "err": "repo has uncommitted changes", "cleaned": False}
        rc, out, err = _git(["rev-parse", "--verify", "refs/heads/%s" % branch], rrepo, timeout=15)
        if rc != 0:
            return {"ok": False, "conflict": False, "dirty": False,
                    "err": "branch not found: %s" % branch[:80], "cleaned": False}
        # stage + commit pending changes in worktree
        rc, out, err = _git(["add", "-A"], rwt, timeout=30)
        if rc != 0:
            return {"ok": False, "conflict": False, "dirty": False,
                    "err": _err_text(rc, out, err), "cleaned": False}
        rc_q, out_q, err_q = _git(["diff", "--cached", "--quiet"], rwt, timeout=30)
        if rc_q not in (0, 1):
            return {"ok": False, "conflict": False, "dirty": False,
                    "err": _err_text(rc_q, out_q, err_q), "cleaned": False}
        if rc_q == 1:
            rc_c, out_c, err_c = _git(
                ["-c", "user.name=gama", "-c", "user.email=gama@localhost",
                 "commit", "-m", msg], rwt, timeout=60)
            if rc_c != 0:
                return {"ok": False, "conflict": False, "dirty": False,
                        "err": _err_text(rc_c, out_c, err_c), "cleaned": False}
        rc_cnt, out_cnt, err_cnt = _git(
            ["rev-list", "--count", branch, "--not", "HEAD"], rrepo, timeout=30)
        if rc_cnt != 0:
            return {"ok": False, "conflict": False, "dirty": False,
                    "err": _err_text(rc_cnt, out_cnt, err_cnt), "cleaned": False}
        try:
            ahead = int((out_cnt or "0").strip().splitlines()[-1])
        except Exception:
            ahead = 0
        if ahead <= 0:
            return {"ok": True, "merged": False, "changed": False,
                    "note": "nothing to merge", "branch": branch, "cleaned": False}
        rc_m, out_m, err_m = _git(
            ["-c", "user.name=gama", "-c", "user.email=gama@localhost",
             "merge", "--no-ff", branch, "-m", msg], rrepo, timeout=120)
        if rc_m != 0:
            files = []
            rc_u, out_u, _err_u = _git(
                ["diff", "--name-only", "--diff-filter=U"], rrepo, timeout=15)
            if rc_u == 0:
                files = [ln.strip()[:400] for ln in (out_u or "").splitlines() if ln.strip()]
            try:
                _git(["merge", "--abort"], rrepo, timeout=30)
            except Exception:
                pass
            return {"ok": False, "conflict": bool(files), "dirty": False,
                    "err": _err_text(rc_m, out_m, err_m), "files": files,
                    "cleaned": False}
        rc_h, out_h, _err_h = _git(["rev-parse", "--short", "HEAD"], rrepo, timeout=15)
        commit = (out_h or "").strip()[:40] if rc_h == 0 else ""
        cleaned = False
        if cleanup:
            cleaned = _cleanup_worktree(rrepo, rwt, branch)
        return {"ok": True, "merged": True, "changed": True, "commit": commit,
                "branch": branch, "message": msg, "cleaned": bool(cleaned)}
    except Exception as ex:
        return {"ok": False, "conflict": False, "dirty": False,
                "err": str(ex)[:300] or "merge failed", "cleaned": False}


def worktree_reject(repo, wt, branch):
    """Best-effort remove worktree and delete branch; fail-open."""
    removed = str(wt or "")
    try:
        if isinstance(wt, str) and wt.strip():
            try:
                removed = os.path.realpath(wt)
            except Exception:
                removed = wt
        repo_ok = isinstance(repo, str) and repo.strip() and os.path.isdir(repo)
        wt_ok = isinstance(wt, str) and wt.strip() and os.path.isdir(wt)
        err = None
        if repo_ok and wt_ok:
            rc, out, e = _git(["worktree", "remove", "--force", removed], os.path.realpath(repo), timeout=60)
            if rc != 0:
                try:
                    _git(["worktree", "prune"], os.path.realpath(repo), timeout=30)
                except Exception:
                    pass
                if os.path.exists(removed):
                    err = _err_text(rc, out, e)
        elif not repo_ok:
            err = "repo missing"
        branch_deleted = False
        if repo_ok and isinstance(branch, str) and branch and not branch.startswith("-"):
            rc_b, _ob, _eb = _git(["branch", "-D", branch], os.path.realpath(repo), timeout=30)
            branch_deleted = (rc_b == 0)
        ok = not os.path.exists(removed) if (isinstance(wt, str) and wt.strip()) else False
        if repo_ok and not wt_ok:
            ok = True
        res = {"ok": bool(ok), "removed": removed, "branch_deleted": bool(branch_deleted)}
        if err:
            res["err"] = err[:300]
        return res
    except Exception as ex:
        return {"ok": False, "removed": removed, "branch_deleted": False,
                "err": str(ex)[:300] or "reject failed"}
