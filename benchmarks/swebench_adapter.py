#!/usr/bin/env python3
"""SWE-bench Verified mini20 adapter (stdlib only).

Offline dry-run/list mode validates the local manifest and emits a
deterministic report about which instances would be prepared.

Live mode is a local host-venv grader approximation: it clones each instance's
base commit from GitHub, creates a per-instance `uv` virtualenv, installs the
configured packages, validates that the hidden FAIL_TO_PASS tests fail before
any agent change (then resets the repository clean), asks a running GAMA
harness to fix the issue, extracts the agent patch, restores hidden test files
from the base commit and runs the hidden tests. It is NOT the official
SWE-bench Docker harness and is not a leaderboard.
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
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_MANIFEST = HERE / "swebench_verified_mini20.json"
env_specs_path = HERE / "swebench_env_specs.json"
SUITE = "swebench-verified-mini20"
SCHEMA_VERSION = 1
LIMITS = "offline dry-run only; not a leaderboard"
LIVE_LIMITS = ("local host-venv grader approximation; not official SWE-bench Docker harness; "
               "not a leaderboard")
RUNNER_NAME = "benchmarks/swebench_adapter.py"

REQUIRED_STRING_FIELDS = ("instance_id", "repo", "base_commit", "problem_statement", "test_patch", "patch")
REQUIRED_LIST_FIELDS = ("FAIL_TO_PASS", "PASS_TO_PASS")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,199}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
EXCLUDED_PATCH_PARTS = {".venv", "__pycache__", ".pytest_cache"}
DIFF_GIT_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
PYTEST_SUMMARY_RE = {
    "passed": re.compile(r"(\d+) passed"),
    "failed": re.compile(r"(\d+) failed"),
    "errors": re.compile(r"(\d+) errors?"),
}


class ManifestError(ValueError):
    """Invalid SWE-bench manifest or adapter usage."""


class _LiveHTTPError(Exception):
    def __init__(self, message, kind="transport_error", http_status=None):
        super().__init__(message)
        self.kind = kind
        self.http_status = http_status


class _SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, url):
        u = urllib.parse.urlsplit(url)
        self._origin = (u.scheme.lower(), (u.hostname or "").lower(),
                        u.port or (443 if u.scheme == "https" else 80))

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


def _validate_instance_id(instance_id):
    if not isinstance(instance_id, str):
        raise ManifestError("instance_id must be a string")
    if not instance_id or instance_id != instance_id.strip():
        raise ManifestError("instance_id must be non-empty without surrounding whitespace: %r" % (instance_id,))
    if ".." in instance_id or "/" in instance_id or "\\" in instance_id:
        raise ManifestError("unsafe instance_id: %r" % (instance_id,))
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in instance_id):
        raise ManifestError("unsafe instance_id: %r" % (instance_id,))
    if not ID_RE.match(instance_id):
        raise ManifestError("unsafe instance_id: %r" % (instance_id,))
    return instance_id


def _validate_instances(instances):
    if not isinstance(instances, list) or not instances:
        raise ManifestError("manifest must contain a non-empty instances list")
    seen = set()
    for idx, inst in enumerate(instances):
        if not isinstance(inst, dict):
            raise ManifestError("instance %d must be an object" % idx)
        for field in REQUIRED_STRING_FIELDS:
            if field not in inst:
                raise ManifestError("instance %d missing required field %s" % (idx, field))
            if not isinstance(inst[field], str):
                raise ManifestError("instance %d field %s must be a string" % (idx, field))
            if not inst[field].strip():
                raise ManifestError("instance %d field %s must be non-empty" % (idx, field))
        iid = _validate_instance_id(inst["instance_id"])
        if iid in seen:
            raise ManifestError("duplicate instance_id: %r" % (iid,))
        seen.add(iid)
        for field in REQUIRED_LIST_FIELDS:
            if field not in inst:
                raise ManifestError("instance %s missing required field %s" % (iid, field))
            value = inst[field]
            if not isinstance(value, list):
                raise ManifestError("instance %s field %s must be a list" % (iid, field))
            if any(not isinstance(item, str) for item in value):
                raise ManifestError("instance %s field %s must contain strings" % (iid, field))
        if not inst["FAIL_TO_PASS"]:
            raise ManifestError("instance %s FAIL_TO_PASS must be non-empty" % iid)
    return instances


def _load_manifest_data(path):
    p = pathlib.Path(path)
    try:
        with open(str(p), "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise ManifestError("cannot read manifest %s: %s" % (p, exc))
    except json.JSONDecodeError as exc:
        raise ManifestError("manifest is not valid JSON: %s" % (exc,))
    if isinstance(data, dict):
        meta = data
        instances = data.get("instances")
    elif isinstance(data, list):
        meta = {"dataset": None, "split": None}
        instances = data
    else:
        raise ManifestError("manifest must be a JSON object or instances list")
    return meta, _validate_instances(instances)


def load_manifest(path):
    """Load and validate a manifest, returning its list of instances."""
    _meta, instances = _load_manifest_data(path)
    return instances


def build_prompt(instance):
    """Deterministic prompt with only public task fields (no hidden tests/solution)."""
    repo = instance["repo"]
    base_commit = instance["base_commit"]
    problem = instance["problem_statement"]
    return (
        "You are fixing a real repository issue.\n\n"
        "Repository: {repo}\n"
        "Base commit: {base_commit}\n\n"
        "Problem statement:\n{problem}\n\n"
        "Make the minimal code change to resolve the issue in the repository at the "
        "base commit. Do not inspect or alter hidden tests. When done, summarize the change."
    ).format(repo=repo, base_commit=base_commit, problem=problem)


def build_live_prompt(instance, repo_dir, venv_python):
    """Deterministic live prompt using only public fields (never hidden tests/gold)."""
    repo = instance["repo"]
    base_commit = instance["base_commit"]
    problem = instance["problem_statement"]
    return (
        "You are fixing a real repository issue in a local checkout.\n\n"
        "Repository: {repo}\n"
        "Repository path: {repo_dir}\n"
        "Base commit: {base_commit}\n"
        "Python executable: {venv_python}\n\n"
        "The repository at the path above is already checked out at the base commit. "
        "Use the Python executable listed above (for example with -m pytest) to run code and checks. "
        "Edit files only inside that repository path.\n\n"
        "Problem statement:\n{problem}\n\n"
        "Make the minimal code change to resolve the issue. Do not inspect or alter hidden tests. "
        "When done, summarize the change briefly."
    ).format(repo=repo, repo_dir=str(repo_dir), base_commit=base_commit,
             venv_python=str(venv_python), problem=problem)


def _parse_only(only):
    if only is None:
        return None
    if isinstance(only, str):
        items = [x.strip() for x in only.split(",") if x.strip()]
    else:
        items = [str(x).strip() for x in only if str(x).strip()]
    return sorted(set(items))


def dry_run_report(source, only=None):
    """Return a JSON-able deterministic offline dry-run report.

    `source` may be a manifest path, a manifest dict, or an instances list.
    """
    if isinstance(source, (str, pathlib.Path)):
        manifest, instances = _load_manifest_data(source)
    elif isinstance(source, dict):
        manifest = source
        instances = _validate_instances(source.get("instances"))
    elif isinstance(source, list):
        manifest = {"dataset": None, "split": None}
        instances = _validate_instances(source)
    else:
        raise ManifestError("dry_run_report requires path, dict, or instances list")
    wanted = _parse_only(only)
    if wanted is not None:
        by_id = {inst["instance_id"]: inst for inst in instances}
        unknown = [x for x in wanted if x not in by_id]
        if unknown:
            raise ManifestError("unknown instance_id(s): %s" % ", ".join(unknown))
        selected = [inst for inst in instances if inst["instance_id"] in set(wanted)]
    else:
        selected = list(instances)
    ids = sorted(inst["instance_id"] for inst in selected)
    ids_hash = hashlib.sha256(json.dumps(ids).encode("utf-8")).hexdigest()
    rows = []
    for inst in selected:
        rows.append({
            "instance_id": inst["instance_id"],
            "repo": inst["repo"],
            "base_commit": inst["base_commit"],
            "f2p_count": len(inst["FAIL_TO_PASS"]),
            "p2p_count": len(inst["PASS_TO_PASS"]),
            "hidden_fields_excluded": True,
        })
    return {
        "schema_version": SCHEMA_VERSION,
        "suite": SUITE,
        "mode": "dry-run",
        "dataset": manifest.get("dataset"),
        "split": manifest.get("split"),
        "count": len(rows),
        "instance_ids_sha256": ids_hash,
        "instances": rows,
        "limits": LIMITS,
    }


# --------------------------------------------------------------------------- live helpers

def _sha256_file(path):
    try:
        h = hashlib.sha256()
        with open(str(path), "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def _sanitize_argv(argv=None):
    raw = list(sys.argv[1:] if argv is None else argv)
    out = []
    i = 0
    while i < len(raw):
        arg = str(raw[i])
        key, eq, _val = arg.partition("=")
        is_secret = (key.startswith("--tok") or key in ("--url", "--out", "--predictions-out"))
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


def load_env_specs(path=None):
    """Load per-instance environment specs, returned as a dict keyed by instance_id."""
    p = pathlib.Path(path) if path else env_specs_path
    try:
        with open(str(p), "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise ManifestError("cannot read env specs %s: %s" % (p, exc))
    except json.JSONDecodeError as exc:
        raise ManifestError("env specs is not valid JSON: %s" % (exc,))
    if isinstance(data, dict) and isinstance(data.get("instances"), dict):
        raw = data["instances"]
    elif isinstance(data, dict) and isinstance(data.get("specs"), dict):
        raw = data["specs"]
    elif isinstance(data, dict):
        raw = data
    else:
        raise ManifestError("env specs must be a JSON object")
    specs = {}
    for iid, spec in raw.items():
        if not isinstance(spec, dict):
            raise ManifestError("env spec for %s must be an object" % iid)
        _validate_instance_id(iid)
        if "python" in spec and not isinstance(spec["python"], str):
            raise ManifestError("env spec %s python must be a string" % iid)
        install = spec.get("install", [])
        if not isinstance(install, list) or any(not isinstance(x, str) for x in install):
            raise ManifestError("env spec %s install must be a list of strings" % iid)
        env = spec.get("env", {})
        if not isinstance(env, dict):
            raise ManifestError("env spec %s env must be an object" % iid)
        mode = spec.get("p2p_mode", "nodeids")
        if mode not in ("nodeids", "files"):
            raise ManifestError("env spec %s p2p_mode must be nodeids or files" % iid)
        f2p_mode = spec.get("f2p_mode", "nodeids")
        if f2p_mode not in ("nodeids", "files"):
            raise ManifestError("env spec %s f2p_mode must be nodeids or files" % iid)
        baseline_allow_errors = spec.get("baseline_allow_errors", False)
        if not isinstance(baseline_allow_errors, bool):
            raise ManifestError("env spec %s baseline_allow_errors must be a bool" % iid)
        quarantine_reason = spec.get("quarantine_reason")
        if quarantine_reason is not None and (not isinstance(quarantine_reason, str)
                                              or not quarantine_reason.strip()):
            raise ManifestError("env spec %s quarantine_reason must be a non-empty string or null" % iid)
        baseline_error_markers = spec.get("baseline_error_markers", [])
        if (not isinstance(baseline_error_markers, list)
                or any(not isinstance(x, str) or not x.strip() for x in baseline_error_markers)):
            raise ManifestError("env spec %s baseline_error_markers must be a list of non-empty strings" % iid)
        if baseline_allow_errors and not baseline_error_markers:
            raise ManifestError("env spec %s baseline_allow_errors requires non-empty baseline_error_markers" % iid)
        specs[iid] = {
            "python": spec.get("python") or "3.12",
            "install": list(install),
            "env": {str(k): str(v) for k, v in env.items()},
            "p2p_mode": mode,
            "f2p_mode": f2p_mode,
            "baseline_allow_errors": baseline_allow_errors,
            "quarantine_reason": quarantine_reason,
            "baseline_error_markers": [str(x) for x in baseline_error_markers],
        }
    return specs


def _safe_rel_path(value):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ManifestError("unsafe path: %r" % (value,))
    if "\\" in value or "\x00" in value or value.startswith("/"):
        raise ManifestError("unsafe path: %r" % (value,))
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ManifestError("unsafe path: %r" % (value,))
    raw_parts = value.split("/")
    if any(part in ("", ".", "..") for part in raw_parts):
        raise ManifestError("unsafe path: %r" % (value,))
    pp = pathlib.PurePosixPath(value)
    if pp.is_absolute() or ".." in pp.parts:
        raise ManifestError("unsafe path: %r" % (value,))
    return "/".join(raw_parts)


def _diff_git_paths(diff_text, strict=True):
    paths = []
    if not isinstance(diff_text, str):
        return paths
    for line in diff_text.splitlines():
        m = DIFF_GIT_RE.match(line)
        if not m:
            continue
        for candidate in (m.group(1), m.group(2)):
            try:
                paths.append(_safe_rel_path(candidate))
            except ManifestError:
                if strict:
                    raise
    return paths


def test_patch_paths(test_patch):
    """Parse `diff --git a/<p> b/<p>` paths (safe relative), sorted unique."""
    if not isinstance(test_patch, str):
        raise ManifestError("test_patch must be a string")
    return sorted(set(_diff_git_paths(test_patch, strict=True)))


def _f2p_targets(instance, spec):
    """Return pytest targets for FAIL_TO_PASS (nodeids, or files for quirk specs)."""
    spec = spec or {}
    if spec.get("f2p_mode", "nodeids") == "files":
        paths = test_patch_paths(instance.get("test_patch", ""))
        if paths:
            return paths
        f2p_ids = [str(x) for x in (instance.get("FAIL_TO_PASS") or [])]
        return sorted({x.split("::", 1)[0] for x in f2p_ids if x})
    return [str(x) for x in (instance.get("FAIL_TO_PASS") or [])]


_ENV_SECRET_MARKERS = ("TOKEN", "SECRET", "PASSWORD", "PASSWD", "API_KEY", "APIKEY",
                       "PRIVATE", "CREDENTIAL", "LLM_KEY", "SESSION_KEY")
_ENV_SECRET_NAMES = {"HARNESS_LLM_KEY", "GAMA_LLM_KEY", "GAMA_OWNER_TOKEN", "GAMA_HARNESS_TOKEN",
                     "GAMA_HARNESS_BENCH_TOKEN", "GAMA_BENCH_TOKEN"}


def _env(extra=None, venv_python=None):
    env = {}
    for key, value in os.environ.items():
        up = str(key).upper()
        if up.startswith("GAMA"):
            continue
        if any(marker in up for marker in _ENV_SECRET_MARKERS):
            continue
        if up in _ENV_SECRET_NAMES:
            continue
        env[key] = value
    if extra:
        for key, value in extra.items():
            up = str(key).upper()
            if up.startswith("GAMA"):
                continue
            if any(marker in up for marker in _ENV_SECRET_MARKERS):
                continue
            if up in _ENV_SECRET_NAMES:
                continue
            env[str(key)] = str(value)
    if venv_python:
        script_dir = str(pathlib.Path(venv_python).resolve().parent)
        env["PATH"] = script_dir + os.pathsep + env.get("PATH", "")
        env["VIRTUAL_ENV"] = str(pathlib.Path(venv_python).resolve().parent.parent)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    return env


def _git(args, repo_dir, timeout=60, input_text=None):
    cmd = ["git", "-C", str(repo_dir)] + [str(a) for a in args]
    kwargs = {"capture_output": True, "timeout": float(timeout), "env": _env()}
    if input_text is not None:
        kwargs["input"] = input_text.encode("utf-8", "surrogateescape")
    try:
        r = subprocess.run(cmd, **kwargs)
    except subprocess.TimeoutExpired:
        return 124, b"", b"git timeout"
    except OSError as exc:
        return 127, b"", str(exc).encode("utf-8", "replace")
    return r.returncode, r.stdout or b"", r.stderr or b""


def clone_base(repo, base_commit, dest):
    """Shallow-clone repo at base_commit into dest using safe argv (no shell)."""
    if not isinstance(repo, str) or not REPO_RE.match(repo) or ".." in repo:
        raise ManifestError("unsafe repo: %r" % (repo,))
    parts = repo.split("/")
    if len(parts) != 2 or any(part in (".", "..") for part in parts):
        raise ManifestError("unsafe repo: %r" % (repo,))
    if not isinstance(base_commit, str) or not COMMIT_RE.match(base_commit):
        raise ManifestError("unsafe base_commit: %r" % (base_commit,))
    dest_p = pathlib.Path(dest)
    if dest_p.exists() and any(dest_p.iterdir()):
        raise ManifestError("clone destination is not empty: %s" % dest_p)
    dest_p.mkdir(parents=True, exist_ok=True)
    url = "https://github.com/%s.git" % repo
    steps = [
        ["init", "-q"],
        ["remote", "add", "origin", url],
        ["fetch", "--depth", "1", "origin", base_commit],
        ["checkout", "-q", "FETCH_HEAD"],
    ]
    for step in steps:
        try:
            r = subprocess.run(["git", "-C", str(dest_p)] + step, capture_output=True,
                               text=True, timeout=300, env=_env())
        except subprocess.TimeoutExpired:
            raise ManifestError("git %s timed out for %s@%s" % (step[0], repo, base_commit))
        except OSError as exc:
            raise ManifestError("git failed to start: %s" % exc)
        if r.returncode != 0:
            detail = (r.stderr or r.stdout or "").strip()[-300:]
            raise ManifestError("git %s failed for %s@%s: %s" % (step[0], repo, base_commit, detail))
    return str(dest_p)


def _is_excluded_patch_path(path):
    return any(part in EXCLUDED_PATCH_PARTS for part in pathlib.PurePosixPath(path).parts)


def extract_agent_patch(repo_dir, base_commit, test_paths):
    """Capture tracked+untracked agent changes; return (patch_text, changed_paths, tests_tampered)."""
    repo = str(repo_dir)
    rc, out, err = _git(["ls-files", "--others", "--exclude-standard", "-z"], repo)
    if rc != 0:
        raise ManifestError("git ls-files failed: %s" % err.decode("utf-8", "replace")[-200:])
    untracked = []
    for raw in out.split(b"\x00"):
        if not raw:
            continue
        rel = raw.decode("utf-8", "surrogateescape")
        try:
            safe = _safe_rel_path(rel)
        except ManifestError:
            continue
        if _is_excluded_patch_path(safe):
            continue
        untracked.append(safe)
    untracked = sorted(set(untracked))
    if untracked:
        rc_add, _o, _e = _git(["add", "-N", "--"] + untracked, repo)
        if rc_add != 0:
            for rel in untracked:
                _git(["add", "-N", "--", rel], repo)
    rc, diff_bytes, err = _git(["diff", "--binary", str(base_commit)], repo, timeout=120)
    if rc != 0:
        raise ManifestError("git diff failed: %s" % err.decode("utf-8", "replace")[-200:])
    patch_text = diff_bytes.decode("utf-8", "surrogateescape")
    rc_n, names_bytes, _e = _git(["diff", "--name-only", "-z", str(base_commit)], repo)
    changed = set()
    if rc_n == 0:
        for raw in names_bytes.split(b"\x00"):
            if not raw:
                continue
            rel = raw.decode("utf-8", "surrogateescape")
            try:
                safe = _safe_rel_path(rel)
            except ManifestError:
                continue
            if not _is_excluded_patch_path(safe):
                changed.add(safe)
    changed.update(untracked)
    changed_paths = sorted(changed)
    test_set = set(test_paths or [])
    tests_tampered = bool(set(changed_paths) & test_set)
    return patch_text, changed_paths, tests_tampered


def apply_patch_to_repo(repo_dir, patch_text):
    """Apply a git binary patch to repo_dir via stdin; return True on success."""
    if not patch_text or not str(patch_text).strip():
        return True
    text = str(patch_text)
    rc, _out, _err = _git(["apply", "--binary", "--whitespace=nowarn", "-"],
                          repo_dir, timeout=120, input_text=text)
    if rc == 0:
        return True
    # Some minimal unified diffs (e.g. a leading hunk without trailing context)
    # are rejected by strict git apply despite matching the base file; retry
    # with zero-context relaxation only after the strict attempt failed.
    rc, _out, _err = _git(["apply", "--binary", "--unidiff-zero", "--whitespace=nowarn", "-"],
                          repo_dir, timeout=120, input_text=text)
    return rc == 0


def _parse_pytest_output(output):
    """Parse pytest counts from the final summary line (ignore nested captured output)."""
    passed = failed = errors = 0
    text = output or ""
    summary = ""
    try:
        for line in reversed(text.splitlines()):
            s = line.strip()
            if not s:
                continue
            if re.search(r"\bin\s+[0-9]+(?:\.[0-9]+)?\s*(?:s|seconds?)\b", s) and re.search(
                    r"\b(?:passed|failed|errors?)\b", s):
                summary = s
                break
    except Exception:
        summary = ""
    target = summary or text
    for key, rx in PYTEST_SUMMARY_RE.items():
        matches = rx.findall(target)
        if matches:
            try:
                val = int(matches[-1])
            except Exception:
                val = 0
            if key == "passed":
                passed = val
            elif key == "failed":
                failed = val
            else:
                errors = val
    return passed, failed, errors


def run_pytest(venv_python, repo_dir, nodeids, env=None, timeout=120.0):
    """Run pytest via list argv (no shell) and return parsed counts."""
    args = [str(x) for x in (nodeids or [])]
    cmd = [str(venv_python), "-m", "pytest", "-q", "--color=no", "--tb=short",
           "-p", "no:cacheprovider"] + args
    proc_env = _env(env, venv_python=venv_python)
    timeout = float(timeout or 120.0)
    try:
        proc = subprocess.Popen(cmd, cwd=str(repo_dir), env=proc_env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace", start_new_session=True)
    except Exception as exc:
        return {"rc": 125, "passed": 0, "failed": 0, "errors": 1,
                "timeout": False, "out_tail": str(exc)[:400]}
    out = ""
    timed_out = False
    try:
        out, _ = proc.communicate(timeout=timeout)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        try:
            out, _ = proc.communicate(timeout=10)
        except Exception:
            out = out or ""
        rc = 124
    passed, failed, errors = _parse_pytest_output(out or "")
    return {"rc": rc, "passed": passed, "failed": failed, "errors": errors,
            "timeout": timed_out, "out_tail": (out or "")[-800:],
            "out_head": (out or "")[:8192]}


def _git_reset_clean(repo_dir, base_commit):
    repo = str(repo_dir)
    rc1, _o, _e = _git(["reset", "--hard", str(base_commit)], repo, timeout=120)
    rc2, _o, _e = _git(["clean", "-fdq"], repo, timeout=120)
    return rc1 == 0 and rc2 == 0


def _restore_test_paths(repo_dir, base_commit, paths):
    repo = str(repo_dir)
    ok = True
    for rel in paths:
        rc, _o, _e = _git(["cat-file", "-e", "%s:%s" % (base_commit, rel)], repo)
        if rc == 0:
            rc_c, _o, _e = _git(["checkout", str(base_commit), "--", rel], repo, timeout=60)
            if rc_c != 0:
                ok = False
        else:
            _git(["rm", "-f", "--cached", "--ignore-unmatch", "--", rel], repo)
            target = pathlib.Path(repo) / pathlib.PurePosixPath(rel)
            try:
                if target.is_symlink() or target.is_file():
                    target.unlink()
                elif target.is_dir():
                    shutil.rmtree(str(target), ignore_errors=True)
            except OSError:
                ok = False
    return ok


def grade_instance(instance, repo_dir, venv_python, patch_text, spec, test_timeout=120, env=None):
    """Grade an agent patch locally; returns sanitized dict (no raw outputs)."""
    base = instance["base_commit"]
    spec = spec or {}
    patch_text = patch_text or ""
    test_paths = test_patch_paths(instance.get("test_patch", ""))
    agent_paths = set(_diff_git_paths(patch_text, strict=False))
    tests_tampered = bool(agent_paths & set(test_paths))
    patch_bytes = len(patch_text.encode("utf-8", "surrogateescape"))
    f2p_ids = [str(x) for x in (instance.get("FAIL_TO_PASS") or [])]
    f2p_targets = _f2p_targets(instance, spec)
    p2p_ids = [str(x) for x in (instance.get("PASS_TO_PASS") or [])]
    result = {
        "status": "unresolved",
        "f2p_passed": 0,
        "f2p_total": len(f2p_ids),
        "f2p_ok": False,
        "p2p_ok": False,
        "p2p_passed": 0,
        "p2p_total": len(p2p_ids),
        "p2p_rc": None,
        "f2p_mode": spec.get("f2p_mode") or "nodeids",
        "p2p_mode": spec.get("p2p_mode") or "nodeids",
        "tests_tampered": tests_tampered,
        "patch_bytes": patch_bytes,
        "error_kind": None,
    }
    if not _git_reset_clean(repo_dir, base):
        result["error_kind"] = "grader_reset_failed"
        return result
    if patch_text.strip():
        if not apply_patch_to_repo(repo_dir, patch_text):
            result["error_kind"] = "patch_apply_failed"
            return result
    if not _restore_test_paths(repo_dir, base, test_paths):
        result["error_kind"] = "test_path_restore_failed"
        return result
    if not apply_patch_to_repo(repo_dir, instance.get("test_patch", "")):
        result["error_kind"] = "test_patch_apply_failed"
        return result
    merged_env = dict(spec.get("env") or {})
    if env:
        merged_env.update(env)
    f2p_res = run_pytest(venv_python, repo_dir, f2p_targets, env=merged_env, timeout=test_timeout)
    f2p_ok = (not f2p_res["timeout"]) and f2p_res["rc"] == 0 \
        and f2p_res["failed"] == 0 and f2p_res["errors"] == 0 and f2p_res["passed"] > 0
    result["f2p_ok"] = bool(f2p_ok)
    result["f2p_passed"] = result["f2p_total"] if f2p_ok else min(f2p_res["passed"], result["f2p_total"])
    p2p_mode = result["p2p_mode"]
    total_p2p = len(p2p_ids)
    if p2p_mode == "files":
        targets = sorted({x.split("::", 1)[0] for x in p2p_ids if "::" in x})
    else:
        targets = [x for x in p2p_ids if "::" in x]
    if not targets:
        if total_p2p == 0:
            p2p_ok = True
            p2p_rc = 0
            p2p_passed = 0
        else:
            p2p_ok = False
            p2p_rc = 5
            p2p_passed = 0
    else:
        p2p_res = run_pytest(venv_python, repo_dir, targets, env=merged_env, timeout=test_timeout)
        p2p_ok = (not p2p_res["timeout"]) and p2p_res["rc"] == 0 \
            and p2p_res["failed"] == 0 and p2p_res["errors"] == 0
        p2p_rc = p2p_res["rc"]
        p2p_passed = total_p2p if p2p_ok else min(p2p_res["passed"], total_p2p)
    result["p2p_ok"] = bool(p2p_ok)
    result["p2p_passed"] = int(p2p_passed)
    result["p2p_rc"] = p2p_rc
    if tests_tampered:
        result["status"] = "unresolved"
        result["error_kind"] = "tests_tampered"
    elif f2p_ok and p2p_ok:
        result["status"] = "resolved"
    else:
        result["status"] = "unresolved"
        if f2p_res["timeout"] or (not f2p_ok and result["p2p_rc"] == 124 and not p2p_ok):
            result["error_kind"] = "test_timeout"
        elif not f2p_ok:
            result["error_kind"] = "f2p_failed"
        elif not p2p_ok:
            result["error_kind"] = "p2p_timeout" if p2p_rc == 124 else "p2p_failed"
    return result


def prepare_instance(instance, root, spec, timeout=300):
    """Clone base, build uv venv, install deps, validate baseline F2P failure, reset clean."""
    info = {
        "ok": False,
        "repo_dir": None,
        "venv_python": None,
        "baseline_f2p_rc": None,
        "baseline_f2p_failed": False,
        "f2p_mode": None,
        "baseline_allow_errors": False,
        "f2p_targets": [],
        "error": None,
        "error_kind": None,
    }
    if not isinstance(spec, dict):
        info["error"] = "no environment spec configured"
        info["error_kind"] = "env_unconfigured"
        return info
    info["f2p_mode"] = spec.get("f2p_mode") or "nodeids"
    info["baseline_allow_errors"] = bool(spec.get("baseline_allow_errors"))
    info["f2p_targets"] = _f2p_targets(instance, spec)
    root_p = pathlib.Path(root)
    root_p.mkdir(parents=True, exist_ok=True)
    repo_dir = root_p / "repo"
    venv_dir = root_p / "venv"
    venv_python = venv_dir / "bin" / "python"
    info["repo_dir"] = str(repo_dir)
    info["venv_python"] = str(venv_python)
    timeout = float(timeout or 300)
    spec_env = {str(k): str(v) for k, v in (spec.get("env") or {}).items()}
    try:
        clone_base(instance["repo"], instance["base_commit"], repo_dir)
    except Exception as exc:
        info["error"] = str(exc)[:400]
        info["error_kind"] = "clone_failed"
        return info
    try:
        r = subprocess.run(
            ["uv", "venv", "--python", str(spec.get("python") or "3.12"), str(venv_dir)],
            cwd=str(root_p), env=_env(), capture_output=True, text=True, timeout=timeout)
    except Exception as exc:
        info["error"] = ("uv venv failed: %s" % exc)[:400]
        info["error_kind"] = "env_create_failed"
        return info
    if r.returncode != 0 or not venv_python.exists():
        info["error"] = ("uv venv rc=%s: %s" % (r.returncode, (r.stderr or r.stdout or "")[-300:]))[:400]
        info["error_kind"] = "env_create_failed"
        return info
    install = list(spec.get("install") or [])
    if install:
        try:
            r = subprocess.run(
                ["uv", "pip", "install", "-q", "--python", str(venv_python)] + [str(x) for x in install],
                cwd=str(repo_dir), env=_env(spec_env), capture_output=True, text=True, timeout=timeout)
        except Exception as exc:
            info["error"] = ("uv pip install failed: %s" % exc)[:400]
            info["error_kind"] = "install_failed"
            return info
        if r.returncode != 0:
            info["error"] = ("uv pip install rc=%s: %s" % (
                r.returncode, (r.stderr or r.stdout or "")[-300:]))[:400]
            info["error_kind"] = "install_failed"
            return info
    try:
        if not apply_patch_to_repo(repo_dir, instance.get("test_patch", "")):
            info["error"] = "baseline test patch apply failed"
            info["error_kind"] = "baseline_patch_failed"
            return info
        f2p_targets = _f2p_targets(instance, spec)
        res = run_pytest(str(venv_python), str(repo_dir), f2p_targets, env=spec_env, timeout=timeout)
        info["baseline_f2p_rc"] = res["rc"]
        if res["timeout"]:
            info["error"] = "baseline FAIL_TO_PASS timed out"
            info["error_kind"] = "baseline_timeout"
            return info
        if res["rc"] == 0:
            info["baseline_f2p_failed"] = False
            info["error"] = "baseline FAIL_TO_PASS already passes"
            info["error_kind"] = "invalid_baseline"
            return info
        genuine_failure = (res["rc"] == 1 and res["failed"] >= 1 and res["errors"] == 0)
        _markers = [str(x).lower() for x in (spec.get("baseline_error_markers") or []) if str(x).strip()]
        _outtail = (str(res.get("out_tail") or "") + "\n" + str(res.get("out_head") or "")).lower()
        _marker_ok = bool(_markers) and any(m in _outtail for m in _markers)
        genuine_collection_error = (
            spec.get("baseline_allow_errors") is True
            and res["rc"] != 0
            and res["passed"] == 0
            and res["failed"] == 0
            and res["errors"] >= 1
            and _marker_ok
        )
        if not (genuine_failure or genuine_collection_error):
            info["baseline_f2p_failed"] = False
            info["error"] = ("baseline is not a genuine test failure (rc=%s passed=%s failed=%s errors=%s)" % (
                res["rc"], res["passed"], res["failed"], res["errors"]))[:400]
            info["error_kind"] = "invalid_baseline"
            return info
        info["baseline_f2p_failed"] = True
        info["ok"] = True
        return info
    except Exception as exc:
        info["error"] = ("baseline check failed: %s" % exc)[:400]
        info["error_kind"] = "baseline_error"
        return info
    finally:
        try:
            _git_reset_clean(repo_dir, instance["base_commit"])
        except Exception:
            pass


# --------------------------------------------------------------------------- live HTTP

def _check_live_url(url, allow_remote_insecure=False):
    u = urllib.parse.urlsplit(str(url or ""))
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ManifestError("URL must be http(s): %r" % (url,))
    host = u.hostname.lower()
    if host not in LOOPBACK and not allow_remote_insecure:
        raise ManifestError("refusing non-loopback harness URL %s (use --allow-remote-insecure for lab only)" % host)
    return str(url).rstrip("/")


def _http_json_live(base_url, path, token="", method="GET", body=None, timeout=120.0,
                    allow_remote_insecure=False):
    base = _check_live_url(base_url, allow_remote_insecure)
    data = None
    headers = {"Accept": "application/json", "User-Agent": "swebench-adapter/1"}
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
        raise _LiveHTTPError("HTTP %s %s" % (exc.code, path), kind="http_error", http_status=exc.code)
    except Exception as exc:
        reason = getattr(exc, "reason", None)
        is_timeout = (isinstance(exc, (TimeoutError, socket.timeout))
                      or isinstance(reason, (TimeoutError, socket.timeout))
                      or "timed out" in str(exc).lower())
        raise _LiveHTTPError("request failed %s" % path,
                             kind="timeout" if is_timeout else "transport_error")
    try:
        return json.loads(raw)
    except Exception:
        raise _LiveHTTPError("non-JSON response from %s" % path, kind="protocol_error")


def _extract_usage(resp):
    usage = resp.get("usage") if isinstance(resp, dict) else None
    if not isinstance(usage, dict):
        return {}
    out = {}
    for key, val in usage.items():
        if isinstance(val, bool):
            continue
        if isinstance(val, (int, float)):
            out[str(key)] = val
    return out


def run_agent(instance, repo_dir, venv_python, base_url, token, model, timeout,
              permission_mode="yolo", tool_mode="code", allow_remote_insecure=False):
    """Ask a live harness /chat to solve the instance; returns sanitized agent result."""
    t0 = time.perf_counter()
    result = {"ok": False, "usage": {}, "elapsed_ms": 0, "error_kind": None}
    try:
        base = _check_live_url(base_url, allow_remote_insecure)
    except Exception:
        result["error_kind"] = "unsafe_url"
        result["elapsed_ms"] = int(round((time.perf_counter() - t0) * 1000))
        return result
    sid = ("bench-swe-%s-%s" % (uuid.uuid4().hex[:8], instance.get("instance_id", "x")))[:64]
    prompt = build_live_prompt(instance, repo_dir, venv_python)
    try:
        if permission_mode:
            mr = _http_json_live(base, "/permissions/mode", token=token, method="POST",
                                 body={"sid": sid, "mode": permission_mode}, timeout=15,
                                 allow_remote_insecure=allow_remote_insecure)
            if not (isinstance(mr, dict) and mr.get("ok")):
                result["error_kind"] = "permission_mode_failed"
                result["elapsed_ms"] = int(round((time.perf_counter() - t0) * 1000))
                return result
        payload = {"text": prompt, "sid": sid}
        if model:
            payload["model"] = model
        if tool_mode:
            payload["tool_mode"] = tool_mode
        resp = _http_json_live(base, "/chat", token=token, method="POST", body=payload,
                               timeout=float(timeout), allow_remote_insecure=allow_remote_insecure)
        if not isinstance(resp, dict):
            result["error_kind"] = "protocol_error"
        elif not resp.get("ok", True):
            result["error_kind"] = "chat_ok_false"
            result["usage"] = _extract_usage(resp)
        else:
            result["ok"] = True
            reply = str(resp.get("say") or "")
            if reply:
                result["reply_excerpt"] = reply[:300]
            result["usage"] = _extract_usage(resp)
    except _LiveHTTPError as exc:
        result["error_kind"] = "chat_timeout" if exc.kind == "timeout" else exc.kind
        try:
            _http_json_live(base, "/stop", token=token, method="POST", body={"sid": sid},
                            timeout=5, allow_remote_insecure=allow_remote_insecure)
        except Exception:
            pass
    except Exception:
        result["error_kind"] = "transport_error"
    result["elapsed_ms"] = int(round((time.perf_counter() - t0) * 1000))
    return result


# --------------------------------------------------------------------------- live runner

def _provenance_live(manifest_path, specs_file, command_argv=None):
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
        "runner_sha256": _sha256_file(pathlib.Path(__file__).resolve()),
        "manifest_sha256": _sha256_file(manifest_path),
        "env_specs_sha256": _sha256_file(specs_file),
        "python": sys.version.split()[0],
        "git_commit": git_commit,
        "command": _sanitize_argv(command_argv),
    }


def _write_json_atomic(path, report):
    out = pathlib.Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(out))


def write_predictions_jsonl(rows, path):
    """Atomically write SWE-bench predictions JSONL rows (mode 0600).

    Each row is written as exactly {"instance_id", "model_name_or_path",
    "model_patch"}; parent directories are created. An empty rows list writes
    an empty file. Returns the number of rows written.
    """
    out = pathlib.Path(path)
    if out.exists() and out.is_dir():
        raise ManifestError("predictions path is a directory: %s" % out)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for idx, row in enumerate(rows or []):
        if not isinstance(row, dict):
            raise ManifestError("prediction row %d must be an object" % idx)
        iid = _validate_instance_id(row.get("instance_id"))
        model_name = row.get("model_name_or_path")
        if not isinstance(model_name, str) or not model_name.strip():
            raise ManifestError("prediction row %d missing non-empty model_name_or_path" % idx)
        patch = row.get("model_patch")
        if not isinstance(patch, str):
            raise ManifestError("prediction row %d missing model_patch string" % idx)
        rec = {
            "instance_id": iid,
            "model_name_or_path": model_name,
            "model_patch": patch,
        }
        lines.append(json.dumps(rec, ensure_ascii=False))
    data = ("\n".join(lines) + "\n") if lines else ""
    fd = None
    tmp_name = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix=out.name + ".", suffix=".tmp",
                                        dir=str(out.parent))
        try:
            os.fchmod(fd, 0o600)
        except OSError:
            pass
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fd = None
            fh.write(data)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(tmp_name, str(out))
        tmp_name = None
        try:
            os.chmod(str(out), 0o600)
        except OSError:
            pass
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    return len(lines)


def _live_summary(results):
    resolved = sum(1 for r in results if r.get("status") == "resolved")
    unresolved = sum(1 for r in results if r.get("status") == "unresolved")
    env_skipped = sum(1 for r in results if r.get("status") == "env_unavailable")
    prepared = sum(1 for r in results if r.get("status") == "prepared")
    errors = sum(1 for r in results if r.get("status") not in
                 ("resolved", "unresolved", "env_unavailable", "prepared"))
    total = len(results)
    return {
        "resolved": resolved,
        "unresolved": unresolved,
        "errors": errors,
        "env_skipped": env_skipped,
        "prepared": prepared,
        "total": total,
        "resolved_rate": round(resolved / total, 4) if total else 0.0,
    }


def live_run(manifest_path, specs_path=None, only=None, out_path=None,
             base_url="http://127.0.0.1:7125", token="", model="",
             timeout=300, test_timeout=120, workdir=None, keep=False,
             permission_mode="yolo", tool_mode="code", command_argv=None,
             prepare_only=False, allow_remote_insecure=False, predictions_out=None):
    """Run live local host-venv SWE-bench execution/grading sequentially."""
    manifest, instances = _load_manifest_data(manifest_path)
    specs_file = pathlib.Path(specs_path) if specs_path else env_specs_path
    specs = load_env_specs(str(specs_file))
    wanted = _parse_only(only)
    if wanted is not None:
        by_id = {inst["instance_id"]: inst for inst in instances}
        unknown = [x for x in wanted if x not in by_id]
        if unknown:
            raise ManifestError("unknown instance_id(s): %s" % ", ".join(unknown))
        selected = [inst for inst in instances if inst["instance_id"] in set(wanted)]
    else:
        selected = list(instances)
    if not prepare_only:
        _check_live_url(base_url, allow_remote_insecure)
    health_version = None
    health_build = None
    if not prepare_only:
        try:
            health = _http_json_live(base_url, "/health", token=token, timeout=10,
                                     allow_remote_insecure=allow_remote_insecure)
            if isinstance(health, dict):
                health_version = health.get("ver") or health.get("version")
                health_build = health.get("build")
        except Exception:
            health_version = None
            health_build = None
    created_base = None
    if workdir:
        base_dir = pathlib.Path(workdir)
        base_dir.mkdir(parents=True, exist_ok=True)
    else:
        base_dir = pathlib.Path(tempfile.mkdtemp(prefix="swebench-live-"))
        created_base = base_dir
    t_all = time.perf_counter()
    results = []
    pending_predictions = []
    predictions_write_error = None

    def _report(final=False):
        return {
            "schema_version": SCHEMA_VERSION,
            "suite": SUITE,
            "mode": "live-local-grader",
            "dataset": manifest.get("dataset"),
            "split": manifest.get("split"),
            "model": model or None,
            "server": {"version": health_version, "build": health_build},
            "config": {
                "model": model or None,
                "tool_mode": tool_mode,
                "permission_mode": permission_mode,
                "timeout_s": timeout,
                "test_timeout_s": test_timeout,
                "prepare_only": bool(prepare_only),
                "predictions_out": bool(predictions_out),
            },
            "provenance": _provenance_live(manifest_path, specs_file, command_argv),
            "summary": _live_summary(results),
            "results": list(results),
            "predictions_write_error": predictions_write_error,
            "complete": bool(final),
            "duration_ms": int(round((time.perf_counter() - t_all) * 1000)),
            "sanitized": True,
            "limits": LIVE_LIMITS,
        }

    try:
        for inst in selected:
            iid = inst["instance_id"]
            row = {
                "instance_id": iid,
                "repo": inst["repo"],
                "status": "error",
                "f2p_passed": 0,
                "f2p_total": len(inst.get("FAIL_TO_PASS") or []),
                "p2p_ok": False,
                "p2p_passed": 0,
                "p2p_total": len(inst.get("PASS_TO_PASS") or []),
                "agent_ms": 0,
                "patch_bytes": 0,
                "tests_tampered": False,
                "prediction_written": False,
                "error_kind": None,
                "f2p_mode": None,
            }
            spec = specs.get(iid)
            if spec:
                row["f2p_mode"] = spec.get("f2p_mode") or "nodeids"
            if not spec:
                row["status"] = "env_unavailable"
                row["error_kind"] = "env_unconfigured"
                results.append(row)
                continue
            if spec.get("quarantine_reason"):
                row["status"] = "env_unavailable"
                row["error_kind"] = "quarantined"
                row["quarantine_reason"] = spec["quarantine_reason"]
                results.append(row)
                continue
            root = base_dir / iid
            try:
                info = prepare_instance(inst, root, spec, timeout)
            except Exception as exc:
                info = {"ok": False, "error": str(exc)[:300], "error_kind": "setup_error"}
            row["baseline_f2p_rc"] = info.get("baseline_f2p_rc")
            row["baseline_f2p_failed"] = bool(info.get("baseline_f2p_failed"))
            if not info.get("ok"):
                if info.get("error_kind") == "invalid_baseline":
                    row["status"] = "invalid_baseline"
                elif info.get("error_kind") == "env_unconfigured":
                    row["status"] = "env_unavailable"
                else:
                    row["status"] = "error"
                row["error_kind"] = info.get("error_kind") or "prepare_failed"
                results.append(row)
                if not keep:
                    shutil.rmtree(str(root), ignore_errors=True)
                continue
            if prepare_only:
                row["status"] = "prepared"
                results.append(row)
                if not keep:
                    shutil.rmtree(str(root), ignore_errors=True)
                continue
            repo_dir = info.get("repo_dir") or str(root / "repo")
            venv_python = info.get("venv_python") or str(root / "venv" / "bin" / "python")
            t_agent = time.perf_counter()
            try:
                if allow_remote_insecure:
                    agent = run_agent(inst, repo_dir, venv_python, base_url, token, model,
                                      timeout, permission_mode, tool_mode,
                                      allow_remote_insecure=True)
                else:
                    agent = run_agent(inst, repo_dir, venv_python, base_url, token, model,
                                      timeout, permission_mode, tool_mode)
            except Exception as exc:
                agent = {"ok": False, "error_kind": "agent_error", "elapsed_ms": 0}
            row["agent_ms"] = int(agent.get("elapsed_ms",
                                             int(round((time.perf_counter() - t_agent) * 1000))))
            agent_ok = bool(isinstance(agent, dict) and agent.get("ok"))
            agent_err = ((agent.get("error_kind") if isinstance(agent, dict) else None)
                         or "agent_error")
            test_paths = test_patch_paths(inst.get("test_patch", ""))
            try:
                patch_text, changed_paths, extracted_tampered = extract_agent_patch(
                    repo_dir, inst["base_commit"], test_paths)
            except Exception as exc:
                row["status"] = "error"
                row["error_kind"] = "patch_extract_failed" if agent_ok else agent_err
                results.append(row)
                if not keep:
                    shutil.rmtree(str(root), ignore_errors=True)
                continue
            row["tests_tampered"] = bool(extracted_tampered)
            row["patch_bytes"] = len(patch_text.encode("utf-8", "surrogateescape"))
            # Even when the harness reports chat ok=false (e.g. max-steps/verification
            # envelope), the produced workspace patch is graded independently. If no
            # patch exists, keep the original agent error classification.
            if not agent_ok and not patch_text.strip():
                row["status"] = "error"
                row["error_kind"] = agent_err
                results.append(row)
                if not keep:
                    shutil.rmtree(str(root), ignore_errors=True)
                continue
            if predictions_out and not prepare_only and patch_text.strip():
                pending_predictions.append((row, {
                    "instance_id": iid,
                    "model_name_or_path": model or "gamacode-unknown",
                    "model_patch": patch_text,
                }))
            try:
                grade = grade_instance(inst, repo_dir, venv_python, patch_text, spec,
                                       test_timeout=test_timeout, env=spec.get("env") or {})
            except Exception as exc:
                grade = {"status": "unresolved", "error_kind": "grader_error"}
            row["f2p_passed"] = int(grade.get("f2p_passed", 0))
            row["f2p_total"] = int(grade.get("f2p_total", row["f2p_total"]))
            row["p2p_ok"] = bool(grade.get("p2p_ok", False))
            row["p2p_passed"] = int(grade.get("p2p_passed", 0))
            row["p2p_total"] = int(grade.get("p2p_total", row["p2p_total"]))
            if "p2p_rc" in grade:
                row["p2p_rc"] = grade.get("p2p_rc")
            row["tests_tampered"] = bool(row["tests_tampered"] or grade.get("tests_tampered"))
            row["patch_bytes"] = int(grade.get("patch_bytes", row["patch_bytes"]))
            row["status"] = grade.get("status", "unresolved")
            row["error_kind"] = grade.get("error_kind")
            results.append(row)
            if not keep:
                shutil.rmtree(str(root), ignore_errors=True)
        if predictions_out and not prepare_only:
            try:
                write_predictions_jsonl([rec for _row, rec in pending_predictions],
                                        predictions_out)
                for row, _rec in pending_predictions:
                    row["prediction_written"] = True
            except Exception as exc:
                predictions_write_error = ("predictions write failed: %s" % exc)[:200]
        rep = _report(final=True)
        if out_path:
            _write_json_atomic(out_path, rep)
        return rep
    finally:
        if created_base is not None and not keep:
            shutil.rmtree(str(created_base), ignore_errors=True)


def main(argv=None):
    argv_list = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(
        description="SWE-bench Verified mini20 adapter (offline dry-run/list + live local grader)")
    ap.add_argument("--manifest", default=str(DEFAULT_MANIFEST),
                    help="path to manifest JSON (default: benchmarks/swebench_verified_mini20.json)")
    ap.add_argument("--dry-run", action="store_true", help="emit the offline dry-run report")
    ap.add_argument("--only", default="", help="comma-separated instance_ids to include")
    ap.add_argument("--out", default="", help="write JSON report to this path instead of stdout")
    ap.add_argument("--predictions-out", default="",
                    help="live mode: write SWE-bench predictions JSONL (0600) to this path")
    ap.add_argument("--list", action="store_true", help="list instance_ids and exit")
    ap.add_argument("--json", action="store_true", help="emit JSON output for --list/live summary")
    ap.add_argument("--live", action="store_true", help="run live local host-venv execution + grading")
    ap.add_argument("--prepare-only", action="store_true",
                    help="clone + create env + baseline check only, no model call")
    ap.add_argument("--url", default=os.environ.get("GAMA_HARNESS_URL", "http://127.0.0.1:7125"))
    ap.add_argument("--token", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("--timeout", type=float, default=300.0, help="seconds per agent /chat turn")
    ap.add_argument("--test-timeout", type=float, default=120.0, help="seconds per hidden test run")
    ap.add_argument("--workdir", default="", help="optional base workdir for prepared instances")
    ap.add_argument("--keep", action="store_true", help="keep prepared instance dirs")
    ap.add_argument("--specs", default=str(env_specs_path), help="path to env specs JSON")
    ap.add_argument("--permission-mode", default="yolo")
    ap.add_argument("--tool-mode", default="code")
    ap.add_argument("--allow-remote-insecure", action="store_true",
                    help="allow non-loopback harness URL (lab only)")
    args = ap.parse_args(argv_list)
    try:
        instances = load_manifest(args.manifest)
        if args.list:
            ids = [inst["instance_id"] for inst in instances]
            if args.json:
                print(json.dumps({"instance_ids": ids}, ensure_ascii=False))
            else:
                for iid in ids:
                    print(iid)
            return 0
        if args.dry_run:
            report = dry_run_report(args.manifest, only=args.only or None)
            text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
            if args.out:
                out = pathlib.Path(args.out)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(text, encoding="utf-8")
            else:
                sys.stdout.write(text)
            return 0
        if args.live or args.prepare_only:
            token = args.token or os.environ.get("GAMA_BENCH_TOKEN") or \
                os.environ.get("GAMA_HARNESS_TOKEN") or ""
            report = live_run(
                args.manifest,
                specs_path=args.specs,
                only=args.only or None,
                out_path=args.out or None,
                base_url=args.url,
                token=token,
                model=args.model,
                timeout=args.timeout,
                test_timeout=args.test_timeout,
                workdir=args.workdir or None,
                keep=args.keep,
                permission_mode=args.permission_mode,
                tool_mode=args.tool_mode,
                command_argv=argv_list,
                prepare_only=args.prepare_only,
                allow_remote_insecure=args.allow_remote_insecure,
                predictions_out=args.predictions_out or None,
            )
            summary = report["summary"]
            if args.out:
                if args.json:
                    print(json.dumps(summary, ensure_ascii=False))
                else:
                    print("SUMMARY mode=%s resolved=%d unresolved=%d errors=%d env_skipped=%d total=%d" % (
                        report["mode"], summary["resolved"], summary["unresolved"],
                        summary["errors"], summary["env_skipped"], summary["total"]))
            else:
                sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
            return 0 if (summary["errors"] == 0 and summary["unresolved"] == 0) else 1
        raise ManifestError(
            "no mode selected; use --dry-run, --list, --live, or --prepare-only "
            "(live run/grader is now supported)")
    except (ManifestError, OSError, ValueError) as exc:
        print("SWEBENCH ADAPTER ERROR: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
