# -*- coding: utf-8 -*-
"""GAMA coding tools: fix_until_green, review_diff, run_tests (no network)."""
from __future__ import annotations

import hashlib
import os
import re
import shlex
import subprocess
import tempfile
import time
from typing import Any

_ALLOWED_ROOTS = ("/tmp", "/root", "/opt", "/home")
_HUNKS_ROOTS = ("/tmp", "/opt/gama-harness/gama_repos", "/opt/gama-harness")
_SHELL_BAD = (";", "|", "&", ">", "<", "`", "$(", "\n", "\r")
_SECRET_PATTERNS = (
    ("secret_key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("github_token", re.compile(r"\bghp_[A-Za-z0-9]{20,}")),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("password", re.compile(r"(?i)\bpassword\s*=\s*['\"][^'\"]{3,}['\"]")),
)
_FAIL_RE = re.compile(
    r"^(?:FAILED|ERROR)\s+(\S+?)(?:::(.+?))?(?:\s+-\s+(.*))?$", re.MULTILINE
)
_HUNK_NEW_RE = re.compile(r"^@@[^+]*\+(\d+)")
_DIFF_FILE_RE = re.compile(r"^\+\+\+\s+(?:b/)?(\S+)")
_TEST_NAME_RE = re.compile(r"(^test_.*\.py$)|(.*_test\.py$)")


def _guard_repo(repo: str) -> str:
    raw = str(repo or "").strip()
    if not raw:
        raise PermissionError("prazna putanja repoa")
    rp = os.path.realpath(os.path.expanduser(raw))
    if not os.path.isdir(rp):
        raise PermissionError("repo nije direktorij: %s" % rp[:200])
    for root in _ALLOWED_ROOTS:
        rr = os.path.realpath(root)
        if rp == rr or rp.startswith(rr.rstrip("/") + "/"):
            return rp
    raise PermissionError("repo van dozvoljenih korijena (/tmp,/root,/opt,/home)")


def _inside(path: str, root: str) -> bool:
    p = os.path.realpath(path)
    r = os.path.realpath(root)
    return p == r or p.startswith(r.rstrip("/") + "/")


def _auto_cmd(repo: str) -> list[str]:
    names = set(os.listdir(repo)) if os.path.isdir(repo) else set()
    if names & {"pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini"}:
        return ["python3", "-m", "pytest", "-q"]
    if "package.json" in names:
        return ["npm", "test", "--silent"]
    if "go.mod" in names:
        return ["go", "test", "./..."]
    if "Cargo.toml" in names:
        return ["cargo", "test", "--quiet"]
    return ["python3", "-m", "pytest", "-q"]


def _parse_cmd(cmd, repo: str) -> list[str]:
    if cmd is None or cmd == "":
        argv = _auto_cmd(repo)
    elif isinstance(cmd, (list, tuple)):
        argv = [str(x) for x in cmd]
    else:
        text = str(cmd)
        if any(tok in text for tok in _SHELL_BAD):
            raise PermissionError("shell operatori nisu dozvoljeni u test_cmd")
        argv = shlex.split(text)
    if not argv:
        raise PermissionError("prazna test komanda")
    exe = os.path.basename(argv[0])
    if exe in ("python3", "python"):
        if len(argv) < 3 or argv[1] != "-m" or argv[2] != "pytest":
            raise PermissionError("python smije samo: python3 -m pytest")
        if any(a == "-c" for a in argv):
            raise PermissionError("-c nije dozvoljen")
    elif exe == "pytest":
        pass
    elif exe == "npm":
        if len(argv) < 2 or argv[1] != "test":
            raise PermissionError("npm smije samo: npm test")
    elif exe == "go":
        if len(argv) < 2 or argv[1] != "test":
            raise PermissionError("go smije samo: go test")
    elif exe == "cargo":
        if len(argv) < 2 or argv[1] != "test":
            raise PermissionError("cargo smije samo: cargo test")
    else:
        raise PermissionError("komanda nije u allowlisti: %s" % exe)
    return argv


def _env() -> dict[str, str]:
    keep = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "USER", "VIRTUAL_ENV")
    env = {k: v for k, v in os.environ.items() if k in keep or k.startswith("PYTHON")}
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    return env


