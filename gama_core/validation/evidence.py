# -*- coding: utf-8 -*-
"""gama_evidence.py — EVIDENCE_BUNDLE_V1 (P2 deep audit DEEP2/DEEP_SYNTHESIS).

Runtime (not LLM) builds evidence for a single request:
  {turn_id, sid, intent, edits:[{path,sha_before,sha_after,diffstat,tool,ts}],
   commands:[{cmd,cwd,rc,ok,ms,wrote,out_tail}], tests:{ran,cmd,rc,passed,failed,ok},
   reads:[paths], failures:[{tool,err}], vcs:{head,dirty}, claims:[], base:{repo,dir,method},
   repairs:int}

Final `say` is derived from the bundle:
  - canonical evidence block (modified files + diffstat + test rc)
  - claim_check(say, bundle): claims ("no new changes", "fixed", "tests pass")
    are compared against the actual diff/rc; contradiction is corrected deterministically.
  - `run/shell` is a write ONLY if the snapshot shows an actual change (or a mutating pattern
    when the snapshot is unavailable) — never just because ok=True.

Fail-safe: every function catches errors and does not crash the agent loop.
"""
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import time

_BASE = os.path.expanduser(os.path.expanduser(os.environ.get("GAMA_EVIDENCE_DIR", "~/.gamacode/_evidence")))
_LOCK_FILES = {}
_MEM = {}
_LAST_CTX = {}
_SNAP_CAP = 4000

_WRITE_TOOLS = {
    "fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file",
    "write", "edit", "str_replace", "delete_file", "file_move", "file_copy",
    "make_doc", "make_pdf", "make_xlsx", "docs_gen", "doc", "pdf_ops", "office_edit",
    "pptx_create", "xlsx", "ponuda",
}
_CMD_TOOLS = {"run", "shell", "bash", "exec", "gamashell", "sandbox_shell", "test_run"}
_READ_TOOLS = {"fs_read", "fs_grep", "fs_glob", "read_file", "read_range", "grep", "glob"}
_MUT_RE = re.compile(
    r"(>>?|\btee\b|<<\s*['\"]?(?:EOF|PY|PYTHON|SH)\b|\bsed\s+-i\b|\bmv\b|\bcp\b|\brm\b|"
    r"\binstall\b|\btouch\b|\bmkdir\b|\btruncate\b|\bgit\s+(?:apply|checkout|reset|restore|commit)\b|"
    r"\b(?:python3?|node|perl)\b[^\n]*-[ic]?\s|-c\s+['\"][^'\"]*(?:open\(|write\(|writelines\()|"
    r"\bsed\b[^\n]*-i\b|\bawk\b[^\n]*>)", re.I)

_IGNORE_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
                "node_modules", ".venv", "venv", ".tox", ".idea", ".vscode",
                ".cache", "dist", "build", ".egg-info",
                # PRODUCT_RUNTIME_FILES_V1: harness runtime state is not a user code edit
                "_journal", "_checkpoints", "_changes", "_rewind", "_compact_archive",
                "_planverify", "_idem", "traces", "manifests"}
_IGNORE_FILE_RE = re.compile(
    r"(?i)(\.pyc$|\.pyo$|\.o$|\.so$|\.log$|\.coverage$|\.DS_Store$|\.tmp$|~$|^TAG$|^COMMIT$|"
    r"_gtl_receipts\.db(-wal|-shm)?$|_sessions\.json$|_sessions_meta\.json$|_session\.db(-wal|-shm)?$|"
    r"_session_owners\.json$|_token_ledger\.db(-wal|-shm)?$|_approvals\.db$|_approvals\.json$|"
    r"_sched\.lock$|_plan_modes\.json$|_journal\.db(-wal|-shm)?$|_semcache\.db(-wal|-shm)?$|"
    r"_exact_cache\.db(-wal|-shm)?$|_fts\.db(-wal|-shm)?$|_memory_.*\.db(-wal|-shm)?$|"
    r"^_.*\.db-(wal|shm)$|_sessions\.json\.bak.*$|_token_ledger\.db\.bak.*$|"
    r"^usage\.jsonl$|^cost\.jsonl$|^audit\.jsonl$|^runs\.jsonl$)")


def _sid(sid):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(sid or "anon"))[:80] or "anon"


def _dir():
    try:
        os.makedirs(_BASE, mode=0o700, exist_ok=True)
        try:
            os.chmod(_BASE, 0o700)
        except Exception:
            pass
    except Exception:
        pass
    return _BASE


def _path(sid):
    return os.path.join(_dir(), _sid(sid) + ".json")


def _save(bundle):
    try:
        if not isinstance(bundle, dict):
            return
        p = _path(bundle.get("sid"))
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(bundle, f, ensure_ascii=False)
        try:
            os.chmod(tmp, 0o600)
        except Exception:
            pass
        os.replace(tmp, p)
    except Exception:
        pass


