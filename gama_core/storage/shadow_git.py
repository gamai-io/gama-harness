"""Private, per-workspace shadow git snapshots (BATCH 181).

Stdlib only. Never raises; all public helpers fail open. The user's own
.git directory is never touched: every git command runs with
GIT_DIR=<shadowdir>/.git and GIT_WORK_TREE=<root>.
"""

import hashlib as _hashlib
import os as _os
import re as _re
import shutil as _shutil
import subprocess as _subprocess
import tempfile as _tempfile
import time as _time
import uuid as _uuid

_DEFAULT_MAX_FILES = 20000
_DEFAULT_MAX_MB = 200
_COMMIT_RE = _re.compile(r"^[0-9a-fA-F]{4,64}$")
_SUBJ_RE = _re.compile(r"^snapshot:(\S+) sid:(\S*) label:(.*) ts:([0-9]+(?:\.[0-9]+)?)$")


def _truthy(v):
    return str(v or "").strip().lower() in ("1", "true", "on", "yes")


def enabled(harness=None):
    """Shadow git is opt-in via GAMA_SHADOW_GIT (default off)."""
    try:
        return _truthy(_os.environ.get("GAMA_SHADOW_GIT", ""))
    except Exception:
        return False


def _git_bin():
    try:
        return _shutil.which("git") or ""
    except Exception:
        return ""


def _safe_sid(sid):
    try:
        s = str(sid or "").strip()
        s = _re.sub(r"[^A-Za-z0-9_.-]+", "_", s).strip(".")
        return s[:64] or "default"
    except Exception:
        return "default"


def _shadow_dir_for(harness, root):
    try:
        root_abs = _os.path.abspath(str(root or _os.getcwd()))
        base = ""
        try:
            base = str(getattr(harness, "_REWIND_DIR", "") or "")
        except Exception:
            base = ""
        if not base:
            base = _os.path.join(_os.path.expanduser("~"), ".gamacode")
        h = _hashlib.sha1(root_abs.encode("utf-8", "replace")).hexdigest()[:16]
        d = _os.path.join(base, "shadow", h)
        _os.makedirs(d, mode=0o700, exist_ok=True)
        try:
            _os.chmod(d, 0o700)
        except Exception:
            pass
        try:
            # keep the intermediate shadow dir private too
            _os.chmod(_os.path.dirname(d), 0o700)
        except Exception:
            pass
        return d
    except Exception:
        return ""


