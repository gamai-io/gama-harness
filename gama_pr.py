# -*- coding: utf-8 -*-
"""GAMA PR review loop: collect diff, deterministic diagnostics, review markdown, optional post."""
import hashlib
import json
import os
import shutil
import subprocess
import time

GH = shutil.which("gh")

_SAFE_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TERM", "TMPDIR",
             "TEMP", "TMP", "PYTHONIOENCODING", "VIRTUAL_ENV", "SYSTEMROOT")
_DENY_SUB = ("TOKEN", "SECRET", "PASSWORD", "API_KEY", "APIKEY", "CREDENTIAL")


def _safe_env():
    # SECRET_ENV_CLEAN_V1: podprocesi (git/gh/pytest iz PR-a) NE nasljedjuju tajne
    out = {k: os.environ[k] for k in _SAFE_ENV if k in os.environ}
    out.setdefault("PATH", os.defpath)
    out["PYTHONDONTWRITEBYTECODE"] = "1"
    return {k: v for k, v in out.items()
            if not any(d in str(k).upper() for d in _DENY_SUB)}


def _run(argv, cwd, timeout=60, input_text=None):
    try:
        p = subprocess.run(argv, cwd=cwd, env=_safe_env(), input=input_text,
                           stdin=(subprocess.DEVNULL if input_text is None else None),
                           capture_output=True, text=True, timeout=timeout)
        return {"rc": p.returncode, "out": p.stdout or "", "err": p.stderr or "", "argv": argv}
    except subprocess.TimeoutExpired as e:
        return {"rc": -1, "out": (e.stdout or "") if isinstance(e.stdout, str) else "", "err": "timeout", "argv": argv}
    except Exception as e:
        return {"rc": -2, "out": "", "err": str(e), "argv": argv}


def _repo(path):
    try:
        rp = os.path.realpath(str(path or ""))
    except Exception:
        return None
    return rp if os.path.isdir(rp) else None


_DIFF_MAX = 200_000
_DIFF_SUFFIX = "\n... [diff skraćen]"


def _run_retry(argv, cwd, timeout=60):
    # RETRY_TIMEOUT_V1: gh moze transientno isteci (rc -1/-2); samo tada jos jednom
    r = _run(argv, cwd, timeout=timeout)
    if r.get("rc") in (-1, -2):
        time.sleep(0.5)
        r = _run(argv, cwd, timeout=timeout)
    return r


def _cap_diff(text):
    s = str(text or "")
    if len(s) > _DIFF_MAX:
        return s[:_DIFF_MAX] + _DIFF_SUFFIX, True
    return s, False