def _load(sid):
    try:
        p = _path(sid)
        if os.path.isfile(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                b = json.load(f)
            if isinstance(b, dict):
                return b
    except Exception:
        pass
    return None


def new_turn(sid, text="", intent=None, repo=""):
    """New top-level request: fresh bundle (chained continuations inherit it via get)."""
    try:
        s = _sid(sid)
        old = _MEM.get(s) or {}
        try:
            import gama_redact as _gr
            text = _gr._secret_scrub(str(text or ""))
        except Exception:
            pass
        b = {
            "turn_id": "%s-%d" % (s, int(time.time() * 1000)),
            "sid": s, "text": str(text or "")[:2000], "intent": (intent or {}).get("kind") if isinstance(intent, dict) else str(intent or ""),
            "allow_write": bool((intent or {}).get("allow_write")) if isinstance(intent, dict) else None,
            "started": time.time(),
            "edits": [], "commands": [], "tests": {"ran": False, "cmd": "", "rc": None,
                                                    "passed": 0, "failed": 0, "ok": None},
            "reads": [], "failures": [], "vcs": {}, "claims": [], "repairs": 0,
            "base": old.get("base") if isinstance(old.get("base"), dict) and old["base"].get("repo") == repo else ({"repo": repo, "dir": "", "method": ""} if repo else {}),
        }
        _MEM[s] = b
        _save(b)
        return b
    except Exception:
        return {}


def get(sid):
    try:
        s = _sid(sid)
        b = _MEM.get(s)
        if not b:
            b = _load(s)
            if b:
                _MEM[s] = b
        return b
    except Exception:
        return None


def set_intent(sid, intent, text=""):
    try:
        b = get(sid) or new_turn(sid, text, intent)
        if isinstance(intent, dict):
            # do not allow a continuation ("NASTAVAK ...") to downgrade write intent to question
            if not (b.get("allow_write") is True or b.get("edits") or (b.get("tests") or {}).get("ran")):
                b["intent"] = intent.get("kind") or b.get("intent")
                b["allow_write"] = bool(intent.get("allow_write"))
            elif b.get("intent") in (None, "", "question") and intent.get("allow_write"):
                b["intent"] = intent.get("kind") or b.get("intent")
                b["allow_write"] = True
        if text and not b.get("text"):
            b["text"] = str(text)[:2000]
        _save(b)
        return b
    except Exception:
        return None


def _sha(path):
    try:
        if not os.path.isfile(path):
            return ""
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                ch = f.read(65536)
                if not ch:
                    break
                h.update(ch)
        return h.hexdigest()[:32]
    except Exception:
        return ""


def _read_text(path, cap=300000):
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > cap:
            return ""
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def _diffstat(old, new):
    try:
        if old == new:
            return "+0/-0"
        a = old.splitlines()
        b = new.splitlines()
        add = rem = 0
        for ln in difflib.unified_diff(a, b, lineterm="", n=0):
            if ln.startswith("+++") or ln.startswith("---"):
                continue
            if ln.startswith("+"):
                add += 1
            elif ln.startswith("-"):
                rem += 1
        return "+%d/-%d" % (add, rem)
    except Exception:
        return "+?/-?"


def _workdir_from(args, cmd, repo=""):
    try:
        m = re.match(r"\s*cd\s+([^\s;&|]+)", str(cmd or ""))
        if m:
            d = m.group(1).strip("'\"")
            if os.path.isdir(d):
                return os.path.abspath(d)
        c = str((args or {}).get("cwd") or (args or {}).get("workdir") or "").strip()
        if c and os.path.isdir(c):
            return os.path.abspath(c)
        if repo and os.path.isdir(repo):
            return os.path.abspath(repo)
        return os.getcwd()
    except Exception:
        return os.getcwd()


def snapshot(d, cap=None):
    """Lightweight directory snapshot: {relpath: (size, mtime_ns)}; None if too large/unavailable."""
    try:
        if not d or not os.path.isdir(d) or d in ("/", "~", "/home", "/opt", "/tmp"):
            return None
        cap = int(cap or _SNAP_CAP)
        out = {}
        n = 0
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x not in _IGNORE_DIRS and not x.endswith(".egg-info")]
            for fn in files:
                if _IGNORE_FILE_RE.search(fn):
                    continue
                full = os.path.join(root, fn)
                try:
                    st = os.stat(full)
                except Exception:
                    continue
                out[os.path.relpath(full, d)] = (int(st.st_size), int(st.st_mtime_ns))
                n += 1
                if n > cap:
                    return None
        return out
    except Exception:
        return None


def prep_tool(sid, name, args):
    """Snapshot BEFORE tool execution (file sha for write, dir snapshot for shell/test)."""
    try:
        ctx = {"sid": _sid(sid), "name": str(name or ""), "ts": time.time()}
        a = args if isinstance(args, dict) else {}
        if ctx["name"] in _WRITE_TOOLS:
            p = str(a.get("path") or a.get("file") or a.get("filename") or "")
            if p and not os.path.isabs(p):
                p = os.path.join(os.getcwd(), p)
            ctx["path"] = p
            ctx["sha_before"] = _sha(p)
            ctx["text_before"] = _read_text(p)
        elif ctx["name"] in _CMD_TOOLS:
            cmd = str(a.get("cmd") or a.get("command") or "")
            b = get(sid) or {}
            repo = (b.get("base") or {}).get("repo") or ""
            wd = _workdir_from(a, cmd, repo=repo)
            ctx["cmd"] = cmd
            ctx["cwd"] = wd
            ctx["snap_before"] = snapshot(wd)
        _LAST_CTX[ctx["sid"]] = ctx
        return ctx
    except Exception:
        return {}


