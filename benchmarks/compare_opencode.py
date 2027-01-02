#!/usr/bin/env python3
"""Same-model comparison runner: GAMA gamacode_bench vs standalone OpenCode.

Stdlib only. Offline `--dry-run` (the default) validates tasks, checks local
version strings without network access (unless `--check-health` is passed), and
emits a sanitized JSON plan. `--run` requires an explicit model, runs the GAMA
side via benchmarks/gamacode_bench.py, then runs OpenCode per task via the
`opencode` CLI with a scrubbed environment, scores with restored tests, and
emits a sanitized comparison report.

This is NOT a leaderboard or official benchmark: both sides must use the same
tasks and the same explicitly named model, and OpenCode is run standalone via
its CLI rather than through the harness.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gamacode_bench as gb  # noqa: E402

DEFAULT_TASKS = HERE / "tasks.json"
SCHEMA_VERSION = 1
RUNNER_NAME = "benchmarks/compare_opencode.py"
LIMITS = ("not a leaderboard; same tasks/model only; OpenCode run via opencode CLI "
          "standalone; GAMA via gamacode_bench.py")
OPCODE_PROMPT_TEMPLATE = (
    "You are in the local directory: {task_dir}\n"
    "Task: {issue}\n\n"
    "Edit files only inside that directory and verify with: {test_cmd}\n"
    "When done, reply briefly with what changed and whether the tests passed."
)


class CompareError(RuntimeError):
    """Invalid comparison usage or setup error."""


def _sha256_file(path):
    h = hashlib.sha256()
    with open(str(path), "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _redact_argv(argv=None):
    """Return a copy of argv with token/secret option values redacted."""
    raw = list(sys.argv[1:] if argv is None else argv)
    out = []
    i = 0
    while i < len(raw):
        arg = str(raw[i])
        key, eq, _val = arg.partition("=")
        low = key.lower()
        is_secret = ("token" in low) or ("secret" in low) or ("password" in low)
        if is_secret:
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


def _scrub_token(value, token):
    """Recursively replace any exact occurrence of token in report strings."""
    if not token:
        return value
    tok = str(token)
    if isinstance(value, str):
        return value.replace(tok, "[REDACTED]")
    if isinstance(value, list):
        return [_scrub_token(v, tok) for v in value]
    if isinstance(value, dict):
        return {k: _scrub_token(v, tok) for k, v in value.items()}
    return value


def _git_commit():
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(HERE),
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            commit = (r.stdout or "").strip()
            if commit:
                return commit
    except Exception:
        pass
    return None


def _provenance(tasks_path, argv):
    return {
        "runner": RUNNER_NAME,
        "runner_sha256": _sha256_file(pathlib.Path(__file__).resolve()),
        "tasks_sha256": _sha256_file(tasks_path),
        "python": sys.version.split()[0],
        "git_commit": _git_commit(),
        "command": _redact_argv(argv),
    }


def _select_tasks(tasks_path, only=""):
    tasks = gb._load_tasks(tasks_path)
    if only:
        wanted = set(x.strip() for x in str(only).split(",") if x.strip())
        tasks = [t for t in tasks if t.get("id") in wanted]
        if not tasks:
            raise CompareError("--only matched no tasks")
    return tasks


def _resolve_model(args):
    model = (getattr(args, "model", "") or os.environ.get("GAMA_BENCH_MODEL", "") or "").strip()
    return model


def _opencode_version(bin_arg="opencode", timeout=10.0):
    """Check local opencode binary and --version without a shell or network."""
    path = shutil.which(str(bin_arg))
    if not path:
        return {"binary": str(bin_arg), "found": False, "version": None,
                "error": "opencode not found on PATH"}
    try:
        r = subprocess.run([path, "--version"], capture_output=True, text=True,
                           timeout=float(timeout))
    except subprocess.TimeoutExpired:
        return {"binary": str(bin_arg), "found": True, "version": None,
                "error": "opencode --version timed out"}
    except OSError as exc:
        return {"binary": str(bin_arg), "found": True, "version": None,
                "error": "opencode --version failed: %s" % type(exc).__name__}
    text = (r.stdout or r.stderr or "").strip()
    version = text.splitlines()[0].strip() if text else None
    if r.returncode != 0:
        return {"binary": str(bin_arg), "found": True, "version": version,
                "error": "opencode --version exited rc=%s" % r.returncode}
    return {"binary": str(bin_arg), "found": True, "version": version, "error": None}


def _opencode_env(base=None):
    """Sanitized env for OpenCode: keep HOME/XDG/provider keys, strip GAMA/HARNESS secrets."""
    env = dict(os.environ if base is None else base)
    for key in list(env.keys()):
        up = str(key).upper()
        if up.startswith("GAMA_"):
            env.pop(key, None)
            continue
        if up.startswith("HARNESS_"):
            env.pop(key, None)
            continue
        if "HARNESS" in up and any(x in up for x in ("TOKEN", "SECRET", "KEY", "PASS")):
            env.pop(key, None)
    return env


def _build_opencode_argv(opencode_bin, model, prompt, task_root):
    # OpenCode `run` takes the message as a positional argument (no --prompt flag);
    # the task directory is supplied via cwd=task_root by the caller.
    _ = task_root
    return [
        str(opencode_bin),
        "run",
        "--standalone",
        "--auto",
        "--model",
        str(model),
        str(prompt),
    ]


def _build_gama_argv(tasks_path, model, out_path, url, token, only="",
                     timeout=180.0, test_timeout=30.0, permission_mode=None):
    argv = [
        sys.executable,
        str(HERE / "gamacode_bench.py"),
        "--tasks", str(tasks_path),
        "--model", str(model),
        "--out", str(out_path),
        "--sanitize-out",
        "--url", str(url),
        "--token", str(token),
        "--timeout", str(timeout),
        "--test-timeout", str(test_timeout),
    ]
    if only:
        argv += ["--only", str(only)]
    if permission_mode is not None:
        argv += ["--permission-mode", str(permission_mode)]
    return argv


def _classify_opencode_error(stderr, stdout):
    low = ((stderr or "") + "\n" + (stdout or ""))[:6000].lower()
    auth_hints = ("auth", "unauthorized", "not logged", "login required", "api key",
                  "api_key", "credential", "401", "403", "forbidden")
    if any(h in low for h in auth_hints):
        return "opencode_auth_error"
    return "opencode_exit"


def _run_group(argv, cwd=None, timeout=180.0, env=None):
    """Run argv with process-group termination on timeout; return (rc, out, err, timed_out).
    Raises FileNotFoundError/OSError from Popen for caller classification."""
    proc = subprocess.Popen(
        argv, cwd=str(cwd) if cwd is not None else None,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, errors="replace", env=env, shell=False,
        start_new_session=(os.name == "posix"))
    try:
        out, err = proc.communicate(timeout=float(timeout))
        return proc.returncode, out or "", err or "", False
    except subprocess.TimeoutExpired:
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
            out, err = proc.communicate(timeout=1.0)
        except subprocess.TimeoutExpired:
            try:
                if os.name == "posix":
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                else:
                    proc.kill()
            except Exception:
                pass
            try:
                out, err = proc.communicate(timeout=2.0)
            except Exception:
                out, err = "", ""
        return 124, out or "", err or "", True


def run_opencode_task(task, opencode_path, model, timeout=180.0, test_timeout=30.0,
                      keep=False):
    """Run one task with OpenCode, verify baseline, then score restored tests."""
    tid = str(task["id"])
    row = {"id": tid, "title": task.get("title") or "", "status": "error", "wall_ms": 0}
    root = pathlib.Path(tempfile.mkdtemp(prefix="opencode-bench-%s-" % tid))
    os.chmod(str(root), 0o700)
    score_root = None
    try:
        gb._prepare(task, root)
        baseline = gb._run_tests(task, root, timeout=test_timeout)
        row["baseline_rc"] = baseline["rc"]
        if baseline["rc"] == 0 or baseline.get("timeout") or baseline["rc"] != 1:
            row["status"] = "invalid_baseline"
            row["error_kind"] = "invalid_baseline"
            row["error_stage"] = "baseline"
            row["error"] = "baseline rc=%s (expected test failure rc=1)" % baseline["rc"]
            return row
        prompt = gb._build_prompt(task, root)
        argv = _build_opencode_argv(opencode_path, model, prompt, root)
        t0 = time.perf_counter()
        try:
            oc_rc, oc_out, oc_err, oc_timed_out = _run_group(
                argv, cwd=str(root), timeout=float(timeout), env=_opencode_env())
        except FileNotFoundError:
            row["wall_ms"] = int(round((time.perf_counter() - t0) * 1000))
            row["status"] = "error"
            row["error_kind"] = "opencode_not_found"
            row["error_stage"] = "agent"
            row["error"] = "opencode binary not found"
            return row
        except OSError as exc:
            row["wall_ms"] = int(round((time.perf_counter() - t0) * 1000))
            row["status"] = "error"
            row["error_kind"] = "opencode_launch_error"
            row["error_stage"] = "agent"
            row["error"] = "opencode launch failed: %s" % type(exc).__name__
            return row
        row["wall_ms"] = int(round((time.perf_counter() - t0) * 1000))
        if oc_timed_out:
            row["status"] = "timeout"
            row["error_kind"] = "opencode_timeout"
            row["error_stage"] = "agent"
            row["error"] = "opencode timed out after %ss" % timeout
            return row
        row["opencode_rc"] = oc_rc
        if oc_rc != 0:
            row["status"] = "error"
            row["error_kind"] = _classify_opencode_error(oc_err, oc_out)
            row["error_stage"] = "agent"
            row["error"] = "opencode exited rc=%s" % oc_rc
            return row
        score_root, restored, skipped = gb._build_score_root(task, root)
        if restored:
            row["restored_tests"] = restored
        if skipped:
            row["skipped_files"] = skipped
        after = gb._run_tests(task, score_root, timeout=test_timeout)
        row["after_rc"] = after["rc"]
        if after["rc"] == 0:
            row["status"] = "passed"
        else:
            row["status"] = "failed"
            row["error_kind"] = "test_timeout" if after.get("timeout") else "test_failure"
            row["error_stage"] = "test"
            row["error"] = "tests failed after opencode run (rc=%s)" % after["rc"]
        return row
    except Exception as exc:
        row["status"] = "error"
        row["error_kind"] = "setup_error"
        row["error_stage"] = "setup"
        row["error"] = type(exc).__name__
        return row
    finally:
        if not keep:
            if score_root is not None:
                shutil.rmtree(str(score_root), ignore_errors=True)
            shutil.rmtree(str(root), ignore_errors=True)
        else:
            row["dir"] = str(root)
            if score_root is not None:
                row["score_dir"] = str(score_root)


def _run_gama_side(tasks, tasks_path, model, out_path, url, token, args):
    gama_out = out_path
    argv = _build_gama_argv(
        tasks_path, model, gama_out, url, token,
        only=getattr(args, "only", ""),
        timeout=getattr(args, "timeout", 180.0),
        test_timeout=getattr(args, "test_timeout", 30.0),
        permission_mode=getattr(args, "permission_mode", None),
    )
    overall = max(60.0, len(tasks) * (
        float(getattr(args, "timeout", 180.0))
        + 2.0 * float(getattr(args, "test_timeout", 30.0)) + 15.0))
    info = {
        "exit_code": None,
        "wall_ms": 0,
        "error": None,
        "command": _redact_argv(argv),
        "report": None,
    }
    t0 = time.perf_counter()
    try:
        g_rc, _g_out, _g_err, g_timed_out = _run_group(argv, timeout=overall)
        if g_timed_out:
            info["error"] = "gamacode_bench.py timed out after %ss" % round(overall, 1)
        else:
            info["exit_code"] = g_rc
    except FileNotFoundError:
        info["error"] = "gamacode_bench.py invocation failed: command not found"
    except OSError as exc:
        info["error"] = "gamacode_bench.py invocation failed: %s" % type(exc).__name__
    info["wall_ms"] = int(round((time.perf_counter() - t0) * 1000))
    if pathlib.Path(gama_out).exists():
        try:
            with open(str(gama_out), "r", encoding="utf-8") as fh:
                rep = json.load(fh)
            if isinstance(rep, dict):
                rep = gb.sanitize_report(rep)
                info["report"] = rep
            else:
                info["error"] = info["error"] or "gamacode_bench report was not a JSON object"
        except Exception as exc:
            info["error"] = info["error"] or "cannot read gama report: %s" % type(exc).__name__
    elif info["error"] is None:
        info["error"] = "gama report missing after bench invocation"
    return info


def _summarize_opencode(rows, wall_ms):
    p = f = e = t = inv = 0
    for row in rows:
        st = row.get("status")
        if st == "passed":
            p += 1
        elif st == "failed":
            f += 1
        elif st == "invalid_baseline":
            inv += 1
        elif st == "timeout":
            t += 1
        else:
            e += 1
    valid = p + f + e + t
    return {
        "passed": p, "failed": f, "errors": e, "timeouts": t, "invalid": inv,
        "valid": valid, "pass_rate": round(p / valid, 4) if valid else 0.0,
        "wall_ms": int(wall_ms),
    }


def _summarize_gama(rows, report, wall_ms):
    if isinstance(report, dict) and isinstance(report.get("summary"), dict):
        s = report["summary"]
        return {
            "passed": int(s.get("passed", 0) or 0),
            "failed": int(s.get("failed", 0) or 0),
            "errors": int(s.get("errors", 0) or 0),
            "invalid": int(s.get("invalid", 0) or 0),
            "valid": int(s.get("valid", 0) or 0),
            "pass_rate": s.get("pass_rate", 0.0),
            "wall_ms": int(wall_ms),
        }
    p = f = e = inv = 0
    for row in rows:
        st = row.get("status") if isinstance(row, dict) else "error"
        if st == "passed":
            p += 1
        elif st == "failed":
            f += 1
        elif st == "invalid_baseline":
            inv += 1
        else:
            e += 1
    valid = p + f + e
    return {
        "passed": p, "failed": f, "errors": e, "invalid": inv, "valid": valid,
        "pass_rate": round(p / valid, 4) if valid else 0.0, "wall_ms": int(wall_ms),
    }


def _dry_run_plan(args, raw_argv):
    tasks = _select_tasks(args.tasks, getattr(args, "only", ""))
    model = _resolve_model(args)
    suite = gb._load_suite(args.tasks)
    warnings = []
    model_label = model if model else "(default)"
    if not model:
        warnings.append("model not explicit; pass --model or set GAMA_BENCH_MODEL so both "
                        "sides are compared with the same explicit model")
    versions = _opencode_version(getattr(args, "opencode_bin", "opencode") or "opencode")
    if not versions.get("found"):
        warnings.append("opencode binary not found on PATH; --run will record opencode errors")
    elif versions.get("error"):
        warnings.append(versions["error"])
    gama_health = {"checked": False}
    if getattr(args, "check_health", False):
        token = args.token or os.environ.get("GAMA_BENCH_TOKEN") or \
            os.environ.get("GAMA_HARNESS_TOKEN") or ""
        try:
            health = gb._http_json(
                args.url, "/health", token=token, timeout=10,
                allow_remote_insecure=bool(getattr(args, "allow_remote_insecure", False)))
            if isinstance(health, dict):
                gama_health = {"checked": True, "ok": bool(health.get("ok", True)),
                               "ver": health.get("ver"), "build": health.get("build")}
            else:
                gama_health = {"checked": True, "ok": False, "err": "non-dict health response"}
        except Exception as exc:
            gama_health = {"checked": True, "ok": False,
                           "err": str(exc)[:200]}
    tasks_plan = []
    for t in tasks:
        tasks_plan.append({
            "id": str(t["id"]),
            "title": str(t.get("title") or ""),
            "test_cmd": [str(x) for x in t["test_cmd"]],
            "prompt_template": gb._build_prompt(t, "{task_dir}"),
        })
    plan = {
        "schema_version": SCHEMA_VERSION,
        "mode": "dry-run",
        "suite": "%s-vs-opencode" % suite,
        "limits": LIMITS,
        "model": model_label,
        "warnings": warnings,
        "versions": {
            "opencode": versions.get("version"),
            "python": sys.version.split()[0],
            "opencode_found": bool(versions.get("found")),
            "opencode_error": versions.get("error"),
        },
        "gama_health": gama_health,
        "commands": {
            "gama_bench_template": [
                "python3", "benchmarks/gamacode_bench.py",
                "--tasks", "{tasks}", "--model", model_label,
                "--out", "{gama_out}", "--sanitize-out",
                "--url", "{url}", "--token", "[REDACTED]",
            ],
            "opencode_task_template": [
                "{opencode}", "run", "--standalone", "--auto",
                "--model", model_label, "{prompt}",
            ],
            "opencode_prompt_template": OPCODE_PROMPT_TEMPLATE,
        },
        "count": len(tasks_plan),
        "tasks": tasks_plan,
        "provenance": _provenance(args.tasks, raw_argv),
    }
    token = args.token or ""
    return _scrub_token(plan, token)


def compare_run(args, raw_argv):
    tasks = _select_tasks(args.tasks, getattr(args, "only", ""))
    model = _resolve_model(args)
    if not model:
        raise CompareError("--run requires an explicit model (--model or GAMA_BENCH_MODEL)")
    token = args.token or os.environ.get("GAMA_BENCH_TOKEN") or \
        os.environ.get("GAMA_HARNESS_TOKEN") or ""
    start_iso = datetime.now(timezone.utc).isoformat()
    t_all = time.perf_counter()
    tmp_root = pathlib.Path(tempfile.mkdtemp(prefix="compare-opencode-"))
    os.chmod(str(tmp_root), 0o700)
    gama_out = tmp_root / "gama.json"
    gama_info = None
    opencode_rows = []
    try:
        print("[compare] running GAMA bench side for %d task(s)" % len(tasks), file=sys.stderr)
        gama_info = _run_gama_side(tasks, args.tasks, model, gama_out,
                                   args.url, token, args)
        opencode_version = _opencode_version(
            getattr(args, "opencode_bin", "opencode") or "opencode")
        opencode_bin = shutil.which(str(getattr(args, "opencode_bin", "opencode") or "opencode"))
        oc_timeout = (args.opencode_timeout if getattr(args, "opencode_timeout", None) is not None
                      else args.timeout)
        oc_t0 = time.perf_counter()
        for task in tasks:
            tid = str(task["id"])
            if not opencode_bin:
                print("[compare] opencode missing; skipping %s" % tid, file=sys.stderr)
                row = {
                    "id": tid, "title": task.get("title") or "",
                    "status": "error", "wall_ms": 0,
                    "error_kind": "opencode_not_found", "error_stage": "agent",
                    "error": "opencode binary not found on PATH",
                }
            else:
                print("[compare] running OpenCode task %s" % tid, file=sys.stderr)
                row = run_opencode_task(
                    task, opencode_bin, model, timeout=oc_timeout,
                    test_timeout=args.test_timeout, keep=args.keep)
            opencode_rows.append(row)
        oc_wall = int(round((time.perf_counter() - oc_t0) * 1000))
    finally:
        if not args.keep:
            shutil.rmtree(str(tmp_root), ignore_errors=True)

    gama_rep = gama_info.get("report") if isinstance(gama_info, dict) else None
    gama_rows_by_id = {}
    if isinstance(gama_rep, dict) and isinstance(gama_rep.get("results"), list):
        for row in gama_rep["results"]:
            if isinstance(row, dict) and row.get("id") is not None:
                gama_rows_by_id[str(row["id"])] = row
    merged = []
    gama_rows_for_summary = []
    for task, oc_row in zip(tasks, opencode_rows):
        tid = str(task["id"])
        g_row = gama_rows_by_id.get(tid)
        if g_row is None:
            g_row = {
                "id": tid, "title": task.get("title") or "", "status": "error",
                "error_kind": "missing_gama_result", "error_stage": "gama",
                "error": "no GAMA result for task",
            }
        gama_rows_for_summary.append(g_row)
        merged.append({
            "id": tid,
            "title": task.get("title") or "",
            "gama": g_row,
            "opencode": oc_row,
        })
    gama_wall = gama_rep.get("duration_ms") if isinstance(gama_rep, dict) else None
    if not isinstance(gama_wall, (int, float)):
        gama_wall = gama_info.get("wall_ms", 0) if isinstance(gama_info, dict) else 0
    gama_summary = _summarize_gama(gama_rows_for_summary, gama_rep, gama_wall)
    oc_summary = _summarize_opencode(opencode_rows, oc_wall)
    warnings = []
    if not opencode_version.get("found"):
        warnings.append("opencode binary not found on PATH")
    elif opencode_version.get("error"):
        warnings.append(opencode_version["error"])
    gama_ok = (
        isinstance(gama_rep, dict)
        and gama_rep.get("complete") is True
        and gama_info.get("exit_code") == 0
        and not gama_info.get("error")
        and gama_summary["passed"] == len(tasks)
        and gama_summary["failed"] == 0
        and gama_summary["errors"] == 0
        and gama_summary["invalid"] == 0
    )
    oc_ok = (
        oc_summary["passed"] == len(tasks)
        and oc_summary["failed"] == 0
        and oc_summary["errors"] == 0
        and oc_summary["timeouts"] == 0
        and oc_summary["invalid"] == 0
    )
    success = bool(gama_ok and oc_ok)
    report = {
        "schema_version": SCHEMA_VERSION,
        "mode": "run",
        "suite": "%s-vs-opencode" % gb._load_suite(args.tasks),
        "started_at": start_iso,
        "duration_ms": int(round((time.perf_counter() - t_all) * 1000)),
        "complete": True,
        "success": success,
        "model": model,
        "limits": LIMITS,
        "warnings": warnings,
        "provenance": _provenance(args.tasks, raw_argv),
        "versions": {
            "opencode": opencode_version.get("version"),
            "python": sys.version.split()[0],
            "opencode_found": bool(opencode_version.get("found")),
            "opencode_error": opencode_version.get("error"),
        },
        "summary": {
            "task_count": len(tasks),
            "gama": gama_summary,
            "opencode": oc_summary,
        },
        "gama": {
            "exit_code": gama_info.get("exit_code"),
            "wall_ms": gama_info.get("wall_ms", 0),
            "error": gama_info.get("error"),
            "command": gama_info.get("command"),
        },
        "results": merged,
    }
    if args.keep:
        report["tmp_dir"] = str(tmp_root)
    report = _scrub_token(report, token)
    return report, (0 if success else 1)


def _write_json(path, obj):
    out = pathlib.Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(out))


def _print_run_summary(report):
    s = report["summary"]
    print("COMPARE suite=%s model=%s complete=%s success=%s duration_ms=%d" % (
        report.get("suite"), report.get("model"), report.get("complete"),
        report.get("success"), report.get("duration_ms", 0)))
    print("GAMA     passed=%d failed=%d errors=%d invalid=%d pass_rate=%.1f%% wall_ms=%d" % (
        s["gama"]["passed"], s["gama"]["failed"], s["gama"]["errors"],
        s["gama"]["invalid"], 100.0 * s["gama"]["pass_rate"], s["gama"]["wall_ms"]))
    print("OPENCODE passed=%d failed=%d errors=%d timeouts=%d invalid=%d pass_rate=%.1f%% wall_ms=%d" % (
        s["opencode"]["passed"], s["opencode"]["failed"], s["opencode"]["errors"],
        s["opencode"]["timeouts"], s["opencode"]["invalid"],
        100.0 * s["opencode"]["pass_rate"], s["opencode"]["wall_ms"]))
    for row in report.get("results", []):
        print("  %-18s gama=%-16s opencode=%-16s opencode_ms=%s" % (
            row.get("id"), row.get("gama", {}).get("status"),
            row.get("opencode", {}).get("status"),
            row.get("opencode", {}).get("wall_ms")))
    print("LIMITS: %s" % report.get("limits"))


def _build_parser():
    ap = argparse.ArgumentParser(
        description="Same-model local comparison: GAMA bench vs standalone OpenCode "
                    "(not a leaderboard)")
    ap.add_argument("--tasks", default=str(DEFAULT_TASKS))
    ap.add_argument("--only", default="", help="comma-separated task ids")
    ap.add_argument("--model", default=os.environ.get("GAMA_BENCH_MODEL", ""),
                    help="explicit model used for options on both sides "
                         "(default: GAMA_BENCH_MODEL or empty)")
    ap.add_argument("--url", default=os.environ.get("GAMA_HARNESS_URL", "http://127.0.0.1:7125"))
    ap.add_argument("--token", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--dry-run", action="store_true",
                    help="offline sanitized JSON plan (default when --run is absent)")
    ap.add_argument("--run", action="store_true",
                    help="run GAMA side and OpenCode side")
    ap.add_argument("--check-health", action="store_true",
                    help="opt-in GAMA /health check during dry-run (network)")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--timeout", type=float, default=180.0,
                    help="seconds per GAMA /chat task and default per OpenCode task")
    ap.add_argument("--test-timeout", type=float, default=30.0)
    ap.add_argument("--opencode-timeout", type=float, default=None)
    ap.add_argument("--opencode-bin", default="opencode")
    ap.add_argument("--permission-mode", default=None)
    ap.add_argument("--allow-remote-insecure", action="store_true")
    return ap


def main(argv=None):
    raw = list(sys.argv[1:] if argv is None else argv)
    args = _build_parser().parse_args(raw)
    if args.run and args.dry_run:
        print("COMPARE ERROR: choose either --run or --dry-run", file=sys.stderr)
        return 2
    try:
        if not args.run:
            plan = _dry_run_plan(args, raw)
            if args.out:
                _write_json(args.out, plan)
            sys.stdout.write(json.dumps(plan, ensure_ascii=False, indent=2) + "\n")
            return 0
        report, code = compare_run(args, raw)
        if args.out:
            _write_json(args.out, report)
        if args.json:
            sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        else:
            _print_run_summary(report)
        return code
    except (CompareError, gb.BenchError, OSError, ValueError) as exc:
        print("COMPARE ERROR: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
