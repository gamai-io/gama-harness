#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA GIT NATIVE — git/gh operacije sa allowlistom i dry-run defaultom.

Ne dira gama_harness.py. Koristi se kao biblioteka ili CLI.

Akcije:
  status, diff, log, branch, checkout, commit, push, pr, merge, conflict, gh

Sigurnost (GIT_NATIVE_V1):
  - repo mora biti unutar allowliste (/opt/gama-harness/gama_repos, /tmp/bench_native, /opt/gama-harness)
  - bez --force / -f / --force-with-lease (nikad se ne generisu, a ulaz se odbija)
  - push i pr su DRY-RUN dok se ne posalje confirm=true
  - merge: preflight preko merge-tree (bez diranja worktreea), backup ref, rollback na gresku
  - conflict: samo lista + predlog resolve; NIKAD ne rjesava automatski
  - timeout 30s, bez shell=True, GIT_TERMINAL_PROMPT=0

Python:
  from gama_git_native import run
  r = run("status", repo="/tmp/bench_native/repo")

CLI:
  python3 gama_git_native.py status --repo /tmp/bench_native/repo
  python3 gama_git_native.py commit --repo R --message "poruka" --all
  python3 gama_git_native.py push   --repo R --branch main            # dry-run
  python3 gama_git_native.py push   --repo R --branch main --confirm  # stvarno
  python3 gama_git_native.py merge  --repo R --name feature --confirm
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

ALLOWED_ROOTS = tuple(
    p for p in os.environ.get(
        "GAMA_GIT_ALLOWED",
        "/opt/gama-harness/gama_repos:/tmp/bench_native:/opt/gama-harness",
    ).split(":") if p
)
TMO = int(os.environ.get("GAMA_GIT_TMO", "30"))
MAX_OUT = int(os.environ.get("GAMA_GIT_MAX_OUT", "60000"))
AUDIT = os.environ.get("GAMA_GIT_AUDIT", "/opt/gama-harness/out/git_native_audit.jsonl")
BANNED = ("--force", "--force-with-lease", "--force-if-includes", "-f")
_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/@{}^~+-]{0,199}$")
_REMOTE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
_GH_ALLOW = (
    ("pr", "list"), ("pr", "view"), ("pr", "status"), ("pr", "checks"),
    ("run", "list"), ("run", "view"),
    ("issue", "list"), ("issue", "view"),
    ("repo", "view"), ("auth", "status"),
)


class GitError(Exception):
    """Greska koju akcija vrati kao {ok: false, error}."""


def _now() -> float:
    return time.time()


def _within(path: str, roots=ALLOWED_ROOTS) -> str | None:
    rp = os.path.realpath(path)
    for root in roots:
        rr = os.path.realpath(root)
        if rp == rr or rp.startswith(rr + os.sep):
            return rp
    return None


def _clean(s, limit=MAX_OUT) -> str:
    s = s or ""
    return s if len(s) <= limit else s[:limit] + f"\n...[truncated {len(s) - limit} chars]"


def _check_arg(a: str) -> str:
    if not isinstance(a, str):
        raise GitError("argument nije string")
    if "\x00" in a or "\n" in a or "\r" in a:
        raise GitError("argument sadrzi nedozvoljen znak")
    low = a.strip().lower()
    if low in BANNED or low.startswith("--force"):
        raise GitError(f"zabranjen argument: {a}")
    return a


def _ref(name: str, what: str = "ref") -> str:
    if not isinstance(name, str) or not name or name.startswith("-"):
        raise GitError(f"neispravan {what}: {name!r}")
    if ".." in name or not _REF_RE.match(name):
        raise GitError(f"neispravan {what}: {name!r}")
    return name


def _revsafe(name: str, what: str = "revizija") -> str:
    if not isinstance(name, str) or not name or name.startswith("-"):
        raise GitError(f"neispravan {what}: {name!r}")
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._/@{}^~+-]{0,299}$", name):
        raise GitError(f"neispravan {what}: {name!r}")
    return name


def _remote(name: str) -> str:
    if not isinstance(name, str) or not _REMOTE_RE.match(name):
        raise GitError(f"neispravan remote: {name!r}")
    return name


def _repo_path(repo: str | None) -> tuple[str, str]:
    """Vrati (toplevel, .git putanja). Provjeri allowlist i da je git repo."""
    if not repo:
        raise GitError("repo nije zadan")
    rp = os.path.realpath(os.path.expanduser(repo))
    if not os.path.isdir(rp):
        raise GitError(f"repo ne postoji: {rp}")
    allowed = _within(rp)
    if not allowed:
        raise GitError(
            "repo nije u allowlisti (dozvoljeno: " + ", ".join(ALLOWED_ROOTS) + ")"
        )
    r = _git_raw(rp, ["rev-parse", "--show-toplevel"], tmo=min(TMO, 10))
    if r["rc"] != 0:
        raise GitError(f"nije git repo: {rp}")
    top = os.path.realpath((r["out"] or "").strip())
    if not _within(top):
        raise GitError("toplevel repo-a je izvan allowliste")
    dotgit = os.path.join(top, ".git")
    return top, dotgit