def _parse_test(name, cmd, result, ok):
    try:
        c = str(cmd or "")
        r = result if isinstance(result, dict) else {}
        out = str(r.get("out") or r.get("stdout") or r.get("say") or r.get("text") or "")
        out += " " + str(r.get("stderr") or "")
        _trivial = bool(re.search(r"(?i)^\s*(?:node|python3?|py)\s+-(?:p|c)\s+.*\d\s*[-+*/]\s*\d", c))
        _std_test = (not _trivial) and (str(name) == "test_run" or bool(re.search(
            r"(?i)\b(pytest|unittest|npm\s+test|yarn\s+test|pnpm\s+test|go\s+test|cargo\s+test|jest|vitest|mocha|"
            r"node\s+--test|py_compile|compileall|node\s+--check|tsc\b|mypy\b|ruff\b|eslint\b|bash\s+-n|shellcheck)\b", c)))
        # RUN_SH_TEST_V1: runner/smoke script (run.sh/make/./python3/node) that prints explicit test/smoke success
        _runner = bool(re.search(r"(?i)(?:^|&&|;)\s*(?:bash|sh|\./|make|python3?|node)\b", c))
        _explicit_out = bool(re.search(r"(?i)(ran\s+\d+\s+tests?|\b\d+\s+passed\b|tests?\s+passed|\bSMOKE_OK\b|\b[A-Z0-9_]*TEST_OK\b|(?:^|\n)OK\b|\bverified\b|\bFAILED\s*[:=]?\s*0\b|\b0\s+(?:failed|errors?|failures?)\b|(?-i:\bPASS\b)|['\"]?all_?passed['\"]?\s*[:=]\s*true|['\"]?passed['\"]?\s*[:=]\s*true|\bchecks?\s+passed\b)", out))
        _test_script_name = bool(re.search(r"(?i)(?:^|[/\\])(?:test[_-][\w.-]+|[\w.-]+_test)\.py\b", c))
        _test_like_cmd = bool(_test_script_name or re.search(
            r"(?i)(?:^|[;&|]\s*)(?:pytest|py\.test|unittest|python3?\s+-m\s+(?:pytest|unittest))\b|"
            r"(?:^|[/\\\s])(?:test|verify|check|smoke)[\w.-]*\.(?:py|js|mjs|sh)\b", c))
        _std_test = _std_test or (_runner and _test_script_name and _explicit_out)
        _script_test = _runner and _test_like_cmd and _explicit_out and not _trivial and not bool(re.search(r"(?i)(traceback|assertionerror|syntaxerror|\bfailed\b(?!\s*[:=]?\s*0\b)|not found|missing)", out))
        if not (_std_test or _script_test):
            return None
        mpass = re.findall(r"(?i)(\d+)\s+passed", out)
        mfail = re.findall(r"(?i)(\d+)\s+failed", out)
        merr = re.findall(r"(?i)(\d+)\s+errors?", out)
        passed = int(mpass[-1]) if mpass else 0
        failed = int(mfail[-1]) if mfail else 0
        rc = r.get("rc")
        if rc is None:
            rc = 0 if ok else 1
        try:
            rc = int(rc)
        except Exception:
            rc = 0 if ok else 1
        if not mpass and not mfail and not merr and not ok:
            failed = max(failed, 1)
        errors = int(merr[-1]) if merr else 0
        _lo = out.lower()
        # EVIDENCE_FAIL_NO_NAME_FP_V1: test names like test_missing_key/test_failed_case are not failures.
        _fail_txt = bool(re.search(r"(?i)(no tests ran|collected 0 items|\b0 passed\b|traceback \(most recent call last\)|"
                                   r"\bassertionerror\b)", _lo))
        if failed > 0 or errors > 0:
            _fail_txt = True
        _explicit_ok = bool(re.search(r"(?i)(^|\s|\b)(ok|pass|passed|success|successful|verified|exists|present|complete)(\b|$|:)", _lo)
                              or re.search(r"\b[A-Z0-9_]*TEST_OK\b", out))
        green = bool(rc == 0 and failed == 0 and errors == 0 and not _fail_txt and (passed > 0 or (_explicit_ok and not mpass)))
        return {"ran": True, "cmd": c[:300], "rc": rc, "passed": passed, "failed": failed,
                "errors": int(merr[-1]) if merr else 0, "ok": green}
    except Exception:
        return None


