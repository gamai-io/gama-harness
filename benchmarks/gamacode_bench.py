#!/usr/bin/env python3
"""GAMACODE reproducible local coding benchmark (stdlib only).

Runs a small fixed suite of self-contained Python repair tasks against a
running GAMACODE harness over its HTTP API. Each task starts in a fresh
private temp directory, verifies that its tests fail first, asks the agent
to fix the issue, scores in a fresh copy with original tests restored, and
writes a JSON report.

This is a transparent, reproducible smoke benchmark - not a leaderboard.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_TASKS = HERE / "tasks.json"
SUITE = "local-coding-v1"
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
BLOCKLIST_NAMES = {"sitecustomize.py", "usercustomize.py", "conftest.py", "pytest.py",
                   "unittest.py", "pytest.ini", "tox.ini", "setup.cfg"}
MAX_FILE_BYTES = 1024 * 1024
MAX_COPY_FILES = 200
RUNNER_NAME = "benchmarks/gamacode_bench.py"
USAGE_TOTAL_KEYS = ("prompt_tokens", "completion_tokens", "total_tokens", "cache_hit_tokens", "cost_usd")
USAGE_DEFAULT_KEYS = ("prompt_tokens", "completion_tokens", "total_tokens", "cost_usd")
SANITIZE_ROW_KEYS = ("reply_excerpt", "failure_out", "failure_err", "error",
                     "baseline_err", "baseline_out", "after_out", "after_err", "tests_tampered")


def _sha256_file(path):
    try:
        h = hashlib.sha256()
        with open(str(path), "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def _sanitize_argv(argv=None, sanitize=False):
    raw = list(sys.argv[1:] if argv is None else argv)
    out = []
    i = 0
    secret_prefixes = ("--u", "--ou") if sanitize else ()
    while i < len(raw):
        arg = str(raw[i])
        key, eq, _val = arg.partition("=")
        if key.startswith("--tok"):
            if eq:
                out.append(key + "=[REDACTED]")
            else:
                out.append(arg)
                if i + 1 < len(raw):
                    out.append("[REDACTED]")
                    i += 1
            i += 1
            continue
        if sanitize and any(key.startswith(_pfx) for _pfx in secret_prefixes):
            if eq:
                out.append(key + "=[REDACTED]")
            else:
                out.append(arg)
                if i + 1 < len(raw):
                    out.append("[REDACTED]")
                    i += 1
            i += 1
            continue
        out.append(arg)
        i += 1
    return out


def _provenance(tasks_path, argv=None):
    runner_path = pathlib.Path(__file__).resolve()
    tasks_file = pathlib.Path(tasks_path) if tasks_path else DEFAULT_TASKS
    git_commit = None
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(HERE),
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            commit = (r.stdout or "").strip()
            if commit:
                git_commit = commit
    except Exception:
        git_commit = None
    return {
        "runner": RUNNER_NAME,
        "runner_sha256": _sha256_file(runner_path),
        "tasks_sha256": _sha256_file(tasks_file),
        "python": sys.version.split()[0],
        "git_commit": git_commit,
        "command": _sanitize_argv(argv),
    }


def _aggregate_usage(results):
    totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "cost_usd": 0.0}
    seen_cache = False
    for row in results or []:
        if not isinstance(row, dict):
            continue
        usage = row.get("usage")
        if not isinstance(usage, dict):
            continue
        for key in USAGE_TOTAL_KEYS:
            if key not in usage:
                continue
            val = usage[key]
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                continue
            if key not in totals:
                totals[key] = 0.0 if key == "cost_usd" else 0
            totals[key] += val
            if key == "cache_hit_tokens":
                seen_cache = True
    if not seen_cache:
        totals.pop("cache_hit_tokens", None)
    return totals


def sanitize_report(rep):
    out = copy.deepcopy(rep)
    if not isinstance(out, dict):
        return out
    server = out.get("server")
    if isinstance(server, dict):
        server.pop("url", None)
        server.pop("health", None)
    prov = out.get("provenance")
    if isinstance(prov, dict) and isinstance(prov.get("command"), list):
        prov["command"] = _sanitize_argv(prov.get("command"), sanitize=True)
    results = out.get("results")
    if isinstance(results, list):
        for row in results:
            if isinstance(row, dict):
                for key in SANITIZE_ROW_KEYS:
                    row.pop(key, None)
    out["sanitized"] = True
    return out


class BenchError(RuntimeError):
    """Benchmark failure with machine-readable classification."""

    def __init__(self, message, kind="error", http_status=None, path=None, timeout=False):
        super().__init__(message)
        self.kind = kind
        self.http_status = http_status
        self.path = path
        self.timeout = bool(timeout)


class _SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    """Block cross-origin redirects so a token is never forwarded to another host."""

    def __init__(self, base_url):
        super().__init__()
        u = urllib.parse.urlsplit(str(base_url or ""))
        self._origin = (u.scheme.lower(), (u.hostname or "").lower(), u.port or (443 if u.scheme == "https" else 80))

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            nu = urllib.parse.urlsplit(urllib.parse.urljoin(req.full_url, str(newurl)))
            origin = (nu.scheme.lower(), (nu.hostname or "").lower(),
                      nu.port or (443 if nu.scheme == "https" else 80))
        except Exception:
            raise urllib.error.HTTPError(req.full_url, code, "invalid redirect", headers, fp)
        if origin != self._origin:
            raise urllib.error.HTTPError(req.full_url, code, "cross-origin redirect blocked", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _is_loopback(host):
    return (host or "").lower() in LOOPBACK


def _check_url(url, allow_remote_insecure=False):
    u = urllib.parse.urlsplit(str(url or ""))
    if u.scheme not in ("http", "https") or not u.hostname:
        raise BenchError("URL must be http(s): %r" % (url,))
    host = u.hostname.lower()
    if u.scheme == "http" and host not in LOOPBACK and not allow_remote_insecure:
        raise BenchError("refusing to send token over plain http to non-loopback host %s (use https or --allow-remote-insecure)" % host)
    return str(url).rstrip("/")


def _load_tasks(path=None):
    with open(str(path or DEFAULT_TASKS), "r", encoding="utf-8") as fh:
        data = json.load(fh)
    tasks = data.get("tasks") if isinstance(data, dict) else data
    if not isinstance(tasks, list) or not tasks:
        raise BenchError("tasks file has no tasks list")
    out = []
    seen = set()
    for item in tasks:
        if not isinstance(item, dict):
            raise BenchError("task must be an object")
        tid = str(item.get("id") or "").strip()
        if not tid or tid in seen:
            raise BenchError("task id missing or duplicate: %r" % (tid,))
        seen.add(tid)
        files = item.get("files")
        if not isinstance(files, dict) or not files:
            raise BenchError("task %s has no files" % tid)
        for rel, content in files.items():
            if not isinstance(rel, str) or not isinstance(content, str):
                raise BenchError("task %s has non-string file entry" % tid)
            pp = pathlib.PurePosixPath(rel)
            wp = pathlib.PureWindowsPath(rel)
            if pp.is_absolute() or wp.is_absolute() or ".." in pp.parts or ".." in wp.parts:
                raise BenchError("task %s has unsafe file path: %s" % (tid, rel))
        if not isinstance(item.get("test_cmd"), list) or not item["test_cmd"]:
            raise BenchError("task %s has no test_cmd" % tid)
        cmd = [str(x) for x in item["test_cmd"]]
        if cmd[0] != "{python}" or len(cmd) < 2:
            raise BenchError("task %s test_cmd must start with {python} and a script" % tid)
        if any(x.startswith("-") or ".." in pathlib.PurePosixPath(x).parts or ".." in pathlib.PureWindowsPath(x).parts for x in cmd[1:]):
            raise BenchError("task %s test_cmd contains unsafe args" % tid)
        if cmd[-1] not in files:
            raise BenchError("task %s test script %r is not in files" % (tid, cmd[-1]))
        if not str(item.get("issue") or "").strip():
            raise BenchError("task %s has no issue" % tid)
        out.append(item)
    return out


def _load_suite(path=None):
    """Read optional top-level suite string from a tasks document, else default SUITE."""
    try:
        with open(str(path or DEFAULT_TASKS), "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return SUITE
    if isinstance(data, dict) and isinstance(data.get("suite"), str):
        suite = data["suite"].strip()
        if suite:
            return suite
    return SUITE


def _test_cmd(task):
    # -I -s isolates from PYTHON* env/user site; -B avoids writing __pycache__.
    return [str(sys.executable), "-E", "-s", "-B"] + [str(x) for x in task["test_cmd"][1:]]


def _cmd_display(task):
    return "python3 -E -s -B " + " ".join(str(x) for x in task["test_cmd"][1:])


def _http_json(base_url, path, token="", method="GET", body=None, timeout=120.0, allow_remote_insecure=False):
    base = _check_url(base_url, allow_remote_insecure)
    data = None
    headers = {"Accept": "application/json", "User-Agent": "gamacode-bench/1"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["X-Token"] = str(token)
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SameOriginRedirect(base))
    try:
        with opener.open(req, timeout=float(timeout)) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        raise BenchError("HTTP %s %s: %s" % (exc.code, path, detail or exc.reason),
                         kind="http_error", http_status=exc.code, path=path)
    except BenchError:
        raise
    except Exception as exc:
        reason = getattr(exc, "reason", None)
        is_timeout = isinstance(exc, (TimeoutError, socket.timeout)) or isinstance(reason, (TimeoutError, socket.timeout)) or "timed out" in str(exc).lower()
        raise BenchError("request failed %s: %s" % (path, exc),
                         kind="timeout" if is_timeout else "transport_error",
                         path=path, timeout=is_timeout)
    try:
        parsed = json.loads(raw)
    except Exception:
        raise BenchError("non-JSON response from %s: %s" % (path, raw[:200]))
    return parsed


def _safe_write(root, rel, content):
    root_r = root.resolve()
    dest = (root / pathlib.PurePosixPath(rel))
    try:
        dest_r = dest.resolve()
        dest_r.relative_to(root_r)
    except Exception:
        raise BenchError("unsafe task path: %s" % rel)
    if dest.is_symlink():
        raise BenchError("symlink in task path: %s" % rel)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(str(content), encoding="utf-8")


def _prepare(task, root):
    for rel, content in task["files"].items():
        _safe_write(root, rel, content)


def _clean_env():
    env = {}
    for k in ("PATH", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP"):
        if k in os.environ:
            env[k] = os.environ[k]
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _run_tests(task, root, timeout=30.0):
    cmd = _test_cmd(task)
    try:
        r = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True,
                           timeout=float(timeout), env=_clean_env(), start_new_session=True)
        return {"rc": r.returncode, "out": (r.stdout or "")[-4000:], "err": (r.stderr or "")[-4000:], "timeout": False}
    except subprocess.TimeoutExpired:
        return {"rc": 124, "out": "", "err": "test timeout after %ss" % timeout, "timeout": True}
    except Exception as exc:
        return {"rc": 125, "out": "", "err": str(exc)[:500], "timeout": False}


def _build_prompt(task, root):
    return (
        "You are in the local directory: {root}\n"
        "Task: {issue}\n\n"
        "Edit files only inside that directory and verify with: {cmd}\n"
        "When done, reply briefly with what changed and whether the tests passed."
    ).format(root=str(root), issue=str(task["issue"]).strip(), cmd=_cmd_display(task))


def _extract_usage(resp):
    out = {}
    if not isinstance(resp, dict):
        return out
    u = resp.get("usage")
    if isinstance(u, dict):
        for k in ("prompt_tokens", "completion_tokens", "total_tokens", "input_tokens", "output_tokens",
                  "cost_usd", "cost", "cache_hit_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
            if k in u and isinstance(u[k], (int, float)):
                out[k] = u[k]
    for k in ("cost_usd", "elapsed_ms"):
        if k in resp and isinstance(resp[k], (int, float)) and k not in out:
            out[k] = resp[k]
    return out


def _is_test_rel(rel):
    name = pathlib.PurePosixPath(str(rel)).name
    return name.startswith("test_") or name.endswith("_test.py")


def _build_score_root(task, agent_root):
    """Fresh copy: original tests + agent's regular non-test files, skipping symlinks/blocklist."""
    score_root = pathlib.Path(tempfile.mkdtemp(prefix="gamacode-bench-score-"))
    os.chmod(str(score_root), 0o700)
    _prepare(task, score_root)
    restored = []
    skipped = []
    originals = {str(k): str(v) for k, v in task["files"].items()}
    copied = 0
    root_r = agent_root.resolve()
    for dirpath, dirnames, filenames in os.walk(str(agent_root), followlinks=False):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".venv")]
        for fn in filenames:
            fp = pathlib.Path(dirpath) / fn
            relp = fp.relative_to(agent_root)
            rel = relp.as_posix()
            name = fp.name
            if fp.is_symlink():
                skipped.append(rel)
                continue
            if _is_test_rel(rel) or name in BLOCKLIST_NAMES or name.endswith((".pyc", ".pyo")):
                continue
            try:
                if fp.stat().st_size > MAX_FILE_BYTES:
                    skipped.append(rel)
                    continue
                if copied >= MAX_COPY_FILES:
                    skipped.append(rel)
                    break
                target = score_root / relp
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.is_symlink():
                    skipped.append(rel)
                    continue
                target.write_bytes(fp.read_bytes())
                copied += 1
            except Exception:
                skipped.append(rel)
                continue
    # Restore ALL original test files (and any deleted original non-test? no, deleted app is failure).
    for rel, content in originals.items():
        if _is_test_rel(rel):
            dest = score_root / pathlib.PurePosixPath(rel)
            try:
                cur = dest.read_text(encoding="utf-8") if dest.exists() and not dest.is_symlink() else None
            except Exception:
                cur = None
            if cur != content:
                if dest.is_symlink():
                    dest.unlink()
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")
                restored.append(rel)
    # Detect agent test edits even when originals were unchanged in score copy.
    for rel, content in originals.items():
        if _is_test_rel(rel) and rel not in restored:
            try:
                cur = (agent_root / pathlib.PurePosixPath(rel)).read_text(encoding="utf-8")
            except Exception:
                cur = None
            if cur != content:
                restored.append(rel)
    return score_root, restored, skipped