def _env() -> dict:
    e = dict(os.environ)
    e.update({
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ASKPASS": "/bin/false",
        "SSH_ASKPASS": "/bin/false",
        "GIT_PAGER": "cat",
        "PAGER": "cat",
        "LC_ALL": "C",
        "GH_PROMPT_DISABLED": "1",
        "GH_NO_UPDATE_NOTIFIER": "1",
        "NO_COLOR": "1",
    })
    return e


def _run_proc(cmd: list[str], cwd: str, tmo: int = TMO) -> dict:
    t0 = _now()
    try:
        p = subprocess.Popen(
            cmd, cwd=cwd, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, errors="replace", env=_env(),
            start_new_session=True,
        )
    except (OSError, ValueError) as exc:
        return {"ok": False, "rc": 127, "out": "", "err": str(exc),
                "ms": int((_now() - t0) * 1000), "timeout": False, "cmd": cmd}
    try:
        out, err = p.communicate(timeout=tmo)
        timed_out = False
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(os.getpgid(p.pid), signal.SIGKILL)
        except OSError:
            pass
        try:
            out, err = p.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            out, err = "", "timeout"
    ms = int((_now() - t0) * 1000)
    rc = 124 if timed_out else p.returncode
    return {
        "ok": (rc == 0 and not timed_out),
        "rc": rc,
        "out": _clean(out),
        "err": _clean(err),
        "ms": ms,
        "timeout": timed_out,
        "cmd": cmd,
    }


def _git_raw(repo: str, args: list[str], tmo: int = TMO) -> dict:
    for a in args:
        _check_arg(a)
    return _run_proc(["git", "-C", repo] + list(args), repo, tmo)


def _git(repo: str, args: list[str], tmo: int = TMO) -> dict:
    r = _git_raw(repo, args, tmo)
    if r["timeout"]:
        r["error"] = f"git timeout ({tmo}s)"
    elif r["rc"] != 0:
        r["error"] = (r["err"] or r["out"] or f"git rc={r['rc']}").strip()[:1000]
    return r