def finish_tool(sid, ctx, name, args, result, ok):
    """Record evidence AFTER tool execution. Returns True if there was an actual write."""
    try:
        s = _sid(sid)
        b = get(sid) or new_turn(sid)
        ctx = ctx or {}
        a = args if isinstance(args, dict) else {}
        r = result if isinstance(result, dict) else {}
        wrote = False
        nm = str(name or "")
        err = "" if ok else str(r.get("err") or r.get("error") or r.get("note") or "")
        if nm in _WRITE_TOOLS and ok:
            p = ctx.get("path") or str(a.get("path") or a.get("file") or a.get("filename") or "")
            if p and not os.path.isabs(p):
                p = os.path.join(os.getcwd(), p)
            if not p and isinstance(result, dict):
                p = str(result.get("path") or result.get("file") or "")
            sha_after = _sha(p) if p else ""
            before = ctx.get("sha_before") or ""
            txt_after = _read_text(p) if p else ""
            st = "unchanged"
            if p:
                if not before and sha_after:
                    st = "created"
                elif before and not sha_after:
                    st = "deleted"
                elif before != sha_after:
                    st = "modified"
                wrote = (st != "unchanged")
            if wrote:
                b.setdefault("edits", []).append({
                    "path": p or str(a.get("path") or a.get("file") or ""),
                    "sha_before": before, "sha_after": sha_after,
                    "diffstat": _diffstat(ctx.get("text_before") or "", txt_after) if p else "+?/-?",
                    "tool": nm, "ts": time.time(), "status": st})
        elif nm in _CMD_TOOLS:
            cmd = ctx.get("cmd") or str(a.get("cmd") or a.get("command") or "")
            wd = ctx.get("cwd") or _workdir_from(a, cmd, repo=((b.get("base") or {}).get("repo") or ""))
            snap_b = ctx.get("snap_before")
            snap_a = snapshot(wd) if snap_b is not None else None
            changed = []
            if snap_b is not None and snap_a is not None:
                keys = set(snap_b) | set(snap_a)
                for k in keys:
                    if snap_b.get(k) != snap_a.get(k):
                        changed.append(k)
                wrote = bool(changed)
            elif ok and _MUT_RE.search(cmd):
                wrote = True
            rc = r.get("rc")
            if rc is None:
                rc = 0 if ok else 1
            try:
                rc_i = int(rc)
            except Exception:
                rc_i = 0 if ok else 1
            out = str(r.get("out") or r.get("stdout") or r.get("say") or "")
            rec = {"cmd": cmd[:400], "cwd": wd, "rc": rc_i, "ok": bool(ok), "wrote": wrote,
                   "ms": int((r.get("ms") or 0) if isinstance(r.get("ms"), (int, float)) else 0),
                   "out_tail": out[-400:], "ts": time.time()}
            if changed:
                rec["changed"] = changed[:20]
                for k in changed[:20]:
                    full = os.path.join(wd, k)
                    b.setdefault("edits", []).append({
                        "path": full, "sha_before": "", "sha_after": _sha(full),
                        "diffstat": "+?/-?", "tool": nm, "ts": time.time(), "status": "shell_changed"})
            b.setdefault("commands", []).append(rec)
            tr = _parse_test(nm, cmd, r, ok)
            if tr:
                tr["ts"] = time.time()
                b["tests"] = tr
        elif nm in _READ_TOOLS and ok:
            p = str(a.get("path") or a.get("file") or a.get("pattern") or a.get("query") or "")
            if p:
                reads = b.setdefault("reads", [])
                if p not in reads and len(reads) < 100:
                    reads.append(p[:300])
        if not ok and err:
            fails = b.setdefault("failures", [])
            if len(fails) < 50:
                fails.append({"tool": nm, "err": err[:300], "ts": time.time()})
        b["updated"] = time.time()
        _MEM[s] = b
        _save(b)
        return wrote
    except Exception:
        return False


def last_ctx(sid):
    try:
        return _LAST_CTX.get(_sid(sid))
    except Exception:
        return None


def _vcs(repo):
    try:
        if not repo or not os.path.isdir(repo):
            return {}
        if not os.path.isdir(os.path.join(repo, ".git")):
            return {"head": None, "dirty": None}
        h = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo, capture_output=True,
                           text=True, timeout=10)
        head = (h.stdout or "").strip() if h.returncode == 0 else None
        s = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True,
                           text=True, timeout=10)
        dirty = [x for x in (s.stdout or "").splitlines() if x.strip()][:50] if s.returncode == 0 else None
        return {"head": head, "dirty": dirty}
    except Exception:
        return {}


def repo_of_bundle(b):
    try:
        if isinstance(b, dict) and isinstance(b.get("base"), dict) and b["base"].get("repo"):
            return b["base"]["repo"]
        _seen = set()
        for e in (b.get("edits") or []) if isinstance(b, dict) else []:
            p = str(e.get("path") or "")
            d = os.path.dirname(p)
            while d and len(d) > 2 and d not in _seen:
                _seen.add(d)
                if os.path.isdir(os.path.join(d, ".git")):
                    return d
                nd = os.path.dirname(d)
                if (not nd) or nd == d:
                    break  # WIN_ROOT_FIX_V1: C:\\ dirname is itself -> was infinite loop, froze turns on Windows
                d = nd
    except Exception:
        pass
    return ""