def _error_kind_for(exc, default="error"):
    kind = getattr(exc, "kind", None) or default
    path = getattr(exc, "path", None) or ""
    if kind == "timeout":
        return "chat_timeout" if path == "/chat" else "request_timeout"
    if kind in ("http_error", "transport_error", "protocol_error"):
        return kind
    return kind if kind != "error" else default


def _health_summary(health):
    if not isinstance(health, dict):
        return {"ok": False, "err": "non-dict health response"}
    return health


def run_benchmark(args):
    tasks = _load_tasks(args.tasks)
    suite = _load_suite(args.tasks)
    if args.only:
        wanted = set(x.strip() for x in args.only.split(",") if x.strip())
        tasks = [t for t in tasks if t.get("id") in wanted]
        if not tasks:
            raise BenchError("--only matched no tasks")
    if args.list:
        for t in tasks:
            print("%-18s %s" % (t["id"], t.get("title") or ""))
        return 0

    base_url = _check_url(args.url, args.allow_remote_insecure)
    token = args.token or os.environ.get("GAMA_BENCH_TOKEN") or os.environ.get("GAMA_HARNESS_TOKEN") or ""
    health = {}
    try:
        health = _http_json(base_url, "/health", token=token, timeout=15,
                            allow_remote_insecure=args.allow_remote_insecure)
        health = _health_summary(health)
    except Exception as exc:
        if args.require_health:
            raise
        health = {"ok": False, "err": str(exc)[:200]}

    run_id = uuid.uuid4().hex[:8]
    started = datetime.now(timezone.utc).isoformat()
    t_all = time.perf_counter()
    results = []
    passed = failed = invalid = errors = 0

    def _counts():
        p = f = inv = err = 0
        for r in results:
            st = r.get("status")
            if st == "passed": p += 1
            elif st == "failed": f += 1
            elif st == "invalid_baseline": inv += 1
            else: err += 1
        return p, f, inv, err

    def _report(final=False):
        p, f, inv, err = _counts()
        total = p + f + err
        error_kinds = {}
        for row in results:
            k = row.get("error_kind")
            if k:
                error_kinds[k] = error_kinds.get(k, 0) + 1
        rep = {
            "schema_version": 1,
            "suite": suite,
            "run_id": run_id,
            "started_at": started,
            "duration_ms": int(round((time.perf_counter() - t_all) * 1000)),
            "complete": bool(final),
            "server": {"url": base_url, "version": health.get("ver"), "build": health.get("build"), "health": health},
            "config": {"model": args.model or None, "tool_mode": args.tool_mode,
                       "permission_mode": args.permission_mode, "timeout_s": args.timeout,
                       "shared_dir": bool(args.shared_dir)},
            "summary": {"passed": p, "failed": f, "errors": err, "invalid": inv,
                        "valid": total, "pass_rate": round(p / total, 4) if total else 0.0,
                        "error_kinds": error_kinds, "usage_totals": _aggregate_usage(results)},
            "provenance": _provenance(args.tasks, argv=getattr(args, "_argv", None)),
            "results": results,
        }
        return rep

    def _write_report(final=False):
        if not args.out:
            return
        rep = _report(final)
        if getattr(args, "sanitize_out", False):
            rep = sanitize_report(rep)
        out = pathlib.Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(out.suffix + ".tmp")
        tmp.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(str(tmp), str(out))

    print("GAMACODE bench suite=%s server=%s ver=%s build=%s mode=%s" % (
        suite, base_url, health.get("ver"), health.get("build"), args.permission_mode))
    for task in tasks:
        tid = str(task["id"])
        root = pathlib.Path(tempfile.mkdtemp(prefix="gamacode-bench-%s-" % tid))
        os.chmod(str(root), 0o777 if args.shared_dir else 0o700)
        row = {"id": tid, "title": task.get("title") or "", "status": "error"}
        score_root = None
        try:
            _prepare(task, root)
            baseline = _run_tests(task, root, timeout=args.test_timeout)
            row["baseline_rc"] = baseline["rc"]
            if baseline["rc"] == 0:
                row["status"] = "invalid_baseline"
                row["error"] = "baseline tests already pass"
                row["error_kind"] = "invalid_baseline"
                row["error_stage"] = "baseline"
                results.append(row)
                print("[invalid] %-18s baseline tests already pass" % tid)
                _write_report()
                continue
            if baseline.get("timeout") or baseline["rc"] != 1:
                row["status"] = "invalid_baseline"
                row["error"] = "baseline rc=%s (expected test failure rc=1)%s" % (
                    baseline["rc"], " timeout" if baseline.get("timeout") else "")
                row["error_kind"] = "invalid_baseline"
                row["error_stage"] = "baseline"
                row["baseline_err"] = (baseline.get("err") or "")[-800:]
                results.append(row)
                print("[invalid] %-18s baseline rc=%s" % (tid, baseline["rc"]))
                _write_report()
                continue
            sid = ("bench-%s-%s" % (run_id, tid))[:64]
            if args.permission_mode:
                mr = _http_json(base_url, "/permissions/mode", token=token, method="POST",
                                body={"sid": sid, "mode": args.permission_mode},
                                timeout=15, allow_remote_insecure=args.allow_remote_insecure)
                if not (isinstance(mr, dict) and mr.get("ok")):
                    raise BenchError("could not set permission mode for %s: %r" % (tid, mr))
            payload = {"text": _build_prompt(task, root), "sid": sid}
            if args.model:
                payload["model"] = args.model
            if args.tool_mode:
                payload["tool_mode"] = args.tool_mode
            t0 = time.perf_counter()
            chat_failed = False
            try:
                resp = _http_json(base_url, "/chat", token=token, method="POST", body=payload,
                                  timeout=args.timeout, allow_remote_insecure=args.allow_remote_insecure)
                if not isinstance(resp, dict):
                    raise BenchError("non-object /chat response", kind="protocol_error", path="/chat")
                row["chat_ok"] = bool(resp.get("ok", True))
                row["reply_excerpt"] = str((resp or {}).get("say") or "")[:1200]
                row["usage"] = _extract_usage(resp)
                _gate = str(resp.get("gate") or "").strip()
                if _gate:
                    row["gate"] = _gate
                if resp.get("tests_tampered"):
                    row["tests_tampered"] = str(resp.get("tests_tampered"))[:300]
                if not row["chat_ok"]:
                    chat_failed = True
                    if _gate == "test_tampered":
                        row["error_kind"] = "test_tampered"
                        row["error"] = "harness gate test_tampered: %s" % str(resp.get("tests_tampered") or "")[:200]
                    elif _gate == "test_failed":
                        row["error_kind"] = "test_failed"
                        row["error"] = "harness gate test_failed: %s" % str(resp.get("err") or resp.get("say") or "")[:200]
                    else:
                        row["error_kind"] = "chat_ok_false"
                        row["error"] = "chat returned ok=false%s: %s" % (
                            (" gate=" + _gate) if _gate else "",
                            str(resp.get("err") or resp.get("say") or "")[:300])
                    row["error_stage"] = "chat"
            except Exception as exc:
                row["chat_ok"] = False
                row["error"] = str(exc)[:500]
                row["error_kind"] = _error_kind_for(exc, default="transport_error")
                row["error_stage"] = "chat"
                if row["error_kind"] == "chat_timeout":
                    row["chat_timeout"] = True
                if getattr(exc, "http_status", None) is not None:
                    row["http_status"] = exc.http_status
                chat_failed = True
                try:  # best-effort stop so the server-side turn does not keep editing
                    _http_json(base_url, "/stop", token=token, method="POST", body={"sid": sid},
                               timeout=10, allow_remote_insecure=args.allow_remote_insecure)
                    row["stop_sent"] = True
                except Exception:
                    row["stop_sent"] = False
                resp = None
            row["agent_ms"] = int(round((time.perf_counter() - t0) * 1000))
            if chat_failed:
                row["status"] = "error"
                results.append(row)
                print("[error:%s] %-18s %s" % (row.get("error_kind") or "error", tid, str(row.get("error") or "")[:100]))
                _write_report()
                continue
            score_root, restored, skipped = _build_score_root(task, root)
            if restored:
                row["restored_tests"] = restored
            if skipped:
                row["skipped_files"] = skipped
            after = _run_tests(task, score_root, timeout=args.test_timeout)
            row["after_rc"] = after["rc"]
            if after["rc"] == 0:
                row["status"] = "passed"
            else:
                row["status"] = "failed"
                row["error_kind"] = "test_timeout" if after.get("timeout") else "test_failure"
                row["error_stage"] = "test"
                row["error"] = "tests failed after agent turn (rc=%s)" % after["rc"]
                row["failure_out"] = (after.get("out") or "")[-1200:]
                row["failure_err"] = (after.get("err") or "")[-1200:]
            results.append(row)
            print("[%s] %-18s %dms" % (row["status"], tid, row["agent_ms"]))
            _write_report()
        except Exception as exc:
            row["status"] = "error"
            row["error"] = str(exc)[:500]
            row["error_kind"] = _error_kind_for(exc, default="setup_error")
            row["error_stage"] = "setup"
            if getattr(exc, "http_status", None) is not None:
                row["http_status"] = exc.http_status
            results.append(row)
            print("[error:%s] %-18s %s" % (row["error_kind"], tid, row["error"]))
            _write_report()
        finally:
            if not args.keep:
                if score_root is not None:
                    shutil.rmtree(str(score_root), ignore_errors=True)
                shutil.rmtree(str(root), ignore_errors=True)
            else:
                row["dir"] = str(root)
                if score_root is not None:
                    row["score_dir"] = str(score_root)

    rep = _report(final=True)
    if args.out:
        _write_report(final=True)
    print("SUMMARY passed=%d failed=%d errors=%d invalid=%d pass_rate=%.1f%% duration_ms=%d" % (
        rep["summary"]["passed"], rep["summary"]["failed"], rep["summary"]["errors"],
        rep["summary"]["invalid"], 100.0 * rep["summary"]["pass_rate"], rep["duration_ms"]))
    if args.json:
        print(json.dumps(rep["summary"], ensure_ascii=False))
    return 0 if (rep["summary"]["failed"] == 0 and rep["summary"]["errors"] == 0 and rep["summary"]["invalid"] == 0) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run the GAMACODE reproducible local coding benchmark")
    ap.add_argument("--url", default=os.environ.get("GAMA_HARNESS_URL", "http://127.0.0.1:7125"))
    ap.add_argument("--token", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("--tool-mode", default="code")
    ap.add_argument("--permission-mode", default="yolo",
                    help="per-session permission mode (default yolo for unattended bench runs; use '' to skip)")
    ap.add_argument("--tasks", default=str(DEFAULT_TASKS))
    ap.add_argument("--only", default="", help="comma-separated task ids")
    ap.add_argument("--timeout", type=float, default=180.0, help="seconds per /chat task")
    ap.add_argument("--test-timeout", type=float, default=30.0)
    ap.add_argument("--out", default="", help="write JSON report to this path")
    ap.add_argument("--sanitize-out", action="store_true",
                    help="remove server url/health and raw output excerpts from the written report")
    ap.add_argument("--keep", action="store_true", help="keep task temp directories")
    ap.add_argument("--shared-dir", action="store_true",
                    help="chmod task dirs 0777 so a harness running as another OS user can edit them (less isolated)")
    ap.add_argument("--list", action="store_true", help="list tasks and exit")
    ap.add_argument("--json", action="store_true", help="print summary JSON")
    ap.add_argument("--require-health", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--allow-remote-insecure", action="store_true", help="allow token over non-loopback http (lab only)")
    args = ap.parse_args(argv)
    args._argv = list(sys.argv[1:] if argv is None else argv)
    try:
        return run_benchmark(args)
    except BenchError as exc:
        print("BENCH ERROR: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
