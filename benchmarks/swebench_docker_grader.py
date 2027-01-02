#!/usr/bin/env python3
"""SWE-bench Verified mini20 official Docker harness cross-check helper (stdlib only).

This is an honest planning/wrapper tool for running the *official* SWE-bench
evaluation harness (`python -m swebench.harness.run_evaluation`) against a
predictions JSONL file. It validates the local manifest and predictions, checks
local prerequisites (Docker CLI/daemon, importable `swebench` package, disk
space), and either emits a sanitized plan (`--dry-run`, default) or invokes the
official harness with streams captured to a bounded tail.

It never produces its own scores and never claims leaderboard results. The
official grader requires the `swebench` Python package (`pip install swebench`),
Docker with a working daemon, and network access to pull datasets/images.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_MANIFEST = HERE / "swebench_verified_mini20.json"
DEFAULT_SPECS = HERE / "swebench_env_specs.json"
DEFAULT_REPORT_DIR = HERE / "results"
SUITE = "swebench-verified-mini20-official-docker-crosscheck"
SCHEMA_VERSION = 1
DATASET_DEFAULT = "princeton-nlp/SWE-bench_Verified"
LIMITS = ("official SWE-bench Docker harness cross-check plan; not a leaderboard; "
          "official grader requires swebench package + Docker images + network")
INSTALL_HINT = "pip install swebench"
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,199}$")
RUN_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
DATASET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*)?$")
ENV_SECRET_MARKERS = ("TOKEN", "SECRET", "PASSWORD", "PASSWD", "API_KEY", "APIKEY",
                      "PRIVATE", "CREDENTIAL", "LLM_KEY", "SESSION_KEY")
SECRET_NAME_RE = re.compile(
    r"(?i)((?:token|secret|password|passwd|api[_-]?key)\s*[:=]\s*)(\S+)")
FLAG_TOKEN_RE = re.compile(r"(?i)(--?tok\w*(?:=|\s+))(\S+)")
TAIL_BYTES = 4096


class GraderError(ValueError):
    """Invalid manifest, predictions, or arguments."""


def _validate_instance_id(value, label="instance_id"):
    if not isinstance(value, str):
        raise GraderError("%s must be a string" % label)
    if not value or value != value.strip() or ".." in value or "/" in value \
            or "\\" in value or any(ord(ch) < 32 or ord(ch) == 127 for ch in value) \
            or not ID_RE.match(value):
        raise GraderError("unsafe %s: %r" % (label, value))
    return value


def load_manifest_info(path):
    p = pathlib.Path(path)
    try:
        raw = p.read_text(encoding="utf-8")
        data = json.loads(raw)
    except OSError as exc:
        raise GraderError("cannot read manifest %s: %s" % (p, exc))
    except json.JSONDecodeError as exc:
        raise GraderError("manifest is not valid JSON: %s" % exc)
    if isinstance(data, dict):
        meta = data
        instances = data.get("instances")
    elif isinstance(data, list):
        meta = {"dataset": None, "split": None}
        instances = data
    else:
        raise GraderError("manifest must be a JSON object or instances list")
    if not isinstance(instances, list) or not instances:
        raise GraderError("manifest must contain a non-empty instances list")
    ids = []
    seen = set()
    for idx, inst in enumerate(instances):
        if not isinstance(inst, dict):
            raise GraderError("manifest instance %d must be an object" % idx)
        iid = _validate_instance_id(inst.get("instance_id"),
                                    "manifest instance_id at %d" % idx)
        if iid in seen:
            raise GraderError("duplicate manifest instance_id: %r" % iid)
        seen.add(iid)
        ids.append(iid)
    return {
        "path": str(p),
        "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "dataset": meta.get("dataset"),
        "split": meta.get("split"),
        "count": len(ids),
        "instance_ids_sha256": hashlib.sha256(
            json.dumps(sorted(ids)).encode("utf-8")).hexdigest(),
    }, ids


def _count_specs(path=DEFAULT_SPECS):
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except Exception:
        return 0
    if isinstance(data, dict):
        for key in ("instances", "specs"):
            if isinstance(data.get(key), dict):
                return len(data[key])
        return len(data)
    return 0


def load_predictions(path, manifest_ids, require_patches=False, allow_unknown=False):
    p = pathlib.Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise GraderError("cannot read predictions %s: %s" % (p, exc))
    manifest_set = set(manifest_ids)
    rows = []
    seen = set()
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise GraderError("predictions line %d is not valid JSON: %s" % (lineno, exc))
        if not isinstance(obj, dict):
            raise GraderError("predictions line %d must be a JSON object" % lineno)
        iid = _validate_instance_id(obj.get("instance_id"),
                                    "predictions instance_id at line %d" % lineno)
        if iid in seen:
            raise GraderError("duplicate predictions instance_id %r at line %d" % (iid, lineno))
        seen.add(iid)
        model_name = obj.get("model_name_or_path")
        if not isinstance(model_name, str) or not model_name.strip():
            raise GraderError("predictions line %d: model_name_or_path must be a non-empty string"
                              % lineno)
        patch = obj.get("model_patch")
        if not isinstance(patch, str):
            raise GraderError("predictions line %d: model_patch must be a string" % lineno)
        if require_patches and not patch.strip():
            raise GraderError("predictions line %d: empty model_patch for %s "
                              "(--require-patches)" % (lineno, iid))
        rows.append({
            "instance_id": iid,
            "model_name_or_path": model_name,
            "model_patch": patch,
        })
    unknown = [r["instance_id"] for r in rows if r["instance_id"] not in manifest_set]
    if unknown and not allow_unknown:
        raise GraderError("unknown instance_id(s) not in manifest: %s" % ", ".join(unknown))
    missing_patches = [r["instance_id"] for r in rows if not r["model_patch"].strip()]
    info = {
        "path": str(p),
        "count": len(rows),
        "instance_ids": [r["instance_id"] for r in rows],
        "model_names": sorted({r["model_name_or_path"] for r in rows}),
        "missing_patches": missing_patches,
        "unknown": unknown,
    }
    return info, rows


def _clean_env():
    env = {}
    for key, value in os.environ.items():
        up = str(key).upper()
        if up.startswith("GAMA"):
            continue
        if any(marker in up for marker in ENV_SECRET_MARKERS):
            continue
        env[key] = value
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    return env


def _sanitize_text(text, limit=TAIL_BYTES):
    if not text:
        return ""
    s = str(text)
    secrets = []
    for key, value in os.environ.items():
        up = str(key).upper()
        if (up.startswith("GAMA") or any(m in up for m in ENV_SECRET_MARKERS)):
            val = str(value)
            if len(val) >= 4:
                secrets.append(val)
    for secret in sorted(set(secrets), key=len, reverse=True):
        s = s.replace(secret, "[REDACTED]")
    s = FLAG_TOKEN_RE.sub(r"\1[REDACTED]", s)
    s = SECRET_NAME_RE.sub(r"\1[REDACTED]", s)
    return s[-limit:]


def _run_cmd(argv, timeout=10.0, env=None):
    try:
        r = subprocess.run([str(a) for a in argv], capture_output=True, text=True,
                           errors="replace", timeout=float(timeout),
                           env=env if env is not None else _clean_env())
    except FileNotFoundError:
        return {"rc": 127, "out": "", "err": "command not found: %s" % argv[0],
                "error": "not_found"}
    except subprocess.TimeoutExpired:
        return {"rc": 124, "out": "", "err": "timeout after %ss" % timeout,
                "error": "timeout"}
    except OSError as exc:
        return {"rc": 126, "out": "", "err": str(exc), "error": "os_error"}
    return {"rc": r.returncode, "out": r.stdout or "", "err": r.stderr or "",
            "error": None}


def check_docker(env=None):
    env = env if env is not None else _clean_env()
    ver = _run_cmd(["docker", "--version"], timeout=10, env=env)
    available = ver["rc"] == 0
    info = {
        "available": bool(available),
        "version": _sanitize_text(ver["out"].strip(), 300) if available else None,
        "daemon_ok": False,
    }
    if not available:
        detail = (ver["err"] or ver["out"] or ver.get("error") or "docker unavailable").strip()
        info["error"] = _sanitize_text(detail, 300)
        return info
    inf = _run_cmd(["docker", "info"], timeout=10, env=env)
    info["daemon_ok"] = inf["rc"] == 0
    if not info["daemon_ok"]:
        detail = (inf["err"] or inf["out"] or inf.get("error") or "docker info failed").strip()
        info["error"] = _sanitize_text(detail, 300)
    return info


def check_swebench(env=None):
    env = env if env is not None else _clean_env()
    code = (
        "import json\n"
        "import swebench\n"
        "ver = None\n"
        "try:\n"
        "    import importlib.metadata as m\n"
        "    ver = m.version('swebench')\n"
        "except Exception:\n"
        "    ver = getattr(swebench, '__version__', None) or None\n"
        "print(json.dumps({'version': ver}))\n"
    )
    res = _run_cmd([sys.executable, "-c", code], timeout=15, env=env)
    installed = res["rc"] == 0
    out = {
        "installed": bool(installed),
        "version": None,
    }
    if installed:
        try:
            data = json.loads((res["out"] or "").strip().splitlines()[-1])
            if isinstance(data, dict):
                out["version"] = data.get("version")
        except Exception:
            out["version"] = None
    else:
        detail = (res["err"] or res["out"] or res.get("error") or "import failed").strip()
        out["error"] = _sanitize_text(detail, 300)
    return out


def check_disk(path=HERE):
    try:
        usage = shutil.disk_usage(str(path))
    except OSError as exc:
        return {"path": str(path), "error": _sanitize_text(str(exc), 300)}
    return {
        "path": str(path),
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "free_bytes": usage.free,
        "free_gb": round(usage.free / float(1024 ** 3), 2),
    }


def build_official_template(dataset=DATASET_DEFAULT):
    return [
        "python3", "-m", "swebench.harness.run_evaluation",
        "--dataset_name", dataset,
        "--predictions_path", "{predictions}",
        "--max_workers", "{workers}",
        "--run_id", "{run_id}",
        "--instance_ids", "...",
    ]


def _build_notes():
    return [
        "Dry-run only validates local inputs/tools and prints a plan; it does not "
        "execute the official harness or produce scores.",
        "Official scoring requires the `swebench` Python package (`pip install swebench`), "
        "a working Docker daemon, and network access to download datasets/images.",
        "Any official results must come from the `swebench.harness.run_evaluation` output; "
        "this helper never fabricates scores or leaderboard claims.",
        "Subprocesses run with a scrubbed environment (GAMA*/token-like variables removed).",
    ]


def build_plan(manifest_path, predictions_path=None, require_patches=False,
               allow_unknown=False, dataset_name=DATASET_DEFAULT,
               workers=4, run_id="", env=None):
    env = env if env is not None else _clean_env()
    manifest_info, manifest_ids = load_manifest_info(manifest_path)
    if predictions_path:
        pred_info, _rows = load_predictions(
            predictions_path, manifest_ids, require_patches=require_patches,
            allow_unknown=allow_unknown)
    else:
        pred_info = {
            "path": None,
            "count": 0,
            "instance_ids": [],
            "model_names": [],
            "missing_patches": [],
            "unknown": [],
        }
    plan = {
        "schema_version": SCHEMA_VERSION,
        "mode": "dry-run",
        "suite": SUITE,
        "limits": LIMITS,
        "manifest": manifest_info,
        "specs_count": _count_specs(),
        "predictions": pred_info,
        "docker": check_docker(env=env),
        "swebench": check_swebench(env=env),
        "disk": check_disk(),
        "commands": {
            "official_template": build_official_template(dataset_name),
            "install_hint": INSTALL_HINT,
        },
        "notes": _build_notes(),
    }
    return plan


def _write_json_atomic(path, obj):
    out = pathlib.Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=out.name + ".", suffix=".tmp",
                                    dir=str(out.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(tmp_name, str(out))
        tmp_name = None
    finally:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def _read_tail(path, max_bytes=TAIL_BYTES):
    try:
        size = os.path.getsize(str(path))
        with open(str(path), "rb") as fh:
            if size > max_bytes:
                fh.seek(size - max_bytes)
            data = fh.read(max_bytes)
        return data.decode("utf-8", "replace")
    except OSError:
        return ""


def _parse_only(only):
    if not only:
        return []
    items = sorted({x.strip() for x in str(only).split(",") if x.strip()})
    for item in items:
        _validate_instance_id(item, "only instance_id")
    return items


def run_grader(manifest_path, predictions_path, run_id, max_workers=4,
               report_dir=None, out_path=None, timeout=3600.0,
               dataset_name=DATASET_DEFAULT, only=None, require_patches=False,
               allow_unknown=False):
    if not isinstance(run_id, str) or not RUN_ID_RE.match(run_id):
        raise GraderError("unsafe run_id (must match %s): %r" % (RUN_ID_RE.pattern, run_id))
    if not isinstance(max_workers, int) or isinstance(max_workers, bool) or max_workers < 1:
        raise GraderError("max_workers must be a positive integer")
    if not isinstance(dataset_name, str) or not DATASET_RE.match(dataset_name):
        raise GraderError("unsafe dataset name: %r" % (dataset_name,))
    try:
        timeout = float(timeout)
    except Exception:
        raise GraderError("timeout must be a number")
    if timeout <= 0:
        raise GraderError("timeout must be positive")
    manifest_info, manifest_ids = load_manifest_info(manifest_path)
    pred_info, rows = load_predictions(
        predictions_path, manifest_ids, require_patches=require_patches,
        allow_unknown=allow_unknown)
    only_ids = _parse_only(only)
    if only_ids:
        known = set(manifest_ids)
        unknown = [i for i in only_ids if i not in known]
        if unknown and not allow_unknown:
            raise GraderError("unknown --only instance_id(s): %s" % ", ".join(unknown))

    pred_abs = os.path.abspath(str(predictions_path))
    report_p = pathlib.Path(out_path) if out_path else (
        pathlib.Path(report_dir) if report_dir else DEFAULT_REPORT_DIR
    ) / ("docker-grader-%s.json" % run_id)
    report_p.parent.mkdir(parents=True, exist_ok=True)

    env = _clean_env()
    docker_info = check_docker(env=env)
    swe_info = check_swebench(env=env)
    argv = [
        sys.executable, "-m", "swebench.harness.run_evaluation",
        "--dataset_name", dataset_name,
        "--predictions_path", pred_abs,
        "--max_workers", str(max_workers),
        "--run_id", run_id,
    ]
    if only_ids:
        argv += ["--instance_ids"] + only_ids

    pre_errors = []
    if not swe_info.get("installed"):
        pre_errors.append(("swebench_not_installed",
                           "swebench package is not importable; run `pip install swebench`"))
    if not docker_info.get("available"):
        pre_errors.append(("docker_unavailable",
                           "docker CLI is not available: %s" % (docker_info.get("error") or "")))
    elif not docker_info.get("daemon_ok"):
        pre_errors.append(("docker_daemon_unavailable",
                           "docker daemon is not reachable: %s" % (docker_info.get("error") or "")))
    if pre_errors:
        kind, message = pre_errors[0]
        report = {
            "schema_version": SCHEMA_VERSION,
            "mode": "run",
            "suite": SUITE,
            "run_id": run_id,
            "dataset_name": dataset_name,
            "manifest": manifest_info,
            "predictions": {
                "path": pred_abs,
                "count": pred_info["count"],
                "instance_ids": pred_info["instance_ids"],
                "model_names": pred_info["model_names"],
                "missing_patches": pred_info["missing_patches"],
                "unknown": pred_info["unknown"],
            },
            "docker": docker_info,
            "swebench": swe_info,
            "command": argv,
            "complete": False,
            "exit_code": None,
            "timed_out": False,
            "timeout_s": timeout,
            "wall_ms": 0,
            "error_kind": kind,
            "error": message,
            "error_kinds": [k for k, _m in pre_errors],
            "limits": LIMITS,
            "notes": _build_notes(),
            "sanitized": True,
        }
        _write_json_atomic(report_p, report)
        report["report_path"] = str(report_p)
        return report, 1

    fd, log_name = tempfile.mkstemp(prefix=".swebench-docker-", suffix=".log",
                                    dir=str(report_p.parent))
    t0 = time.perf_counter()
    timed_out = False
    exit_code = None
    try:
        with os.fdopen(fd, "wb") as log_fh:
            try:
                proc = subprocess.Popen(
                    argv, stdout=log_fh, stderr=subprocess.STDOUT,
                    env=env, start_new_session=True, close_fds=True)
            except OSError as exc:
                exit_code = 127
                log_fh.write(("failed to start: %s\n" % exc).encode("utf-8", "replace"))
                proc = None
            if proc is not None:
                try:
                    proc.wait(timeout=timeout)
                    exit_code = proc.returncode
                except subprocess.TimeoutExpired:
                    timed_out = True
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                    except Exception:
                        try:
                            proc.terminate()
                        except Exception:
                            pass
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(proc.pid, signal.SIGKILL)
                        except Exception:
                            try:
                                proc.kill()
                            except Exception:
                                pass
                        try:
                            proc.wait(timeout=10)
                        except Exception:
                            pass
                    exit_code = 124
        wall_ms = int(round((time.perf_counter() - t0) * 1000))
        tail = _sanitize_text(_read_tail(log_name), TAIL_BYTES)
    finally:
        try:
            os.unlink(log_name)
        except OSError:
            pass
    report = {
        "schema_version": SCHEMA_VERSION,
        "mode": "run",
        "suite": SUITE,
        "run_id": run_id,
        "dataset_name": dataset_name,
        "manifest": manifest_info,
        "predictions": {
            "path": pred_abs,
            "count": pred_info["count"],
            "instance_ids": pred_info["instance_ids"],
            "model_names": pred_info["model_names"],
            "missing_patches": pred_info["missing_patches"],
            "unknown": pred_info["unknown"],
        },
        "docker": docker_info,
        "swebench": swe_info,
        "command": argv,
        "complete": True,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "timeout_s": timeout,
        "wall_ms": wall_ms,
        "output_tail": tail,
        "limits": LIMITS,
        "notes": _build_notes(),
        "sanitized": True,
    }
    _write_json_atomic(report_p, report)
    report["report_path"] = str(report_p)
    rc = 0 if (exit_code == 0 and not timed_out) else 1
    return report, rc


def main(argv=None):
    argv_list = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(
        description="Plan/run official SWE-bench Docker harness cross-check (not a leaderboard)")
    ap.add_argument("--manifest", default=str(DEFAULT_MANIFEST),
                    help="path to manifest JSON (default: benchmarks/swebench_verified_mini20.json)")
    ap.add_argument("--predictions", default="", help="SWE-bench predictions JSONL path")
    ap.add_argument("--require-patches", action="store_true",
                    help="reject predictions rows with empty model_patch")
    ap.add_argument("--allow-unknown", action="store_true",
                    help="allow prediction instance_ids not present in the manifest")
    ap.add_argument("--dry-run", action="store_true",
                    help="emit sanitized plan JSON without executing (default)")
    ap.add_argument("--run", action="store_true", help="run official SWE-bench harness")
    ap.add_argument("--run-id", default="", help="official harness --run_id (safe id)")
    ap.add_argument("--max-workers", type=int, default=4)
    ap.add_argument("--dataset-name", default=DATASET_DEFAULT)
    ap.add_argument("--report-dir", default="", help="directory for run report JSON")
    ap.add_argument("--out", default="", help="explicit report/plan JSON path")
    ap.add_argument("--timeout", type=float, default=3600.0,
                    help="seconds before killing the official harness process group")
    ap.add_argument("--only", default="", help="comma-separated instance_ids for --run")
    ap.add_argument("--json", action="store_true", help="emit JSON output (always on)")
    args = ap.parse_args(argv_list)

    try:
        if args.run:
            if not args.predictions:
                raise GraderError("--run requires --predictions PATH")
            if not args.run_id:
                raise GraderError("--run requires --run-id ID")
            report, rc = run_grader(
                args.manifest, args.predictions, args.run_id,
                max_workers=args.max_workers,
                report_dir=args.report_dir or None,
                out_path=args.out or None,
                timeout=args.timeout,
                dataset_name=args.dataset_name,
                only=args.only or None,
                require_patches=args.require_patches,
                allow_unknown=args.allow_unknown,
            )
            sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
            return rc
        plan = build_plan(
            args.manifest,
            predictions_path=args.predictions or None,
            require_patches=args.require_patches,
            allow_unknown=args.allow_unknown,
            dataset_name=args.dataset_name,
            workers=args.max_workers,
        )
        text = json.dumps(plan, ensure_ascii=False, indent=2) + "\n"
        if args.out:
            _write_json_atomic(args.out, plan)
        sys.stdout.write(text)
        return 0
    except (GraderError, OSError, ValueError) as exc:
        print("SWEBENCH DOCKER GRADER ERROR: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