def ensure_base(sid, repo):
    """Save the ACTUAL base snapshot BEFORE the first change (copy tree; archive only for clean git HEAD)."""
    try:
        if not repo or not os.path.isdir(repo):
            return ""
        b = get(sid) or new_turn(sid)
        s = _sid(sid)
        base = os.path.join(_dir(), "base", s)
        bd = b.get("base") if isinstance(b.get("base"), dict) else {}
        if bd.get("dir") and os.path.isdir(bd["dir"]) and bd.get("repo") == repo:
            return bd["dir"]
        # ocisti staru kopiju za isti sid/repo
        if os.path.isdir(base):
            shutil.rmtree(base, ignore_errors=True)
        os.makedirs(base, exist_ok=True)
        method = ""
        try:
            total_n = 0
            total_sz = 0
            for root, dirs, files in os.walk(repo):
                dirs[:] = [x for x in dirs if x not in _IGNORE_DIRS and not x.endswith(".egg-info")]
                for fn in files:
                    if _IGNORE_FILE_RE.search(fn):
                        continue
                    try:
                        total_sz += os.path.getsize(os.path.join(root, fn))
                    except Exception:
                        pass
                    total_n += 1
                if total_n > 3000 or total_sz > 40 * 1024 * 1024:
                    break
            if total_n <= 3000 and total_sz <= 40 * 1024 * 1024:
                def _ign(d, names):
                    return [x for x in names if x in _IGNORE_DIRS or x.endswith(".egg-info") or _IGNORE_FILE_RE.search(x)]
                shutil.copytree(repo, base, dirs_exist_ok=True, ignore=_ign)
                method = "copy"
        except Exception:
            method = ""
        if not method:
            try:
                chk = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True,
                                     text=True, timeout=10)
                if chk.returncode == 0:
                    p1 = subprocess.Popen(["git", "archive", "HEAD"], cwd=repo, stdout=subprocess.PIPE)
                    try:
                        subprocess.run(["tar", "-x", "-C", base], stdin=p1.stdout, timeout=30)
                    finally:
                        try:
                            p1.wait(timeout=10)
                        except Exception:
                            p1.kill()
                    method = "archive"
            except Exception:
                method = ""
        if not method:
            shutil.rmtree(base, ignore_errors=True)
            b["base"] = {"repo": repo, "dir": "", "method": "none"}
            _save(b)
            return ""
        b["base"] = {"repo": repo, "dir": base, "method": method, "ts": time.time()}
        _save(b)
        return base
    except Exception:
        return ""


def base_dir(sid):
    try:
        b = get(sid) or {}
        return str((b.get("base") or {}).get("dir") or "")
    except Exception:
        return ""


def _real_edits(b):
    out = []
    for e in ((b or {}).get("edits") or []):
        if str(e.get("status") or "") == "unchanged":
            continue
        _bp = os.path.basename(str(e.get("path") or ""))
        if _IGNORE_FILE_RE.search(_bp):
            continue
        out.append(e)
    return out


def has_edits(b):
    try:
        return any(float(e.get("ts") or 0) >= float((b or {}).get("started") or 0) - 1
                   for e in _real_edits(b))
    except Exception:
        return bool(_real_edits(b))


def green_test(b):
    try:
        t = (b or {}).get("tests") or {}
        if not (t.get("ran") and t.get("ok") and int(t.get("failed") or 0) == 0):
            return False
        tt = float(t.get("ts") or 0)
        if tt:
            for e in (b or {}).get("edits") or []:
                if float(e.get("ts") or 0) > tt + 1.0:
                    return False
        return True
    except Exception:
        return False


def can_repair(sid, max_repairs=1):
    """SINGLE_REPAIR_V1: at most one repair per turn; skip if evidence already exists."""
    try:
        b = get(sid)
        if not b:
            return True
        if has_edits(b) and green_test(b):
            return False
        n = int(b.get("repairs") or 0)
        if n >= int(max_repairs):
            return False
        b["repairs"] = n + 1
        _save(b)
        return True
    except Exception:
        return True


def summary(b, lang="bs"):
    try:
        b = b or {}
        _lg = str(lang or "bs").lower()[:2]
        _en = _lg == "en"
        _fr = _lg == "fr"
        # EVIDENCE_I18N_V1: labeli za svjetske jezike; nepoznat -> engleski (ne bosanski)
        _L = {
            "bs": ("**Dokaz (runtime):** ", "izmijenjeno: ", "test: ", "komanda: "),
            "hr": ("**Dokaz (runtime):** ", "izmijenjeno: ", "test: ", "komanda: "),
            "sr": ("**Dokaz (runtime):** ", "izmijenjeno: ", "test: ", "komanda: "),
            "en": ("**Proof (runtime):** ", "changed: ", "test: ", "command: "),
            "fr": ("**Preuve (runtime) :** ", "modifié : ", "test : ", "commande : "),
            "de": ("**Nachweis (runtime):** ", "geändert: ", "Test: ", "Befehl: "),
            "es": ("**Prueba (runtime):** ", "modificado: ", "prueba: ", "comando: "),
            "it": ("**Prova (runtime):** ", "modificato: ", "test: ", "comando: "),
            "pt": ("**Prova (runtime):** ", "modificado: ", "teste: ", "comando: "),
            "nl": ("**Bewijs (runtime):** ", "gewijzigd: ", "test: ", "commando: "),
            "pl": ("**Dowód (runtime):** ", "zmieniono: ", "test: ", "komenda: "),
            "tr": ("**Kanıt (runtime):** ", "değişti: ", "test: ", "komut: "),
        }
        _hdr, _chg, _tst, _cmd = _L.get(_lg, _L["en"])
        parts = []
        eds = _real_edits(b)
        if eds:
            seen = {}
            for e in eds:
                p = os.path.basename(str(e.get("path") or "")) or "file"
                ds = str(e.get("diffstat") or "")
                if p not in seen or ds not in ("", "+?/-?"):
                    seen[p] = ds
            parts.append(_chg + ", ".join(
                "`%s` (%s)" % (k, v) if v and v not in ("+0/-0",) else "`%s`" % k
                for k, v in list(seen.items())[:12]))
        t = b.get("tests") or {}
        if t.get("ran"):
            _tok = t.get("ok")
            _trc = t.get("rc")
            st = "PASS" if (_tok is True or _trc in (0, "0")) else "FAIL"
            extra = []
            if t.get("passed"):
                extra.append("%d passed" % int(t["passed"]))
            if t.get("failed"):
                extra.append("%d failed" % int(t["failed"]))
            parts.append(_tst + "`%s` → %s (rc=%s%s)" % (
                str(t.get("cmd") or "")[:120], st, t.get("rc"),
                (", " + ", ".join(extra)) if extra else ""))
        cmds = b.get("commands") or []
        if cmds and not t.get("ran"):
            last = cmds[-1]
            parts.append(_cmd + "`%s` → rc=%s" % (str(last.get("cmd") or "")[:100], last.get("rc")))
        if not parts:
            return ""
        return _hdr + "; ".join(parts)
    except Exception:
        return ""