def _audit(op: str, repo: str, res: dict, **extra) -> None:
    try:
        os.makedirs(os.path.dirname(AUDIT), exist_ok=True)
        row = {
            "ts": round(_now(), 3), "op": op, "repo": repo,
            "ok": bool(res.get("ok")), "rc": res.get("rc"),
            "ms": res.get("ms"), "sha": hashlib.sha256(
                json.dumps(extra, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()[:16],
        }
        row.update({k: v for k, v in extra.items() if k in ("dry_run", "confirm", "branch", "remote")})
        with open(AUDIT, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _fail(msg: str, **kw) -> dict:
    d = {"ok": False, "error": str(msg)}
    d.update(kw)
    return d


def _action(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        t0 = _now()
        try:
            out = fn(*a, **kw)
            if not isinstance(out, dict):
                out = {"ok": True, "result": out}
            out.setdefault("ok", True)
            out.setdefault("action", fn.__name__)
            out.setdefault("ms", int((_now() - t0) * 1000))
            return out
        except GitError as exc:
            return {"ok": False, "action": fn.__name__, "error": str(exc),
                    "ms": int((_now() - t0) * 1000)}
        except subprocess.TimeoutExpired:
            return {"ok": False, "action": fn.__name__, "error": f"timeout ({TMO}s)",
                    "ms": int((_now() - t0) * 1000)}
        except Exception as exc:  # noqa: BLE001 - akcija nikad ne rusi pozivaoca
            return {"ok": False, "action": fn.__name__,
                    "error": f"{type(exc).__name__}: {exc}",
                    "ms": int((_now() - t0) * 1000)}
    return wrapper


def _safe_rel(repo: str, path: str) -> str:
    if not isinstance(path, str) or not path or path.startswith(("-", ":")):
        raise GitError(f"neispravna putanja: {path!r}")
    full = os.path.normpath(os.path.join(repo, path))
    if not (full == repo or full.startswith(repo + os.sep)):
        raise GitError(f"putanja izvan repo-a: {path!r}")
    return os.path.relpath(full, repo)


def _branch_cur(repo: str) -> str:
    r = _git(repo, ["rev-parse", "--abbrev-ref", "HEAD"])
    if r["rc"] != 0:
        raise GitError("ne mogu odrediti granu")
    return (r["out"] or "").strip()


# ---------------------------------------------------------------- actions
@_action
def status(repo: str | None = None) -> dict:
    top, _ = _repo_path(repo)
    r = _git(top, ["status", "--porcelain=v1", "--branch", "--untracked-files=normal"])
    if r["rc"] != 0:
        return _fail(r["error"], rc=r["rc"], repo=top)
    branch = upstream = ""
    ahead = behind = 0
    files, staged, unstaged, untracked, unmerged = [], [], [], [], []
    first = True
    for line in (r["out"] or "").splitlines():
        if first and line.startswith("## "):
            first = False
            head = line[3:].strip()
            m = re.match(r"^(.*?)(?:\.\.\.(\S+))?(?: \[(.*?)\])?$", head)
            if m:
                branch = m.group(1).strip()
                upstream = (m.group(2) or "").strip()
                meta = m.group(3) or ""
                am = re.search(r"ahead (\d+)", meta)
                bm = re.search(r"behind (\d+)", meta)
                ahead = int(am.group(1)) if am else 0
                behind = int(bm.group(1)) if bm else 0
            continue
        first = False
        if len(line) < 3:
            continue
        x, y, path = line[0], line[1], line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        label = "?"
        if x == "?" and y == "?":
            label = "untracked"
            untracked.append(path)
        elif x == "U" or y == "U" or (x, y) in (("A", "A"), ("D", "D")):
            label = "unmerged"
            unmerged.append(path)
        elif x in "MADRC":
            staged.append(path)
            label = {"M": "modified", "A": "added", "D": "deleted",
                     "R": "renamed", "C": "copied"}.get(x, "staged")
        if y in "MD" and label != "untracked":
            unstaged.append(path)
            if label in ("?", "staged"):
                label = "modified"
        files.append({"x": x, "y": y, "path": path, "label": label})
    return {
        "repo": top, "branch": branch, "upstream": upstream,
        "ahead": ahead, "behind": behind,
        "clean": not files,
        "counts": {"staged": len(staged), "unstaged": len(unstaged),
                   "untracked": len(untracked), "unmerged": len(unmerged)},
        "staged": staged, "unstaged": unstaged,
        "untracked": untracked, "unmerged": unmerged, "files": files,
    }


@_action
def diff(repo: str | None = None, staged: bool = False, ref: str | None = None,
         path: str | None = None, stat: bool = False, max_chars: int = 40000) -> dict:
    top, _ = _repo_path(repo)
    base = ["diff", "--no-color"] + (["--cached"] if staged else [])
    if ref:
        base.append(_revsafe(ref))
    ns = _git(top, base + ["--name-status"])
    if ns["rc"] != 0:
        return _fail(ns["error"], repo=top)
    files = []
    for line in (ns["out"] or "").splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            files.append({"status": parts[0], "path": parts[-1]})
    args = base + (["--stat"] if stat else ["--patch"])
    if path:
        args += ["--", _safe_rel(top, path)]
    r = _git(top, args)
    if r["rc"] != 0:
        return _fail(r["error"], repo=top, files=files)
    text = r["out"] or ""
    return {
        "repo": top, "staged": bool(staged), "ref": ref or "HEAD",
        "files": files, "file_count": len(files),
        "patch": text[:max(0, int(max_chars))],
        "truncated": len(text) > int(max_chars),
        "empty": not files,
    }


@_action
def log(repo: str | None = None, limit: int = 10, ref: str | None = None,
        path: str | None = None) -> dict:
    top, _ = _repo_path(repo)
    n = max(1, min(int(limit), 200))
    fmt = "%H%x1f%h%x1f%an%x1f%ae%x1f%aI%x1f%s"
    args = ["log", f"-n{n}", f"--pretty=format:{fmt}", "--date=iso-strict"]
    if ref:
        args.append(_revsafe(ref))
    if path:
        args += ["--", _safe_rel(top, path)]
    r = _git(top, args)
    if r["rc"] != 0:
        return _fail(r["error"], repo=top)
    commits = []
    for line in (r["out"] or "").splitlines():
        p = line.split("\x1f")
        if len(p) >= 6:
            commits.append({"sha": p[0], "short": p[1], "author": p[2],
                            "email": p[3], "date": p[4], "subject": p[5]})
    return {"repo": top, "count": len(commits), "commits": commits}


@_action
def branch(repo: str | None = None, name: str | None = None, create: bool = False,
           delete: bool = False, all: bool = False, start_point: str | None = None,
           confirm: bool = False) -> dict:
    top, _ = _repo_path(repo)
    if not name:
        args = ["branch", "--format=%(refname:short)\x1f%(upstream:short)\x1f%(HEAD)\x1f%(objectname:short)"]
        if all:
            args.append("-a")
        r = _git(top, args)
        if r["rc"] != 0:
            return _fail(r["error"], repo=top)
        rows = []
        for line in (r["out"] or "").splitlines():
            p = line.split("\x1f")
            if len(p) >= 4:
                rows.append({"name": p[0], "upstream": p[1],
                             "current": p[2].strip() == "*", "sha": p[3]})
        return {"repo": top, "branches": rows, "current": _branch_cur(top)}
    nm = _ref(name, "grana")
    if delete:
        if not confirm:
            return _fail("brisanje grane trazi confirm=true", dry_run=True, branch=nm)
        r = _git(top, ["branch", "-d", "--", nm])
        _audit("branch.delete", top, r, branch=nm, confirm=True)
        if r["rc"] != 0:
            return _fail(r["error"], repo=top)
        return {"repo": top, "deleted": nm, "output": (r["out"] or "").strip()}
    if create:
        args = ["branch", "--", nm]
        if start_point:
            args.append(_revsafe(start_point, "start_point"))
        r = _git(top, args)
        _audit("branch.create", top, r, branch=nm)
        if r["rc"] != 0:
            return _fail(r["error"], repo=top)
        return {"repo": top, "created": nm, "start_point": start_point or "HEAD"}
    return _fail("zadaj --create ili --delete ili izostavi ime za listu")


@_action
def checkout(repo: str | None = None, name: str | None = None,
             create: bool = False) -> dict:
    top, _ = _repo_path(repo)
    nm = _ref(name, "grana")
    args = ["checkout", "-b", nm] if create else ["checkout", nm]
    r = _git(top, args)
    _audit("checkout", top, r, branch=nm)
    if r["rc"] != 0:
        return _fail(r["error"], repo=top)
    return {"repo": top, "branch": _branch_cur(top), "created": bool(create)}


@_action
def commit(repo: str | None = None, message: str | None = None, all: bool = False,
           paths: list[str] | None = None) -> dict:
    top, _ = _repo_path(repo)
    msg = (message or "").strip()
    if not msg:
        raise GitError("poruka commita je obavezna")
    if len(msg) > 10000:
        raise GitError("poruka commita je preduga")
    if all and paths:
        raise GitError("koristi ili --all ili --path, ne oboje")
    if all:
        a = _git(top, ["add", "-A"])
        if a["rc"] != 0:
            return _fail(a["error"], repo=top, step="add")
    elif paths:
        rel = [_safe_rel(top, p) for p in paths]
        a = _git(top, ["add", "--"] + rel)
        if a["rc"] != 0:
            return _fail(a["error"], repo=top, step="add")
    staged = _git(top, ["diff", "--cached", "--name-only"])
    files = [x for x in (staged["out"] or "").splitlines() if x]
    if not files:
        return _fail("nista nije staged (radi git add prije commita)", repo=top)
    r = _git(top, ["commit", "-m", msg])
    _audit("commit", top, r, files=len(files))
    if r["rc"] != 0:
        return _fail(r["error"], repo=top, staged=files)
    sha = _git(top, ["rev-parse", "--short", "HEAD"])
    return {"repo": top, "commit": (sha["out"] or "").strip(),
            "files": files, "message": msg.splitlines()[0][:200],
            "output": (r["out"] or "").strip()[:1000]}


@_action
def push(repo: str | None = None, remote: str = "origin", branch: str | None = None,
         set_upstream: bool = False, confirm: bool = False) -> dict:
    top, _ = _repo_path(repo)
    rm = _remote(remote)
    nm = _ref(branch, "grana") if branch else None
    if set_upstream and not nm:
        raise GitError("--set-upstream trazi i --branch")
    dry = not bool(confirm)
    args = ["push"]
    if dry:
        args.append("--dry-run")
    if set_upstream:
        args.append("--set-upstream")
    args.append(rm)
    if nm:
        args.append(nm)
    r = _git(top, args)
    _audit("push", top, r, dry_run=dry, confirm=bool(confirm), remote=rm, branch=nm)
    out = ((r["out"] or "") + "\n" + (r["err"] or "")).strip()
    if r["rc"] != 0:
        return _fail(r["error"], repo=top, dry_run=dry, pushed=False,
                     remote=rm, branch=nm or _branch_cur(top), output=out[:4000])
    return {
        "repo": top, "remote": rm, "branch": nm or _branch_cur(top),
        "dry_run": dry, "pushed": not dry,
        "output": out[:4000],
        "hint": "dry-run; posalji confirm=true za stvarni push" if dry else "push izvrsen",
    }


def gh_available() -> bool:
    return shutil.which("gh") is not None


# --------------------------------------------------------------- gh info
_SECRET_RE = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{20,})\b"
)
_GH_CACHE: dict = {"t": 0.0, "data": None}
GH_CACHE_TTL = float(os.environ.get("GAMA_GH_CACHE_TTL", "60"))


def _redact(s: str) -> str:
    """Ukloni eventualne tokene iz gh izlaza (nikad ne logujemo tajne)."""
    return _SECRET_RE.sub("<redacted>", s or "")


def _gh_bin() -> str:
    return shutil.which("gh") or ""


def gh_version() -> dict:
    """Verzija gh binarija (bez mreze, bez auth)."""
    exe = _gh_bin()
    if not exe:
        return {"available": False, "path": "", "version": ""}
    r = _run_proc([exe, "--version"], os.getcwd(), tmo=min(TMO, 10))
    first = ((r["out"] or "").strip().splitlines() or [""])[0]
    m = re.search(r"gh version ([0-9][^\s]*)", first)
    return {"available": r["rc"] == 0, "path": exe,
            "version": m.group(1) if m else first[:80]}


def gh_auth(force: bool = False) -> dict:
    """Provjeri gh auth status (kesirano). Vraca samo imena hostova/naloga, bez tajni."""
    now = _now()
    cached = _GH_CACHE.get("data")
    if (not force and cached is not None
            and (now - float(_GH_CACHE.get("t") or 0.0)) < GH_CACHE_TTL):
        return dict(cached)
    exe = _gh_bin()
    if not exe:
        data = {"available": False, "authenticated": False, "hosts": [],
                "token_env": sorted(k for k in ("GH_TOKEN", "GITHUB_TOKEN")
                                    if os.environ.get(k)),
                "detail": "gh nije instaliran"}
        _GH_CACHE.update(t=now, data=data)
        return dict(data)
    r = _run_proc([exe, "auth", "status"], os.getcwd(), tmo=min(TMO, 10))
    raw = _redact((r["out"] or "") + "\n" + (r["err"] or "")).strip()
    hosts = []
    for line in raw.splitlines():
        m = re.search(r"Logged in to (\S+) account (\S+)", line)
        if m:
            hosts.append({"host": m.group(1), "account": m.group(2)})
        else:
            m = re.search(r"Logged in to (\S+)", line)
            if m and not any(h["host"] == m.group(1) for h in hosts):
                hosts.append({"host": m.group(1), "account": ""})
    data = {
        "available": True,
        "authenticated": r["rc"] == 0,
        "hosts": hosts,
        "active_account": hosts[0]["account"] if hosts else "",
        "token_env": sorted(k for k in ("GH_TOKEN", "GITHUB_TOKEN")
                            if os.environ.get(k)),
        "detail": raw[:800],
    }
    _GH_CACHE.update(t=now, data=data)
    return dict(data)


def _gh(repo: str, args: list[str], tmo: int = TMO) -> dict:
    for a in args:
        _check_arg(a)
    return _run_proc(["gh"] + list(args), repo, tmo)


def _remote_web(top: str, remote: str = "origin") -> str:
    """https URL remote-a (za fallback compare link kad gh nema/auth nije)."""
    r = _git(top, ["remote", "get-url", remote], tmo=min(TMO, 10))
    url = ((r["out"] or "").strip().splitlines() or [""])[0]
    if not url:
        return ""
    m = re.match(r"^(https?)://([^/]+)/(.+?)(?:\.git)?/?$", url)
    if m:
        return f"{m.group(1)}://{m.group(2)}/{m.group(3)}".rstrip("/")
    m = re.match(r"^ssh://(?:[^@/]+@)?([^:/]+)(?::\d+)?/(.+?)(?:\.git)?/?$", url)
    if m:
        return f"https://{m.group(1)}/{m.group(2)}".rstrip("/")
    if "://" not in url:
        m = re.match(r"^(?:[^@/]+@)?([^:/]+):(.+?)(?:\.git)?/?$", url)
        if m:
            return f"https://{m.group(1)}/{m.group(2)}".rstrip("/")
    return url


def _compare_url(top: str, base: str | None, head: str | None) -> str:
    web = _remote_web(top)
    if not web:
        return ""
    b = base or "main"
    h = head or _branch_cur(top)
    return f"{web}/compare/{b}...{h}?expand=1"


@_action
def pr(repo: str | None = None, title: str | None = None, body: str = "",
       base: str | None = None, head: str | None = None, draft: bool = False,
       confirm: bool = False) -> dict:
    """Otvori PR preko `gh pr create`. DRY-RUN default; confirm=true izvrsava.

    GH_CLI_V1:
      - ako gh postoji -> plan je tacan `gh pr create` argv (+ auth provjera)
      - ako gh ne postoji ili nije autentifikovan -> vraca `compare_url` fallback
      - nikad ne izvrsava bez confirm=true; nikad ne otvara PR u dry-runu
    """
    top, _ = _repo_path(repo)
    t = (title or "").strip()
    if not t:
        raise GitError("naslov PR-a je obavezan")
    if len(t) > 300:
        raise GitError("naslov PR-a je predug")
    if "\x00" in (body or ""):
        raise GitError("body sadrzi nedozvoljen znak")
    ref_base = _ref(base, "base") if base else None
    ref_head = _ref(head, "head") if head else None
    cmd = ["gh", "pr", "create", "--title", t, "--body", body or ""]
    if ref_base:
        cmd += ["--base", ref_base]
    if ref_head:
        cmd += ["--head", ref_head]
    if draft:
        cmd.append("--draft")
    avail = gh_available()
    auth = gh_auth() if avail else {"authenticated": False, "hosts": [],
                                    "detail": "gh nije instaliran"}
    authed = bool(auth.get("authenticated"))
    compare = _compare_url(top, ref_base, ref_head)
    plan = {"tool": "gh", "argv": cmd, "cwd": top,
            "command": shlex.join(cmd), "gh_available": avail,
            "gh_authenticated": authed,
            "gh_hosts": [h.get("host") for h in auth.get("hosts") or []],
            "compare_url": compare}
    if not confirm:
        if avail and authed:
            hint = "dry-run; confirm=true izvrsava gh pr create"
        elif avail:
            hint = ("gh postoji ali nije autentifikovan — pokreni `gh auth login` "
                    "ili postavi GH_TOKEN; fallback: otvori compare_url rucno")
        else:
            hint = ("gh nije instaliran — plan je spremljen, nista nije izvrseno; "
                    "fallback: otvori compare_url rucno")
        return {"repo": top, "dry_run": True, "executed": False, "plan": plan,
                "gh_available": avail, "gh_authenticated": authed,
                "compare_url": compare,
                "via": "gh" if (avail and authed) else "compare_url",
                "hint": hint}
    if not avail:
        return _fail("gh nije instaliran (nema 'gh' u PATH)", repo=top,
                     dry_run=False, executed=False, plan=plan,
                     compare_url=compare)
    if not authed:
        return _fail("gh nije autentifikovan (`gh auth status` nije 0); "
                     "pokreni `gh auth login` ili postavi GH_TOKEN",
                     repo=top, dry_run=False, executed=False, plan=plan,
                     compare_url=compare)
    r = _gh(top, cmd[1:], tmo=TMO)
    _audit("pr.create", top, r, dry_run=False, confirm=True, branch=ref_head or "")
    if r["rc"] != 0:
        return _fail(_redact(r["error"] or (r["err"] or "")), repo=top,
                     executed=True, dry_run=False, plan=plan,
                     compare_url=compare,
                     output=_redact((r["out"] or "") + (r["err"] or ""))[:4000])
    return {"repo": top, "dry_run": False, "executed": True, "via": "gh",
            "url": (r["out"] or "").strip().splitlines()[-1] if r["out"] else "",
            "output": _redact((r["out"] or "").strip())[:2000]}


@_action
def gh(repo: str | None = None, args: list[str] | None = None) -> dict:
    """Read-only gh podkomande (allowlist)."""
    top, _ = _repo_path(repo)
    if not args:
        raise GitError("zadaj gh podkomandu, npr. ['pr','list']")
    # allowlist se provjerava PRIJE dostupnosti binarija (sigurnosni red je bitan)
    key = tuple(str(x)[:64] for x in args[:2])
    if key not in _GH_ALLOW:
        raise GitError("gh podkomanda nije dozvoljena (read-only allowlist): "
                       + " ".join(key))
    if not gh_available():
        return _fail("gh nije instaliran (nema 'gh' u PATH)", repo=top,
                     gh_available=False)
    r = _gh(top, list(args), tmo=TMO)
    if r["rc"] != 0:
        return _fail(r.get("error") or (r["err"] or "") or f"gh rc={r['rc']}",
                     repo=top, rc=r["rc"],
                     output=_redact((r["out"] or "") + (r["err"] or ""))[:4000])
    return {"repo": top, "cmd": "gh " + " ".join(args),
            "output": (r["out"] or "")[:20000]}


@_action
def gh_info(refresh: bool = False) -> dict:
    """GH_CLI_V1: gh verzija + auth status (bez tajni) + fallback info."""
    v = gh_version()
    a = gh_auth(force=bool(refresh))
    return {"ok": True, "gh": v, "auth": a,
            "dry_run_pr": True, "pr_tool": "gh pr create",
            "fallback": "compare_url"}


def _merge_preflight(top: str, br: str) -> dict:
    mt = _git(top, ["merge-tree", "--write-tree", "--name-only", "HEAD", br])
    lines = [x for x in (mt["out"] or "").splitlines()]
    tree = lines[0].strip() if lines else ""
    conflicts = []
    if mt["rc"] == 1:
        for line in lines[1:]:
            if not line.strip():
                break
            conflicts.append(line.strip())
        if not conflicts:
            for line in lines:
                m = re.search(r"CONFLICT \([^)]*\): (?:Merge conflict in|.*?) (.+)$", line)
                if m:
                    conflicts.append(m.group(1).strip())
    return {"tree": tree, "conflicts": conflicts, "rc": mt["rc"],
            "raw": (mt["out"] or "")[:4000], "error": mt.get("error", "")}


@_action
def merge(repo: str | None = None, name: str | None = None, message: str | None = None,
          no_ff: bool = True, confirm: bool = False) -> dict:
    top, dotgit = _repo_path(repo)
    br = _ref(name, "grana")
    cur = _branch_cur(top)
    if cur == br:
        raise GitError("ne mozes merge grane u samu sebe")
    dirty = _git(top, ["status", "--porcelain", "--untracked-files=no"])
    if dirty["rc"] != 0:
        return _fail(dirty["error"], repo=top)
    if (dirty["out"] or "").strip():
        return _fail("radno stablo nije cisto — commit/stash prije merge-a",
                     repo=top, dirty=(dirty["out"] or "").splitlines()[:50])
    pre = _merge_preflight(top, br)
    if pre["conflicts"]:
        return _fail("merge bi proizveo konflikt — nista nije izmijenjeno",
                     repo=top, current=cur, branch=br, conflicts=pre["conflicts"],
                     preflight=pre, dry_run=True,
                     next="rijuci konflikt rucno; vidi action=conflict")
    if pre["rc"] not in (0, 1):
        return _fail(pre["error"] or "merge-tree preflight nije uspio",
                     repo=top, preflight=pre)
    if not confirm:
        return {"repo": top, "current": cur, "branch": br, "dry_run": True,
                "executed": False, "conflicts": [],
                "hint": "preflight cist; confirm=true izvrsava merge (uz backup ref)"}
    ts = int(_now())
    bak = f"refs/gama-backup/merge-{ts}-{os.getpid()}"
    b = _git(top, ["update-ref", bak, "HEAD"])
    if b["rc"] != 0:
        return _fail("ne mogu napraviti backup ref", repo=top, error_detail=b["error"])
    args = ["merge"]
    if no_ff:
        args.append("--no-ff")
    args += ["-m", (message or f"merge {br} into {cur}")[:500], br]
    r = _git(top, args)
    merging = os.path.exists(os.path.join(dotgit, "MERGE_HEAD"))
    if r["rc"] != 0 or merging:
        conflicts = []
        cu = _git(top, ["diff", "--name-only", "--diff-filter=U"])
        if cu["rc"] == 0:
            conflicts = [x for x in (cu["out"] or "").splitlines() if x]
        rolled = False
        rollback_detail = []
        if merging:
            a = _git(top, ["merge", "--abort"])
            rollback_detail.append(("merge --abort", a["rc"]))
            rolled = a["rc"] == 0
        rs = _git(top, ["reset", "--hard", bak])
        rollback_detail.append(("reset --hard backup", rs["rc"]))
        rolled = rolled or rs["rc"] == 0
        _audit("merge.rollback", top, r, branch=br, confirm=True)
        return _fail(r["error"] or "merge nije uspio", repo=top, branch=br,
                     current=cur, conflicts=conflicts, backup_ref=bak,
                     rolled_back=rolled, rollback_detail=rollback_detail,
                     dry_run=False)
    _audit("merge", top, r, branch=br, confirm=True)
    sha = _git(top, ["rev-parse", "--short", "HEAD"])
    return {"repo": top, "current": cur, "merged": br, "commit":
            (sha["out"] or "").strip(), "backup_ref": bak, "dry_run": False,
            "output": (r["out"] or "").strip()[:2000]}


@_action
def conflict(repo: str | None = None) -> dict:
    top, dotgit = _repo_path(repo)
    ns = _git(top, ["diff", "--name-only", "--diff-filter=U"])
    names = [x for x in (ns["out"] or "").splitlines() if x]
    if not names:
        ls = _git(top, ["ls-files", "-u", "--name-only"])
        names = sorted({x for x in (ls["out"] or "").splitlines() if x})
    in_merge = os.path.exists(os.path.join(dotgit, "MERGE_HEAD"))
    if not names:
        return {"repo": top, "conflicts": [], "in_progress": in_merge,
                "message": "nema konflikata" if not in_merge else "merge u toku bez nerijesenih fajlova"}
    items = []
    for name in names:
        full = os.path.normpath(os.path.join(top, name))
        inside = full.startswith(top + os.sep)
        info = {"path": name, "inside_repo": inside, "blocks": 0,
                "binary": False, "ours": "", "theirs": "", "hints": []}
        if inside and os.path.isfile(full):
            try:
                with open(full, "rb") as fh:
                    raw = fh.read(2_000_000)
                info["binary"] = b"\x00" in raw[:8000]
                if not info["binary"]:
                    txt = raw.decode("utf-8", "replace")
                    info["blocks"] = txt.count("\n<<<<<<<") + (1 if txt.startswith("<<<<<<<") else 0)
                    for line in txt.splitlines():
                        if line.startswith("<<<<<<<") and not info["ours"]:
                            info["ours"] = line[7:].strip()[:80]
                        elif line.startswith(">>>>>>>") and not info["theirs"]:
                            info["theirs"] = line[7:].strip()[:80]
            except OSError as exc:
                info["read_error"] = str(exc)
        if info["binary"]:
            info["hints"] = [
                "binarni konflikt: odluci rucno — git checkout --ours -- <fajl> ILI --theirs",
                "zatim: git add -- <fajl> (modul ovo NE radi automatski)",
            ]
        else:
            info["hints"] = [
                f"rucno spoji {info['blocks']} blok(ova) izmedju <<<<<<< ({info['ours'] or 'ours'}) i >>>>>>> ({info['theirs'] or 'theirs'})",
                "ocisti markere, pa: git add -- <fajl>",
                "ako odustajes: git merge --abort",
                "alternativa (svjesna odluka): git checkout --ours|--theirs -- <fajl>",
            ]
        st = _git(top, ["ls-files", "-u", "--", name])
        stages = []
        for line in (st["out"] or "").splitlines():
            p = line.split("\t")
            if len(p) >= 3:
                meta = p[0].split()
                stages.append({"stage": meta[2] if len(meta) > 2 else "",
                               "mode": meta[0] if meta else "", "sha": meta[1] if len(meta) > 1 else "",
                               "path": p[2]})
        info["stages"] = stages
        items.append(info)
    return {
        "repo": top, "in_progress": in_merge, "conflict_count": len(items),
        "conflicts": [x["path"] for x in items], "files": items,
        "resolved_automatically": False,
        "policy": "modul NIKAD ne rjesava konflikte; samo lista i predlaze",
        "next_steps": ["rijuci rucno po fajlu", "git add -- <fajl>",
                       "git merge --continue" if in_merge else "nastavi rucno"],
    }


ACTIONS = {
    "status": status, "diff": diff, "log": log, "branch": branch,
    "checkout": checkout, "commit": commit, "push": push, "pr": pr,
    "merge": merge, "conflict": conflict, "gh": gh, "gh_info": gh_info,
}


def run(action: str, **kwargs) -> dict:
    fn = ACTIONS.get(str(action or "").strip().lower())
    if not fn:
        return {"ok": False, "error": f"nepoznata akcija: {action}",
                "actions": sorted(ACTIONS)}
    return fn(**kwargs)


def health() -> dict:
    v = gh_version()
    a = gh_auth()
    return {"ok": True, "git": shutil.which("git"), "gh": shutil.which("gh"),
            "gh_available": gh_available(), "gh_version": v.get("version"),
            "gh_authenticated": bool(a.get("authenticated")),
            "gh_active_account": a.get("active_account", ""),
            "allowed_roots": list(ALLOWED_ROOTS),
            "timeout_s": TMO, "dry_run_push_pr": True}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="GAMA git/gh native (allowlist, dry-run)")
    ap.add_argument("action", choices=sorted(ACTIONS) + ["health"])
    ap.add_argument("--repo", default=os.getcwd())
    ap.add_argument("--message")
    ap.add_argument("--title")
    ap.add_argument("--body", default="")
    ap.add_argument("--name")
    ap.add_argument("--start-point")
    ap.add_argument("--ref")
    ap.add_argument("--path", action="append", dest="paths")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--branch")
    ap.add_argument("--base")
    ap.add_argument("--head")
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--stat", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--create", action="store_true")
    ap.add_argument("--delete", action="store_true")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--no-ff", dest="no_ff", action="store_true", default=True)
    ap.add_argument("--ff", dest="no_ff", action="store_false")
    ap.add_argument("--confirm", action="store_true")
    ap.add_argument("--set-upstream", dest="set_upstream", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--gh-args", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    if a.action == "health":
        print(json.dumps(health(), ensure_ascii=False, indent=1))
        return 0
    kw = {"repo": a.repo}
    if a.action == "status":
        pass
    elif a.action == "diff":
        kw.update(staged=a.staged, ref=a.ref, stat=a.stat,
                  path=(a.paths[0] if a.paths else None))
    elif a.action == "log":
        kw.update(limit=a.limit, ref=a.ref, path=(a.paths[0] if a.paths else None))
    elif a.action == "branch":
        kw.update(name=a.name, create=a.create, delete=a.delete,
                  start_point=a.start_point, confirm=a.confirm)
    elif a.action == "checkout":
        kw.update(name=a.name, create=a.create)
    elif a.action == "commit":
        kw.update(message=a.message, all=a.all, paths=a.paths)
    elif a.action == "push":
        kw.update(remote=a.remote, branch=a.branch, confirm=a.confirm,
                  set_upstream=a.set_upstream)
    elif a.action == "pr":
        kw.update(title=a.title, body=a.body, base=a.base, head=a.head,
                  draft=a.draft, confirm=a.confirm)
    elif a.action == "merge":
        kw.update(name=a.name, message=a.message, no_ff=a.no_ff, confirm=a.confirm)
    elif a.action == "gh_info":
        kw = {"refresh": a.refresh}
    elif a.action == "gh":
        kw.update(args=a.gh_args or [])
    res = run(a.action, **kw)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