def _clean_env():
    env = {}
    try:
        for k, v in _os.environ.items():
            ku = str(k).upper()
            if ku.startswith("GIT_"):
                continue
            env[k] = v
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["LC_ALL"] = "C"
        env.pop("LANGUAGE", None)
    except Exception:
        env = {"GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
    return env


def _exec(args, root, shadowdir, input_bytes=None, timeout=20, extra_env=None, git_dir=True):
    """Low-level subprocess git call. Returns (rc, out_bytes, err_bytes). Never raises."""
    try:
        gb = _git_bin()
        if not gb:
            return (-1, b"", b"git binary not available")
        env = _clean_env()
        if git_dir:
            gd = _os.path.join(str(shadowdir), ".git")
            env["GIT_DIR"] = gd
            env["GIT_WORK_TREE"] = _os.path.abspath(str(root))
        if extra_env:
            for k, v in extra_env.items():
                if v is None:
                    env.pop(k, None)
                else:
                    env[str(k)] = str(v)
        cmd = [gb, "-c", "safe.directory=*", "-c", "core.quotepath=false"] + [str(a) for a in (args or [])]
        p = _subprocess.run(
            cmd,
            input=input_bytes,
            stdout=_subprocess.PIPE,
            stderr=_subprocess.PIPE,
            cwd=_os.path.abspath(str(root)) if _os.path.isdir(str(root)) else None,
            env=env,
            timeout=float(timeout or 20),
            shell=False,
        )
        return (p.returncode, p.stdout or b"", p.stderr or b"")
    except _subprocess.TimeoutExpired:
        return (-2, b"", b"git timeout")
    except Exception as e:
        try:
            return (-1, b"", str(e).encode("utf-8", "replace"))
        except Exception:
            return (-1, b"", b"git error")


def _git(harness, args, root, shadowdir, input=None, timeout=20):
    """Run git against the shadow repo. Returns (rc, out_bytes, err_bytes)."""
    try:
        if isinstance(input, str):
            inp = input.encode("utf-8", "replace")
        elif isinstance(input, (bytes, bytearray)):
            inp = bytes(input)
        else:
            inp = None
        return _exec(args, root, shadowdir, input_bytes=inp, timeout=timeout)
    except Exception as e:
        return (-1, b"", str(e).encode("utf-8", "replace"))


def _dec(b):
    try:
        if isinstance(b, (bytes, bytearray)):
            return bytes(b).decode("utf-8", "replace")
        return str(b or "")
    except Exception:
        return ""


def workspace_root(harness):
    """Best-effort workspace root passed by the harness."""
    try:
        r = getattr(harness, "WORKDIR", None)
        if not r:
            cw = getattr(harness, "_cwd_effective", None)
            if callable(cw):
                try:
                    r = cw()
                except Exception:
                    r = None
        if not r:
            r = _os.getcwd()
        return _os.path.abspath(str(r))
    except Exception:
        try:
            return _os.getcwd()
        except Exception:
            return ""


def ensure_repo(harness, root):
    """Ensure a private non-bare shadow repo exists. Returns shadowdir or ''."""
    try:
        if not _git_bin():
            return ""
        root_abs = _os.path.abspath(str(root or ""))
        if not root_abs or not _os.path.isdir(root_abs):
            return ""
        sd = _shadow_dir_for(harness, root_abs)
        if not sd:
            return ""
        gd = _os.path.join(sd, ".git")
        if not (_os.path.isfile(_os.path.join(gd, "HEAD")) and _os.path.isdir(gd)):
            # init the shadow repo itself (no GIT_DIR env: target dir is explicit)
            rc, _o, _e = _exec(["init", "--quiet", sd], root_abs, sd, timeout=20,
                               extra_env={"GIT_DIR": None, "GIT_WORK_TREE": None}, git_dir=False)
            if rc != 0:
                # maybe partial init exists; try again in place
                if not _os.path.isfile(_os.path.join(gd, "HEAD")):
                    return ""
        if not _os.path.isfile(_os.path.join(gd, "HEAD")):
            return ""
        # best-effort private config (repo-local only)
        try:
            _git(harness, ["config", "user.name", "gama-shadow"], root_abs, sd, timeout=10)
            _git(harness, ["config", "user.email", "gama-shadow@localhost"], root_abs, sd, timeout=10)
            _git(harness, ["config", "core.autocrlf", "false"], root_abs, sd, timeout=10)
        except Exception:
            pass
        return sd
    except Exception:
        return ""


def _max_files():
    try:
        v = int(str(_os.environ.get("GAMA_SHADOW_GIT_MAX_FILES", _DEFAULT_MAX_FILES)).strip())
        return v if v > 0 else _DEFAULT_MAX_FILES
    except Exception:
        return _DEFAULT_MAX_FILES


def _max_mb():
    try:
        v = float(str(_os.environ.get("GAMA_SHADOW_GIT_MAX_MB", _DEFAULT_MAX_MB)).strip())
        return v if v > 0 else float(_DEFAULT_MAX_MB)
    except Exception:
        return float(_DEFAULT_MAX_MB)


def _check_size_cap(root, shadowdir):
    """Return (ok, reason). Stops early as soon as a cap is exceeded."""
    max_files = _max_files()
    max_bytes = int(_max_mb() * 1024 * 1024)
    root_real = _os.path.realpath(root)
    sd_real = _os.path.realpath(shadowdir) if shadowdir else ""
    n = 0
    total = 0
    try:
        for dirpath, dirnames, filenames in _os.walk(root, followlinks=False):
            # never walk .git dirs or our own shadow dir
            pruned = []
            for dn in dirnames:
                if dn == ".git":
                    continue
                full = _os.path.join(dirpath, dn)
                try:
                    if sd_real and _os.path.realpath(full) == sd_real:
                        continue
                except Exception:
                    pass
                pruned.append(dn)
            dirnames[:] = pruned
            for fn in filenames:
                if fn == ".git":
                    continue
                p = _os.path.join(dirpath, fn)
                try:
                    st = _os.lstat(p)
                except Exception:
                    continue
                n += 1
                total += int(getattr(st, "st_size", 0) or 0)
                if n > max_files:
                    return (False, "workspace has >%d files" % max_files)
                if total > max_bytes:
                    return (False, "workspace is >%d MB" % int(_max_mb()))
    except Exception as e:
        return (False, "scan error: %s" % str(e)[:120])
    return (True, "")


def _ref_prefix(sid):
    return "refs/gama/%s/" % _safe_sid(sid)


def _parse_ref_line(harness, root, shadowdir, line, sid_filter=""):
    try:
        parts = line.split("\x01")
        if len(parts) < 4:
            return None
        refname, commit, cdate, subject = parts[0], parts[1], parts[2], parts[3]
        if not refname.startswith("refs/gama/"):
            return None
        rest = refname[len("refs/gama/"):]
        if "/" not in rest:
            return None
        rsid, sid_id = rest.split("/", 1)
        if sid_filter and rsid != sid_filter:
            return None
        m = _SUBJ_RE.match(subject or "")
        snap_id = sid_id
        sid_val = rsid
        label = ""
        ts = 0.0
        if m:
            snap_id = m.group(1) or sid_id
            sid_val = m.group(2)
            label = m.group(3) or ""
            try:
                ts = float(m.group(4))
            except Exception:
                ts = 0.0
        if not ts:
            try:
                ts = float(cdate)
            except Exception:
                ts = 0.0
        tree = ""
        try:
            rc, o, _e = _git(harness, ["rev-parse", "%s^{tree}" % commit], root, shadowdir, timeout=10)
            if rc == 0:
                tree = _dec(o).strip()
        except Exception:
            tree = ""
        return {"ok": True, "id": snap_id, "commit": commit, "tree": tree,
                "root": _os.path.abspath(str(root)), "sid": sid_val, "label": label,
                "ts": ts, "ref": refname}
    except Exception:
        return None


def _list_refs(harness, root, sid=""):
    try:
        sd = ensure_repo(harness, root)
        if not sd:
            return []
        if sid:
            prefix = _ref_prefix(sid)
            sf = _safe_sid(sid)
        else:
            prefix = "refs/gama/"
            sf = ""
        fmt = "--format=%(refname)%01%(objectname)%01%(committerdate:unix)%01%(subject)"
        rc, o, _e = _git(harness, ["for-each-ref", fmt, prefix], root, sd, timeout=20)
        if rc != 0:
            return []
        out = []
        for line in _dec(o).splitlines():
            if not line.strip():
                continue
            rec = _parse_ref_line(harness, root, sd, line, sid_filter=sf)
            if rec and (not sid or rec.get("sid") == _safe_sid(sid) or rec.get("ref", "").startswith(prefix)):
                out.append(rec)
        out.sort(key=lambda x: (float(x.get("ts") or 0), str(x.get("id") or "")), reverse=True)
        return out
    except Exception:
        return []


def list_snapshots(harness, root, sid=""):
    """List shadow snapshots for a workspace/sid, newest first. Never raises."""
    try:
        return _list_refs(harness, root, sid)
    except Exception:
        return []


def latest(harness, root, sid=""):
    """Latest shadow snapshot dict or None. Never raises."""
    try:
        lst = _list_refs(harness, root, sid)
        return lst[0] if lst else None
    except Exception:
        return None


def _exclude_shadow_rel(root, shadowdir):
    try:
        rel = _os.path.relpath(_os.path.realpath(shadowdir), _os.path.realpath(root))
        if rel and not rel.startswith("..") and rel != ".":
            return rel.replace(_os.sep, "/")
    except Exception:
        pass
    return ""


def snapshot(harness, root, sid="", label=""):
    """Take a shadow git snapshot of root. Returns dict; fail-open never raises."""
    try:
        if not _git_bin():
            return {"ok": False, "err": "git binary not available"}
        root_abs = _os.path.abspath(str(root or ""))
        if not root_abs or not _os.path.isdir(root_abs):
            return {"ok": False, "err": "workspace root not found"}
        sd = _shadow_dir_for(harness, root_abs)
        if not sd:
            return {"ok": False, "err": "shadow dir unavailable"}
        ok_cap, reason = _check_size_cap(root_abs, sd)
        if not ok_cap:
            return {"ok": False, "err": reason, "skipped": True}
        sd = ensure_repo(harness, root_abs)
        if not sd:
            return {"ok": False, "err": "shadow repo init failed"}
        # Stage everything respecting .gitignore; exclude the user's .git
        # and our shadow dir if it lives inside the workspace.
        add_args = ["add", "-A", "--", ".", ":(exclude).git"]
        rel_sd = _exclude_shadow_rel(root_abs, sd)
        if rel_sd:
            add_args.append(":(exclude)%s" % rel_sd)
            add_args.append(":(exclude)%s/**" % rel_sd)
        rc, _o, err = _git(harness, add_args, root_abs, sd, timeout=60)
        if rc != 0:
            return {"ok": False, "err": "git add failed: %s" % _dec(err).strip()[:200]}
        rc, o, err = _git(harness, ["write-tree"], root_abs, sd, timeout=30)
        if rc != 0:
            return {"ok": False, "err": "git write-tree failed: %s" % _dec(err).strip()[:200]}
        tree = _dec(o).strip()
        if not tree:
            return {"ok": False, "err": "empty tree"}
        sid_raw = str(sid or "")
        sid_safe = _safe_sid(sid_raw)
        ts = _time.time()
        snap_id = "%s_%s" % (_time.strftime("%Y%m%d_%H%M%S", _time.gmtime(ts)), _uuid.uuid4().hex[:8])
        safe_label = _re.sub(r"[\r\n\t]+", " ", str(label or ""))[:200]
        msg = "snapshot:%s sid:%s label:%s ts:%.3f" % (snap_id, sid_raw.replace("\n", " ").replace("\r", " ")[:80], safe_label, ts)
        prev = latest(harness, root_abs, sid_raw)
        ct_args = ["commit-tree", tree]
        if prev and prev.get("commit") and _COMMIT_RE.match(str(prev.get("commit"))):
            ct_args += ["-p", str(prev.get("commit"))]
        ct_args += ["-m", msg]
        extra = {
            "GIT_AUTHOR_NAME": "gama-shadow",
            "GIT_AUTHOR_EMAIL": "gama-shadow@localhost",
            "GIT_COMMITTER_NAME": "gama-shadow",
            "GIT_COMMITTER_EMAIL": "gama-shadow@localhost",
            "GIT_AUTHOR_DATE": "%d +0000" % int(ts),
            "GIT_COMMITTER_DATE": "%d +0000" % int(ts),
        }
        env = _clean_env()
        env["GIT_DIR"] = _os.path.join(sd, ".git")
        env["GIT_WORK_TREE"] = root_abs
        env.update(extra)
        gb = _git_bin()
        try:
            p = _subprocess.run(
                [gb, "-c", "safe.directory=*", "-c", "core.quotepath=false"] + ct_args,
                stdout=_subprocess.PIPE, stderr=_subprocess.PIPE, cwd=root_abs,
                env=env, timeout=30, shell=False)
            rc, o, err = p.returncode, p.stdout or b"", p.stderr or b""
        except Exception as e:
            rc, o, err = -1, b"", str(e).encode("utf-8", "replace")
        if rc != 0:
            return {"ok": False, "err": "git commit-tree failed: %s" % _dec(err).strip()[:200]}
        commit = _dec(o).strip()
        if not _COMMIT_RE.match(commit or ""):
            return {"ok": False, "err": "bad commit id"}
        ref = "%s%s" % (_ref_prefix(sid_raw), snap_id)
        rc, _o, err = _git(harness, ["update-ref", ref, commit], root_abs, sd, timeout=20)
        if rc != 0:
            return {"ok": False, "err": "git update-ref failed: %s" % _dec(err).strip()[:200]}
        return {"ok": True, "id": snap_id, "commit": commit, "tree": tree,
                "root": root_abs, "sid": sid_raw, "ts": ts, "label": safe_label,
                "ref": ref}
    except Exception as e:
        try:
            return {"ok": False, "err": "snapshot error: %s" % str(e)[:160]}
        except Exception:
            return {"ok": False, "err": "snapshot error"}


def _parse_name_status(text):
    names = []
    try:
        for line in (text or "").splitlines():
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            st = parts[0].strip()
            if st[:1] in ("R", "C") and len(parts) >= 3:
                names.append({"status": st, "path": parts[2], "old_path": parts[1]})
            else:
                names.append({"status": st, "path": parts[1]})
    except Exception:
        pass
    return names


def diff(harness, root, from_commit, to_commit=None):
    """Diff two snapshots (or from_commit vs worktree when to_commit is None)."""
    empty = {"ok": False, "stat": "", "names": []}
    try:
        root_abs = _os.path.abspath(str(root or ""))
        fc = str(from_commit or "").strip()
        if not _COMMIT_RE.match(fc):
            return dict(empty, err="invalid from_commit")
        tc = ""
        if to_commit is not None:
            tc = str(to_commit or "").strip()
            if not _COMMIT_RE.match(tc):
                return dict(empty, err="invalid to_commit")
        sd = ensure_repo(harness, root_abs)
        if not sd:
            return dict(empty, err="shadow repo unavailable")
        if tc:
            rc1, o1, e1 = _git(harness, ["diff", "--stat", fc, tc], root_abs, sd, timeout=30)
            rc2, o2, e2 = _git(harness, ["diff", "--name-status", fc, tc], root_abs, sd, timeout=30)
        else:
            # compare commit snapshot to current worktree using a temp index
            tmp_idx = ""
            try:
                fd, tmp_idx = _tempfile.mkstemp(prefix=".shadow_idx_", dir=sd)
                _os.close(fd)
                try:
                    _os.unlink(tmp_idx)
                except Exception:
                    pass
                rc_r, _or, er = _exec(["read-tree", fc], root_abs, sd,
                                      extra_env={"GIT_INDEX_FILE": tmp_idx}, timeout=20)
                if rc_r != 0:
                    return dict(empty, err="read-tree failed: %s" % _dec(er).strip()[:160])
                rc1, o1, e1 = _exec(["diff", "--stat"], root_abs, sd,
                                    extra_env={"GIT_INDEX_FILE": tmp_idx}, timeout=30)
                rc2, o2, e2 = _exec(["diff", "--name-status"], root_abs, sd,
                                    extra_env={"GIT_INDEX_FILE": tmp_idx}, timeout=30)
            finally:
                try:
                    if tmp_idx and _os.path.exists(tmp_idx):
                        _os.unlink(tmp_idx)
                    if tmp_idx and _os.path.exists(tmp_idx + ".lock"):
                        _os.unlink(tmp_idx + ".lock")
                except Exception:
                    pass
        if rc1 != 0 or rc2 != 0:
            return dict(empty, err="git diff failed: %s" % (_dec(e1) or _dec(e2)).strip()[:180])
        return {"ok": True, "stat": _dec(o1), "names": _parse_name_status(_dec(o2))}
    except Exception as e:
        try:
            return dict(empty, err="diff error: %s" % str(e)[:160])
        except Exception:
            return dict(empty, err="diff error")


def _validate_rel_paths(root, shadowdir, rel_paths):
    """Return (ok, normalized_rel_list, err). Fails closed on any invalid path."""
    try:
        root_abs = _os.path.abspath(str(root or ""))
        root_real = _os.path.realpath(root_abs)
        sd_real = _os.path.realpath(shadowdir) if shadowdir else ""
        if not _os.path.isdir(root_abs):
            return (False, [], "workspace root not found")
        seen = set()
        out = []
        for raw in (rel_paths or []):
            if not isinstance(raw, str) or not raw or "\x00" in raw:
                return (False, [], "invalid path")
            if _os.path.isabs(raw):
                return (False, [], "absolute path not allowed")
            norm = _os.path.normpath(raw)
            if norm in (".", "..") or norm.startswith(".." + _os.sep) or norm == "..":
                return (False, [], "path traversal not allowed")
            parts = norm.replace("\\", "/").split("/")
            if any(p == ".git" for p in parts):
                return (False, [], ".git path not allowed")
            abs_p = _os.path.abspath(_os.path.join(root_abs, norm))
            try:
                if _os.path.commonpath([abs_p, root_abs]) != root_abs:
                    return (False, [], "path outside workspace")
            except Exception:
                return (False, [], "path outside workspace")
            # reject symlink escape through existing parent components
            parent = _os.path.dirname(abs_p)
            probe = parent
            while probe and not _os.path.exists(probe):
                nxt = _os.path.dirname(probe)
                if nxt == probe:
                    break
                probe = nxt
            try:
                real_probe = _os.path.realpath(probe)
                if real_probe != root_real and not real_probe.startswith(root_real.rstrip(_os.sep) + _os.sep):
                    return (False, [], "path escapes workspace via symlink")
            except Exception:
                return (False, [], "path validation error")
            if sd_real:
                try:
                    real_target = _os.path.join(_os.path.realpath(parent), _os.path.basename(abs_p))
                    if real_target == sd_real or real_target.startswith(sd_real + _os.sep):
                        return (False, [], "shadow path not allowed")
                except Exception:
                    pass
            if norm not in seen:
                seen.add(norm)
                out.append(norm)
        return (True, out, "")
    except Exception as e:
        try:
            return (False, [], str(e)[:120])
        except Exception:
            return (False, [], "path validation error")


def restore_paths(harness, root, commit, rel_paths):
    """Restore ONLY rel_paths from commit into the worktree (or delete if absent).

    Validates every path before touching disk. Never raises.
    """
    fail = {"ok": False, "restored": [], "removed": [], "missing": []}
    try:
        root_abs = _os.path.abspath(str(root or ""))
        c = str(commit or "").strip()
        if not _COMMIT_RE.match(c):
            return dict(fail, err="invalid commit")
        if not _git_bin():
            return dict(fail, err="git binary not available")
        sd = _shadow_dir_for(harness, root_abs)
        if not sd:
            return dict(fail, err="shadow dir unavailable")
        gd = _os.path.join(sd, ".git")
        if not _os.path.isfile(_os.path.join(gd, "HEAD")):
            return dict(fail, err="shadow repo unavailable")
        okv, rels, verr = _validate_rel_paths(root_abs, sd, rel_paths)
        if not okv:
            return dict(fail, err=verr)
        if not rels:
            return {"ok": True, "restored": [], "removed": [], "missing": []}
        # Plan phase: resolve every path in the tree and read blobs before writing.
        plan = []
        for rel in rels:
            rel_posix = rel.replace(_os.sep, "/")
            rc, o, err = _git(harness, ["ls-tree", "-z", "-r", c, "--", rel_posix], root_abs, sd, timeout=30)
            if rc != 0:
                return dict(fail, err="ls-tree failed: %s" % _dec(err).strip()[:160])
            found = None
            for entry in (o or b"").split(b"\x00"):
                if not entry:
                    continue
                try:
                    meta, path_b = entry.split(b"\t", 1)
                    mode, typ, sha = meta.decode("ascii", "replace").split(" ", 2)
                    path_s = path_b.decode("utf-8", "surrogateescape")
                except Exception:
                    continue
                if path_s == rel_posix and typ == "blob":
                    found = (mode, sha)
                    break
            abs_p = _os.path.join(root_abs, rel)
            if found is None:
                # not in commit -> delete if present on disk
                if _os.path.isdir(abs_p) and not _os.path.islink(abs_p):
                    return dict(fail, err="target is a directory: %s" % rel)
                plan.append({"rel": rel, "abs": abs_p, "present": False})
            else:
                mode, sha = found
                if mode == "120000":
                    return dict(fail, err="symlink entries not supported: %s" % rel)
                rc2, blob, err2 = _git(harness, ["cat-file", "blob", sha], root_abs, sd, timeout=30)
                if rc2 != 0:
                    return dict(fail, err="cat-file failed: %s" % _dec(err2).strip()[:160])
                if _os.path.isdir(abs_p) and not _os.path.islink(abs_p):
                    return dict(fail, err="target is a directory: %s" % rel)
                plan.append({"rel": rel, "abs": abs_p, "present": True, "data": blob,
                             "mode": 0o755 if mode == "100755" else 0o644})
        # Apply phase
        restored, removed, missing = [], [], []
        for item in plan:
            abs_p = item["abs"]
            if not item["present"]:
                missing.append(item["rel"])
                try:
                    if _os.path.lexists(abs_p):
                        _os.unlink(abs_p)
                        removed.append(abs_p)
                except Exception as e:
                    return {"ok": False, "restored": restored, "removed": removed, "missing": missing,
                            "err": "remove failed: %s" % str(e)[:140]}
                continue
            parent = _os.path.dirname(abs_p)
            tmp = ""
            try:
                _os.makedirs(parent, exist_ok=True)
                # re-check parent realpath after creation (no symlink escape)
                root_real = _os.path.realpath(root_abs)
                parent_real = _os.path.realpath(parent)
                if parent_real != root_real and not parent_real.startswith(root_real.rstrip(_os.sep) + _os.sep):
                    return {"ok": False, "restored": restored, "removed": removed, "missing": missing,
                            "err": "path escapes workspace via symlink"}
                fd, tmp = _tempfile.mkstemp(prefix=".gama_shadow_tmp_", dir=parent)
                with _os.fdopen(fd, "wb") as fh:
                    fh.write(item["data"])
                    try:
                        fh.flush()
                        _os.fsync(fh.fileno())
                    except Exception:
                        pass
                try:
                    _os.chmod(tmp, item["mode"])
                except Exception:
                    pass
                _os.replace(tmp, abs_p)
                tmp = ""
                restored.append(abs_p)
            except Exception as e:
                try:
                    if tmp and _os.path.exists(tmp):
                        _os.unlink(tmp)
                except Exception:
                    pass
                return {"ok": False, "restored": restored, "removed": removed, "missing": missing,
                        "err": "write failed: %s" % str(e)[:140]}
        return {"ok": True, "restored": restored, "removed": removed, "missing": missing}
    except Exception as e:
        try:
            return dict(fail, err="restore error: %s" % str(e)[:160])
        except Exception:
            return dict(fail, err="restore error")