def claim_check(say, b):
    """Return the list of violated claims (string descriptions). Empty list = say is consistent with the bundle."""
    try:
        s = str(say or "")
        if not s.strip() or not isinstance(b, dict):
            return []
        v = []
        eds = _real_edits(b)
        t = b.get("tests") or {}
        neg = re.search(r"(?i)(bez\s+(?:novih\s+)?izmjena|nema\s+(?:novih\s+)?izmjena|"
                        r"nisam\s+(?:ni[sš]ta\s+|nista\s+)?mijenjao|nije\s+bilo\s+izmjena|"
                        r"bez\s+novih\s+promjena|no\s+changes|without\s+changes|"
                        r"ve[cć]\s+je\s+u\s+(?:fajlu|kodu|repou|repozitoriju|bazi|sistemu)|"
                        r"nema\s+izvr[sš]ene\s+izmjene/provjere|nema\s+dokaza\s+iz\s+alata)", s)
        if neg and (eds or green_test(b)):
            v.append("claims no changes/evidence (%s), but the bundle has %d changes/test=%s" % (
                neg.group(1)[:40], len(eds), bool(t.get("ran") and t.get("ok"))))
        pos = re.search(r"(?i)(popravljen\w*|popravio\s+sam|popravila\s+sam|popravka\s+je|"
                        r"ispravljen\w*|ispravio\s+sam|rije[sš]en\w*|rije[sš]io\s+sam|otklonjen\w*|"
                        r"fixed|solved|implementirao\s+sam|dodao\s+sam|izmijenio\s+sam|"
                        r"napravio\s+sam|uspje[sš]no\s+primijenjen)", s)
        if pos and not eds and not green_test(b):
            v.append("claims a fix/change (%s) but the bundle has neither a change nor a green test" % pos.group(1)[:40])
        tp = re.search(r"(?i)(test(?:ovi)?\s+(?:su\s+)?(?:sada\s+)?(?:prolaz\w*|zelen\w*|pass\w*)|"
                       r"svi\s+testovi\s+prolaz\w*|pytest\s+[^\n]{0,60}prolazi|\d+\s+passed)", s)
        if tp:
            if not t.get("ran"):
                v.append("claims tests pass (%s) but no test ran in the bundle" % tp.group(1)[:40])
            elif not (t.get("ok") and int(t.get("failed") or 0) == 0):
                v.append("claims tests pass (%s) but the test is FAIL/rc=%s" % (
                    tp.group(1)[:40], t.get("rc")))
        return v
    except Exception:
        return []


# FOOTER_PRESERVE_V1 (2026-12-15, audit): claim guard ubaci honest footer
# potvrdjena. Iskljucivo: GAMA_EVIDENCE_FOOTER=0 (escape hatch).
# Mid-line footer is common (the harness injects the footer via regex into an existing line), so
#
# FOOTER_PRESERVE_V2 (2026-12-15, exotic shapes): in practice the footer also appears as
# bullet ("- Nisam potvrdio: ..."), markdown citat ("> Nisam potvrdio: ..."),
# bold ("**Nisam potvrdio:** u ovom koraku ...") i na engleskom
# ("Not confirmed: no tool evidence in this turn."), and without a suffix in parentheses.
#     NE hvataju: `FOOTER_LINE_RX.sub("")` tako ne ostavlja visak "-"/">"/"**" u tekstu;
FOOTER_TEXT_BS = ("Nisam potvrdio: u ovom koraku nema izvršene izmjene/provjere "
                  "(nema dokaza iz alata).")
FOOTER_TEXT_EN = "Not confirmed: no tool evidence in this turn."

_FOOTER_CORE_BS = (
    r"Nisam\s+potvrdio:\s*(?:\*\*|__)?\s*"
    r"(?:u\s+ovom\s+koraku\s+)?nema\s+(?:izvr[sš]ene\s+)?"
    r"(?:izmjene/provjere|dokaza\s+iz\s+alata)"
    r"(?:\s*\(nema\s+dokaza\s+iz\s+alata\))?"
)
_FOOTER_CORE_EN = (
    r"Not\s+confirmed:\s*(?:\*\*|__)?\s*no\s+(?:tool\s+)?evidence\s+in\s+this\s+turn"
    r"(?:\s*\([^)\n]{0,60}\))?"
)
FOOTER_LINE_RX = re.compile(
    r"(?i)"
    r"(?:^[ \t]*(?:[-*+•>]+|\d+[.)])[ \t]*)?(?:\*\*|__)?"
    r"(" + _FOOTER_CORE_BS + "|" + _FOOTER_CORE_EN + r")"
    r"(?:\*\*|__)?"
    r"\.?",
    re.MULTILINE,
)
FOOTER_ENV = "GAMA_EVIDENCE_FOOTER"
FOOTER_OFF = ("0", "false", "off", "no")