def _pytest_argv(repo):
    # PYTEST_SANDBOX_V1: opcionalno izolovano pokretanje kroz `gama sandbox offline`
    if (str(os.environ.get("GAMA_PR_SANDBOX", "0")).strip().lower() in ("1", "true", "yes", "on")
            and shutil.which("gama")):
        return ["gama", "sandbox", "offline", "--",
                "python3", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    return ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider"]



def collect(repo, pr=None, base=None):
    rp = _repo(repo)
    if not rp:
        return {"ok": False, "err": "repo ne postoji"}
    if pr:
        if not GH:
            return {"ok": False, "err": "gh nije instaliran"}
        v = _run_retry([GH, "pr", "view", str(pr), "--json",
                        "number,title,url,baseRefName,headRefName,files"], rp, timeout=60)
        if v.get("rc") != 0:
            return {"ok": False, "err": "gh pr view: %s" % (v.get("err") or v.get("out"))[:300]}
        try:
            meta = json.loads(v.get("out") or "{}")
        except Exception:
            meta = {}
        files = []
        for f in (meta.get("files") or []):
            files.append(f.get("path") if isinstance(f, dict) else str(f))
        d = _run_retry([GH, "pr", "diff", str(pr)], rp, timeout=120)
        diff, truncated = _cap_diff(d.get("out") or "")
        return {"ok": d.get("rc") == 0, "repo": rp, "pr": pr,
                "title": meta.get("title") or "", "url": meta.get("url") or "",
                "base": meta.get("baseRefName") or "", "head": meta.get("headRefName") or "",
                "files": [x for x in files if x], "diff": diff,
                "diff_truncated": truncated,
                "err": None if d.get("rc") == 0 else (d.get("err") or "")[:300]}
    base = str(base or "HEAD~1")
    d = _run(["git", "-C", rp, "diff", base + "...HEAD"], rp, timeout=90)
    n = _run(["git", "-C", rp, "diff", "--name-only", base + "...HEAD"], rp, timeout=30)
    files = [x.strip() for x in (n.get("out") or "").splitlines() if x.strip()]
    diff, truncated = _cap_diff(d.get("out") or "")
    return {"ok": d.get("rc") == 0, "repo": rp, "base": base, "files": files,
            "diff": diff, "diff_truncated": truncated,
            "err": None if d.get("rc") == 0 else (d.get("err") or "")[:300]}


def review(repo, pr=None, base=None, run_tests=False, timeout=180):
    c = collect(repo, pr=pr, base=base)
    if not c.get("ok"):
        return c
    diags = []
    try:
        import gama_codeloop as _CL
    except Exception:
        _CL = None
    for f in c.get("files") or []:
        if not str(f).endswith(".py"):
            continue
        p = os.path.join(c["repo"], f)
        if not os.path.isfile(p) or _CL is None:
            continue
        try:
            r = _CL.diagnose(p, timeout=15)
            for e in (r.get("errors") or []):
                diags.append({"file": f, "line": e.get("line"), "code": e.get("code"),
                              "msg": e.get("msg")})
        except Exception:
            continue
    tests = None
    if run_tests:
        t = _run(_pytest_argv(c["repo"]),
                 c["repo"], timeout=max(30, min(300, int(timeout))))
        tests = {"rc": t.get("rc"), "out": (t.get("out") or "")[-3000:],
                 "err": (t.get("err") or "")[-1000:]}
    title = c.get("title") or os.path.basename(c["repo"])
    lines = ["# PR review — %s" % title, ""]
    lines.append("**Fajlova:** %d  **Dijagnostika:** %d" % (len(c.get("files") or []), len(diags)))
    if pr:
        lines.append("**PR:** #%s %s" % (pr, c.get("url") or ""))
    lines.append("")
    lines.append("## Promijenjeni fajlovi")
    for f in (c.get("files") or [])[:40]:
        lines.append("- `%s`" % f)
    if diags:
        lines.append("")
        lines.append("## Dijagnostika")
        for d in diags[:40]:
            lines.append("- `%s:%s` %s %s" % (d.get("file"), d.get("line") or "?",
                                              d.get("code") or "", d.get("msg") or ""))
    if tests is not None:
        lines.append("")
        lines.append("## Testovi")
        lines.append("- rc=%s" % tests.get("rc"))
        tail = (tests.get("out") or "").strip().splitlines()[-8:]
        if tail:
            lines.append("```")
            lines.extend(tail)
            lines.append("```")
    lines.append("")
    lines.append("## Preporuka")
    if diags:
        lines.append("- Popravi dijagnostiku iznad (auto-fix: `codeloop autofix`).")
    if tests is not None and tests.get("rc") not in (0, None):
        lines.append("- Testovi padaju — ne spajati dok ne prođu.")
    if not diags and (tests is None or tests.get("rc") == 0):
        lines.append("- Nema determinističkih nalaza; potrebna je ljudska/LLM provjera logike.")
    return {"ok": True, "markdown": "\n".join(lines), "files": c.get("files") or [],
            "diagnostics": diags, "tests": tests, "pr": pr, "base": c.get("base"),
            "diff": (c.get("diff") or "")[:20000],
            "diff_truncated": c.get("diff_truncated", False)}


_BODY_MAX = 60_000
_BODY_SUFFIX = "\n... [skraceno]"
_MARKER_PREFIX = "<!-- gama-pr-review:"
_MARKER_SUFFIX = " -->"


def _cap_body(text):
    # BODY_CAP_V1: predugi review body se skracuje PRIJE markera (marker ostaje citljiv)
    s = str(text or "")
    if len(s) > _BODY_MAX:
        return s[:_BODY_MAX] + _BODY_SUFFIX, True
    return s, False


def _marker(body):
    h = hashlib.sha256(str(body or "").encode("utf-8")).hexdigest()[:12]
    return _MARKER_PREFIX + h + _MARKER_SUFFIX


def _has_marker(comments, marker):
    for c in comments or []:
        b = (c.get("body") or "") if isinstance(c, dict) else ""
        if marker in str(b):
            return True
    return False


def _existing_comments(repo, pr):
    # DEDUPE_FAIL_OPEN_V1: greska gh view znaci "ne znam" -> salji (bez blokade)
    r = _run([GH, "pr", "view", str(pr), "--json", "comments"], repo, timeout=60)
    if r.get("rc") != 0:
        return None
    try:
        meta = json.loads(r.get("out") or "{}")
    except Exception:
        return None
    comments = meta.get("comments")
    return comments if isinstance(comments, list) else []


def post(repo, pr, body, confirm=False, event="COMMENT"):
    if not confirm or str(os.environ.get("GAMA_PR_POST", "0")).strip().lower() not in ("1", "true", "yes", "on"):
        return {"ok": False, "needs_confirm": True, "dry_run": True,
                "err": "post zahtijeva confirm=true i GAMA_PR_POST=1; nista nije poslano"}
    if not GH:
        return {"ok": False, "err": "gh nije instaliran"}
    rp = _repo(repo)
    if not rp:
        return {"ok": False, "err": "repo ne postoji"}
    if not str(body or "").strip():
        return {"ok": False, "err": "prazan body"}
    capped, truncated = _cap_body(body)
    marker = _marker(capped)
    comments = _existing_comments(rp, pr)
    if comments is not None and _has_marker(comments, marker):
        return {"ok": True, "skipped": True, "reason": "duplicate", "pr": pr,
                "marker": marker}
    payload = capped + "\n\n" + marker
    r = _run([GH, "pr", "review", str(pr), "--comment", "--body-file", "-"],
             rp, timeout=60, input_text=payload)
    return {"ok": r.get("rc") == 0, "rc": r.get("rc"),
            "out": (r.get("out") or "")[-1500:], "err": (r.get("err") or "")[-800:],
            "marker": marker, "body_truncated": truncated}