def run_tests(repo: str, cmd=None, timeout: int = 300) -> dict[str, Any]:
    t0 = time.time()
    try:
        root = _guard_repo(repo)
        argv = _parse_cmd(cmd, root)
        tmo = max(5, min(int(timeout or 300), 1800))
        proc = subprocess.run(
            argv, cwd=root, capture_output=True, text=True, timeout=tmo,
            shell=False, check=False, env=_env(),
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        failures = _parse_failures(out)
        if proc.returncode != 0 and not failures:
            tail = [ln.strip() for ln in out.splitlines() if ln.strip()]
            failures = [{"file": "", "test": "", "msg": (tail[-1] if tail else "rc=%d" % proc.returncode)[:500]}]
        return {
            "ok": proc.returncode == 0,
            "rc": proc.returncode,
            "out": out[-20000:],
            "ms": int((time.time() - t0) * 1000),
            "cmd": argv,
            "failures": failures,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "rc": -9, "out": "", "ms": int((time.time() - t0) * 1000),
                "failures": [{"file": "", "test": "", "msg": "timeout"}], "err": "timeout"}
    except PermissionError as exc:
        return {"ok": False, "rc": 403, "out": "", "ms": int((time.time() - t0) * 1000),
                "failures": [], "err": str(exc)[:300]}
    except Exception as exc:
        return {"ok": False, "rc": -1, "out": "", "ms": int((time.time() - t0) * 1000),
                "failures": [], "err": str(exc)[:300]}


def _parse_failures(out: str) -> list[dict[str, str]]:
    seen = set()
    res = []
    for m in _FAIL_RE.finditer(out or ""):
        file = m.group(1) or ""
        test = m.group(2) or ""
        msg = (m.group(3) or "").strip()
        key = (file, test, msg)
        if key in seen:
            continue
        seen.add(key)
        res.append({"file": file, "test": test, "msg": msg[:500]})
    return res


_SECRET_RX = re.compile(r"""
(sk-ant-[A-Za-z0-9_\-]{16,}
|sk-[A-Za-z0-9_\-]{16,}
|ghp_[A-Za-z0-9]{20,}
|github_pat_[A-Za-z0-9_]{20,}
|AKIA[0-9A-Z]{16}
|(?i:bearer)\s+[A-Za-z0-9._\-]{16,}
|(?i:(password|passwd|secret|api[_-]?key|token))\s*[:=]\s*["'][^"']{6,}["'])
""", re.X)


def _redact(text: str) -> str:
    try:
        return _SECRET_RX.sub("[REDACTED]", str(text or ""))
    except Exception:
        return str(text or "")


def _snippets(root: str, failures: list[dict], cap: int = 8000) -> str:
    parts = []
    used = set()
    total = 0
    for f in failures:
        name = str(f.get("file") or "")
        if not name:
            continue
        cand = name if os.path.isabs(name) else os.path.join(root, name)
        rp = os.path.realpath(cand)
        if rp in used or not _inside(rp, root) or not os.path.isfile(rp):
            continue
        used.add(rp)
        try:
            with open(rp, encoding="utf-8", errors="replace") as fh:
                body = fh.read(4000)
        except Exception:
            continue
        head = "\n### %s\n```\n" % os.path.relpath(rp, root)
        chunk = head + body + "\n```\n"
        if total + len(chunk) > cap:
            chunk = chunk[: max(0, cap - total)]
        parts.append(chunk)
        total += len(chunk)
        if total >= cap:
            break
    return "".join(parts)


def _prompt(root: str, failures: list[dict]) -> str:
    lines = [
        "Popravi kod u repou tako da svi navedeni testovi prodju.",
        "Vrati SAMO unified diff u ```diff bloku (---/+++ i @@ hunkovi), bez objasnjenja.",
        "Ne mijenjaj testove osim ako je test ocigledno pogresan.",
        "",
        "Repozitorij: %s" % root,
        "",
        "Testovi koji padaju:",
    ]
    for f in failures[:40]:
        lines.append("- %s::%s: %s" % (f.get("file") or "?", f.get("test") or "?", (f.get("msg") or "")[:300]))
    lines.append("")
    lines.append("Snippeti fajlova:")
    lines.append(_snippets(root, failures))
    return "\n".join(lines)


def _extract_diff(text: str) -> str | None:
    if not text:
        return None
    m = re.search(r"```(?:diff|patch)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    body = m.group(1) if m else text
    idx = body.find("--- ")
    if idx >= 0:
        body = body[idx:]
    if "@@" not in body or "--- " not in body or "+++ " not in body:
        return None
    return body.strip() + "\n"


def _atomic_write(path: str, content: str) -> None:
    d = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".gama_fix_", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _fallback_apply(diff: str, root: str) -> bool:
    try:
        import gama_llmfix as _lf
    except Exception:
        return False
    target = None
    for line in diff.splitlines():
        m = re.match(r"^\+\+\+\s+(?:b/)?(\S+)", line)
        if not m:
            continue
        raw = m.group(1).strip()
        if raw == "/dev/null":
            continue
        cand = raw if os.path.isabs(raw) else os.path.join(root, raw)
        rp = os.path.realpath(cand)
        if _inside(rp, root) and os.path.isfile(rp):
            target = rp
            break
    if not target:
        return False
    try:
        with open(target, encoding="utf-8", errors="surrogateescape") as fh:
            original = fh.read()
        patched = _lf._try_unified_diff(original, diff, target_path=target)
        if patched is None or patched == original:
            return False
        _atomic_write(target, patched)
        return True
    except Exception:
        return False


_TEST_PATH_RX = re.compile(r"(^|/)(tests?/|test_[^/]*\.py$|[^/]*_test\.py$)")


def _touches_tests(diff: str) -> bool:
    for ln in str(diff or "").splitlines():
        if ln.startswith("+++ ") or ln.startswith("--- "):
            pth = ln[4:].strip().split("\t", 1)[0]
            pth = pth[2:] if pth.startswith(("a/", "b/")) else pth
            if _TEST_PATH_RX.search(pth):
                return True
    return False


def _apply_diff(diff: str, root: str) -> dict[str, Any]:
    try:
        import gama_hunks as _gh
        r = _gh.apply(diff, backup=True)
        if isinstance(r, dict) and r.get("ok") and r.get("applied") and not r.get("rejected"):
            return {"ok": True, "via": "gama_hunks", "result": r}
        if _fallback_apply(diff, root):
            return {"ok": True, "via": "llmfix_diff", "result": r}
        return {"ok": False, "via": "gama_hunks", "err": str((r or {}).get("errors") or "primjena nije uspjela")[:500]}
    except Exception as exc:
        if _fallback_apply(diff, root):
            return {"ok": True, "via": "llmfix_diff"}
        return {"ok": False, "via": "gama_hunks", "err": str(exc)[:300]}


def fix_until_green(repo: str, test_cmd=None, llm_call=None, max_iters: int = 3,
                    timeout: int = 300) -> dict[str, Any]:
    out: dict[str, Any] = {
        "ok": False, "green": False, "iters": 0, "before": 0, "after": 0, "log": [],
    }
    try:
        root = _guard_repo(repo)
    except Exception as exc:
        out["err"] = str(exc)[:300]
        return out
    try:
        first = run_tests(root, test_cmd, timeout)
    except Exception as exc:
        out["err"] = "run_tests: %s" % str(exc)[:300]
        return out
    out["iters"] = 1
    failures = list(first.get("failures") or [])
    out["before"] = len(failures)
    out["after"] = len(failures)
    out["first"] = first
    if first.get("ok"):
        out.update({"ok": True, "green": True, "after": 0})
        out["log"].append({"iter": 0, "failures_n": 0, "applied": False, "stage": "green"})
        return out
    if first.get("err"):
        out["err"] = first["err"]
        return out
    if llm_call is None or not callable(llm_call):
        out["plan"] = failures
        out["log"].append({"iter": 0, "failures_n": len(failures), "applied": False, "stage": "plan"})
        return out
    tries = max(1, int(max_iters or 3))
    applied_any = False
    seen_diffs: set = set()
    seen_fail_sig = None
    for n in range(1, tries + 1):
        if not failures:
            break
        try:
            fail_sig = hashlib.sha256(
                "\n".join(sorted(str(f) for f in failures)).encode("utf-8", "replace")
            ).hexdigest()
            if seen_fail_sig == fail_sig:
                out["err"] = "stalled: isti skup greska bez napretka (iter %d)" % n
                out["log"].append({"iter": n, "failures_n": len(failures), "applied": False,
                                   "stage": "stalled"})
                break
            seen_fail_sig = fail_sig
            prompt = _redact(_prompt(root, failures))
            answer = llm_call(prompt)
            diff = _extract_diff(str(answer or ""))
            if not diff:
                out["err"] = "LLM nije vratio unified diff"
                out["log"].append({"iter": n, "failures_n": len(failures), "applied": False,
                                   "stage": "no_diff"})
                break
            diff_sig = hashlib.sha256(diff.encode("utf-8", "replace")).hexdigest()
            if diff_sig in seen_diffs:
                out["err"] = "stalled: isti diff ponovljen (iter %d)" % n
                out["log"].append({"iter": n, "failures_n": len(failures), "applied": False,
                                   "stage": "stalled"})
                break
            seen_diffs.add(diff_sig)
            if _touches_tests(diff) and str(os.environ.get("GAMA_FIX_ALLOW_TEST_EDITS", "0")).lower() not in ("1", "true", "on", "yes"):
                out["err"] = "diff dira testove (blokirano; GAMA_FIX_ALLOW_TEST_EDITS=1 za dozvolu)"
                out["log"].append({"iter": n, "failures_n": len(failures), "applied": False,
                                   "stage": "test_edit_blocked"})
                break
            ar = _apply_diff(diff, root)
            out["log"].append({"iter": n, "failures_n": len(failures),
                               "applied": bool(ar.get("ok")), "via": ar.get("via")})
            if not ar.get("ok"):
                out["err"] = "primjena diffa nije uspjela: %s" % str(ar.get("err") or "")[:300]
                break
            applied_any = True
            out["iters"] += 1
            nxt = run_tests(root, test_cmd, timeout)
            failures = list(nxt.get("failures") or [])
            out["after"] = len(failures)
            if nxt.get("ok"):
                out.update({"ok": True, "green": True})
                break
        except Exception as exc:
            out["err"] = "iter %d: %s" % (n, str(exc)[:300])
            out["log"].append({"iter": n, "failures_n": len(failures), "applied": False,
                               "stage": "error", "error": str(exc)[:300]})
            break
    out["green"] = bool(out.get("green"))
    out["ok"] = bool(out.get("green"))
    out["applied"] = applied_any
    if not out.get("green") and applied_any:
        try:
            final = run_tests(root, test_cmd, timeout)
            out["after"] = len(final.get("failures") or [])
        except Exception:
            pass
    return out


def _git(root: str, args: list[str], timeout: int = 60) -> tuple[int, str, str]:
    try:
        p = subprocess.run(["git", "-C", root] + args, capture_output=True, text=True,
                           timeout=timeout, shell=False, check=False, env=_env())
        return p.returncode, p.stdout or "", p.stderr or ""
    except Exception as exc:
        return -1, "", str(exc)


def review_diff(repo: str, base: str = "HEAD~1") -> dict[str, Any]:
    out: dict[str, Any] = {"ok": False, "findings": [], "files": [], "stats": {}, "base": base}
    try:
        root = _guard_repo(repo)
    except Exception as exc:
        out["err"] = str(exc)[:300]
        return out
    rc, changed, err = _git(root, ["diff", "--name-only", str(base or "HEAD~1")])
    if rc != 0:
        out["err"] = "git diff --name-only: %s" % (err or "rc=%d" % rc)[:300]
        return out
    rc, diff, err = _git(root, ["diff", "--no-color", "--no-ext-diff", "--unified=0", str(base or "HEAD~1")])
    if rc != 0:
        out["err"] = "git diff: %s" % (err or "rc=%d" % rc)[:300]
        return out
    files = [ln.strip() for ln in changed.splitlines() if ln.strip()]
    out["files"] = files
    additions = sum(1 for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
    deletions = sum(1 for ln in diff.splitlines() if ln.startswith("-") and not ln.startswith("---"))
    findings: list[dict[str, Any]] = []

    def add(sev: str, file: str, line: int, kind: str, msg: str) -> None:
        findings.append({"severity": sev, "file": file, "line": int(line or 0),
                         "kind": kind, "msg": msg})

    cur = ""
    new_line = 0
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            m = _DIFF_FILE_RE.match(raw)
            cur = m.group(1) if m else ""
            continue
        if raw.startswith("@@"):
            m = _HUNK_NEW_RE.match(raw)
            new_line = int(m.group(1)) if m else 0
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            text = raw[1:]
            loc = new_line
            new_line += 1
            for kind, rx in _SECRET_PATTERNS:
                if rx.search(text):
                    add("high", cur, loc, "secret", "moguca tajna (%s)" % kind)
            base_name = os.path.basename(cur)
            is_test = bool(_TEST_NAME_RE.match(base_name)) or "/tests/" in ("/" + cur)
            if not is_test and re.search(r"\bprint\s*\(", text):
                add("low", cur, loc, "debug_print", "debug print u netest fajlu")
            if re.search(r"^\s*except\s*:\s*$", text):
                add("medium", cur, loc, "bare_except", "bare except")
            if re.search(r"\b(TODO|FIXME)\b", text):
                add("low", cur, loc, "todo", "TODO/FIXME")
        elif raw.startswith(" "):
            new_line += 1

    test_files = set()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "__pycache__", ".venv", "venv")]
        for fn in filenames:
            if _TEST_NAME_RE.match(fn):
                test_files.add(fn)
    for rel in files:
        rp = os.path.realpath(os.path.join(root, rel))
        if _inside(rp, root) and os.path.isfile(rp):
            try:
                size = os.path.getsize(rp)
                if size > 500 * 1024:
                    add("medium", rel, 0, "large_file", "fajl >500KB (%d B)" % size)
            except OSError:
                pass
        if rel.endswith(".py"):
            stem = os.path.basename(rel)[:-3]
            if _TEST_NAME_RE.match(os.path.basename(rel)) or "/tests/" in ("/" + rel):
                continue
            cands = {"test_%s.py" % stem, "%s_test.py" % stem}
            if not (cands & test_files):
                add("low", rel, 0, "missing_test", "promijenjen .py bez pripadajuceg testa")

    out["findings"] = sorted(findings, key=lambda f: (f["file"], f["line"], f["kind"]))
    out["stats"] = {"files": len(files), "additions": additions, "deletions": deletions,
                    "findings": len(out["findings"])}
    out["ok"] = True
    return out