def footer_lines(say):
    """FOOTER_PRESERVE_V2: return the canonical honest footer (at most one) from the text.

    Recognizes canonical, mid-line, bullet, quote, bold and English forms, with or without
    a suffix in parentheses. Returns normalized text (BS or EN), so all variants
    are deduplicated to a single footer.
    """
    try:
        for m in FOOTER_LINE_RX.finditer(str(say or "")):
            core = str(m.group(1) or "").strip(" .*_")
            if not core:
                continue
            return [FOOTER_TEXT_EN if core[:3].lower() == "not" else FOOTER_TEXT_BS]
        return []
    except Exception:
        return []


def footer_preserve_enabled(explicit=None):
    """FOOTER_PRESERVE_V1: default SAFE (keep footer); env=0 or preserve_footer=False disable it."""
    try:
        if str(os.environ.get(FOOTER_ENV, "1")).strip().lower() in FOOTER_OFF:
            return False
    except Exception:
        pass
    return explicit is not False


def evidence_confirmed(b):
    """A claim is confirmed only if the bundle has actual evidence (a change OR a green test)."""
    try:
        return bool(has_edits(b) or green_test(b))
    except Exception:
        return False


def _norm_footer(x):
    return re.sub(r"\s+", " ", str(x or "").replace(">", " ")).strip().lower()


def restore_footer(new_say, original_say, b, preserve=None):
    """FOOTER_PRESERVE_V1: return the honest footer exactly once if evidence is not confirmed.

    Does not touch other sanitization (violated claims remain removed); only restores the footer
    that _sanitize_say removed, and only if the bundle has no changes and no green test.

    FOOTER_PRESERVE_V2: all variants (canonical, mid-line, bullet, quote, bold, EN) are
    first removed (including decoration, so no leftover "-"/">"/"**"), then exactly one
    canonical footer is added. Therefore multiple calls are idempotent and do not duplicate text.
    """
    try:
        if not footer_preserve_enabled(preserve):
            return new_say
        keep = footer_lines(original_say)
        if not keep:
            return new_say
        if evidence_confirmed(b):
            return new_say
        cur = str(new_say or "")
        cur = FOOTER_LINE_RX.sub("", cur)
        cur = re.sub(r"[ \t]+\n", "\n", cur)
        cur = re.sub(r"\n(?:[ \t]*\n){2,}", "\n\n", cur)
        cur = re.sub(r"[ \t]{2,}", " ", cur).strip()
        tail = keep[0]
        return (cur.rstrip() + "\n\n" + tail) if cur.strip() else tail
    except Exception:
        return new_say


def _sanitize_say(say, violations, b):
    try:
        s = str(say or "")
        pats = []
        for vi in violations:
            _vlow = str(vi or "").lower()
            if ("nema izmjena" in vi) or ("no changes" in _vlow) or ("without changes" in _vlow) or ("ni[sš]ta" in _vlow):
                pats.append(r"(?i)(bez\s+(?:novih\s+)?izmjena|nema\s+(?:novih\s+)?izmjena|"
                            r"nisam\s+(?:ni[sš]ta\s+|nista\s+)?mijenjao|nije\s+bilo\s+izmjena|"
                            r"no\s+changes|without\s+changes|"
                            r"ve[cć]\s+je\s+u\s+(?:fajlu|kodu|repou|repozitoriju|bazi|sistemu)|"
                            r"nema\s+izvr[sš]ene\s+izmjene/provjere|nema\s+dokaza\s+iz\s+alata)")
            elif ("popravku" in vi) or ("fix/change" in _vlow) or ("claims a fix" in _vlow) or ("claims a change" in _vlow):
                pats.append(r"(?i)(popravljen\w*|popravio\s+sam|popravila\s+sam|popravka\s+je|"
                            r"ispravljen\w*|ispravio\s+sam|rije[sš]en\w*|rije[sš]io\s+sam|"
                            r"otklonjen\w*|fixed|solved|implementirao\s+sam|dodao\s+sam|"
                            r"izmijenio\s+sam|napravio\s+sam|uspje[sš]no\s+primijenjen)")
            elif ("testovi prolaze" in vi) or ("tests pass" in _vlow):
                pats.append(r"(?i)(test(?:ovi)?\s+(?:su\s+)?(?:sada\s+)?(?:prolaz\w*|zelen\w*|pass\w*)|"
                            r"svi\s+testovi\s+prolaz\w*|pytest\s+[^\n]{0,60}prolazi|\d+\s+passed)")
        if not pats:
            return s
        pats = [re.sub(r"^\(\?i\)", "", p) for p in pats]
        pats.append(r"(?:Nisam potvrdio:\s*u ovom koraku nema izvr[sš]ene izmjene/provjere[^\n]*)")
        rx = re.compile("|".join("(?:%s)" % p for p in pats), re.I)
        out_lines = []
        for line in s.splitlines():
            if rx.search(line):
                # razdvoji u recenice; zadrzi ciste
                sents = re.split(r"(?<=[.!?])\s+", line)
                keep = [x for x in sents if not rx.search(x)]
                if keep:
                    out_lines.append(" ".join(keep).strip())
            else:
                out_lines.append(line)
        res = "\n".join(out_lines).strip()
        if len(s) >= 300 and len(res) < max(80, int(len(s) * 0.25)):
            # SANITIZE_PRESERVE_V1: claim cleanup must not erase the whole report/answer.
            return s + "\n\n(Napomena: provjera tvrdnji ukazuje da dio izjava nije potvrdjen runtime dokazom.)"
        return res
    except Exception:
        return str(say or "")


def finalize(sid, text, say, trajectory=None, intent=None, persist=True, preserve_footer=None):
    """Final say = evidence block from the bundle + LLM stylization without contradictions.
    Returns (new_say, bundle, violations).

    preserve_footer (FOOTER_PRESERVE_V1): None = auto (default SAFE, keep footer when
    evidence is not confirmed), False = do not return footer, True = return it (unless GAMA_EVIDENCE_FOOTER=0)."""
    try:
        b = get(sid) or new_turn(sid, text, intent)
        if isinstance(intent, dict) and not b.get("intent"):
            b["intent"] = intent.get("kind")
        allow_write = b.get("allow_write")
        if b.get("intent") in ("question", "compare", "research"):
            # EVIDENCE_REAL_WRITE_V1: superadmin/desktop override must not make Q&A prose claim-checked
            allow_write = False
        if isinstance(intent, dict) and "_turnplan_allow_write" in intent:
            allow_write = bool(intent.get("_turnplan_allow_write"))
            try:
                b["allow_write"] = allow_write
                if not allow_write:
                    b["intent"] = str(intent.get("kind") or b.get("intent") or "question")
            except Exception:
                pass
        if allow_write is None and isinstance(intent, dict):
            allow_write = intent.get("allow_write")
        try:
            for t in (trajectory or []):
                if isinstance(t, dict) and t.get("tool") in ("fs_edit", "fs_write", "multi_file_edit",
                                                             "apply_patch", "file_put", "write_file") and t.get("ok"):
                    p = str((t.get("args") or {}).get("path") or "")
                    if p and not any(os.path.abspath(str(e.get("path") or "")) == os.path.abspath(p)
                                     for e in (b.get("edits") or [])):
                        b.setdefault("edits", []).append({
                            "path": p, "sha_before": "", "sha_after": _sha(p), "diffstat": "+?/-?",
                            "tool": str(t.get("tool")), "ts": float(t.get("ts") or time.time()),
                            "status": "traj"})
                if isinstance(t, dict) and t.get("tool") in ("run", "shell", "test_run") and t.get("wrote"):
                    pass
        except Exception:
            pass
        repo = repo_of_bundle(b)
        if repo:
            b["vcs"] = _vcs(repo)
        new_say = str(say or "")
        _footer_src = new_say
        viol = []
        _has_ev = bool(b.get("edits") or (b.get("tests") or {}).get("ran"))
        _lg_ev = "bs"
        try:
            import gama_lang as _GL_ev
            _lg_ev = _GL_ev.detect(str(text or ""), sid=str(sid or "")).get("lang") or "en"
            if str(os.environ.get("GAMA_PROFILE", "") or "").strip().lower() in ("external", "") or str(os.environ.get("GAMA_PUBLIC", "0")).strip().lower() in ("1", "true", "on", "yes"):
                _lg_ev = "en"
        except Exception:
            _lg_ev = "bs"
        if allow_write is not False or _has_ev:
            viol = claim_check(new_say, b)
            blk = summary(b, lang=_lg_ev)
            if viol:
                new_say = _sanitize_say(new_say, viol, b).strip()
                if blk and blk not in new_say:
                    new_say = (blk + ("\n\n" + new_say if new_say else "")).strip()
                if not new_say:
                    new_say = blk or "No changes or green test were recorded in this request."
            elif blk and blk not in new_say:
                # always carries the canonical evidence block at the end for write intents with evidence
                new_say = (new_say.rstrip() + "\n\n" + blk).strip() if new_say else blk
            new_say = restore_footer(new_say, _footer_src, b, preserve_footer)
        b["claims"] = viol
        b["updated"] = time.time()
        _MEM[_sid(sid)] = b
        if persist:
            _save(b)
        return new_say, b, viol
    except Exception:
        return say, (get(sid) or {}), []


def compact(b):
    try:
        if not isinstance(b, dict):
            return {}
        return {
            "turn_id": b.get("turn_id"), "intent": b.get("intent"),
            "allow_write": b.get("allow_write"), "started": b.get("started"),
            "edits": [{"path": e.get("path"), "diffstat": e.get("diffstat"),
                       "tool": e.get("tool"), "status": e.get("status")}
                      for e in (b.get("edits") or [])[:25]],
            "tests": b.get("tests"), "commands": [
                {k: c.get(k) for k in ("cmd", "rc", "ok", "wrote")}
                for c in (b.get("commands") or [])[:25]],
            "failures": (b.get("failures") or [])[:10],
            "vcs": b.get("vcs"), "claims": b.get("claims") or [],
            "base": (b.get("base") or {}),
        }
    except Exception:
        return {}
