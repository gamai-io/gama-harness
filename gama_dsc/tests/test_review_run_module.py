"""Offline characterization tests for gama_review_run.review_run and harness wrapper g.review_run."""
import json
import os
import re
import subprocess as _real_subprocess
import sys
import types

import pytest

import gama_review_run as grr
import gama_harness as g


class _Proc:
    def __init__(self, rc=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


def _ns(tmp_path, **kw):
    logs, calls = [], []
    wire_ok = kw.pop("wire_ok", None)
    if wire_ok is None:
        def wire_ok(p, must_dir=False):
            p = str(p)
            if must_dir and not os.path.isdir(p):
                return None
            return p
    report = kw.pop("report", None)       # dict written to --json file
    raw_report = kw.pop("raw_report", None)
    run_exc = kw.pop("run_exc", None)
    proc = kw.pop("proc", None) or _Proc()
    log_exc = kw.pop("log_exc", False)

    def run(cmd, **k):
        calls.append((cmd, k))
        if run_exc:
            raise run_exc
        if report is not None or raw_report is not None:
            out = cmd[cmd.index("--json") + 1]
            with open(out, "w", encoding="utf-8") as f:
                f.write(raw_report if raw_report is not None else json.dumps(report))
        return proc

    def log(m):
        if log_exc:
            raise RuntimeError("log boom")
        logs.append(m)

    sp = types.SimpleNamespace(run=run, TimeoutExpired=_real_subprocess.TimeoutExpired)
    ns = types.SimpleNamespace(
        WORKDIR=kw.pop("workdir", str(tmp_path / "wd")),
        _data_root=lambda: str(tmp_path / "data"),
        _re=re,
        _review_repo_default=lambda: kw.pop("default_repo", str(tmp_path)),
        _wire_ok=wire_ok,
        json=json, log=log, os=os, subprocess=sp, sys=sys, time=kw.pop("time", __import__("time")),
    )
    ns.logs, ns.calls = logs, calls
    return ns


def test_empty_args_defaults(tmp_path):
    h = _ns(tmp_path, report={"ok": True, "findings": [{"file": "a"}], "coverage": 1, "elapsed_ms": 7})
    r = grr.review_run(h, None)
    cmd, k = h.calls[0]
    assert cmd[0] == sys.executable
    assert cmd[1] == os.path.join(h.WORKDIR, "gama_review.py")
    assert cmd[cmd.index("--repo") + 1] == str(tmp_path)
    assert cmd[cmd.index("--base") + 1] == "HEAD"
    assert cmd[cmd.index("--fail-on") + 1] == "none"
    assert cmd[cmd.index("--timeout") + 1] == "150"
    assert cmd[-1] == "--quiet" and "--patch" not in cmd
    assert k["cwd"] == h.WORKDIR and k["timeout"] == 150 and k["capture_output"] and k["text"]
    assert "shell" not in k
    assert r["ok"] is True and r["count"] == 1 and r["ms"] == 7
    assert r["base"] == "HEAD" and r["repo"] == str(tmp_path) and r["patch"] is None
    assert r["exit_code"] == 0
    assert h.logs == ["REVIEW_REPO_V1: repo=%s (izvor=auto)" % tmp_path]


@pytest.mark.parametrize("a", ["repo=x", "", 5, [1], None])
def test_non_dict_args_treated_empty(tmp_path, a):
    h = _ns(tmp_path, report={"ok": True, "findings": [1], "coverage": 1})
    r = grr.review_run(h, a)
    assert r["ok"] is True
    assert h.calls[0][0][h.calls[0][0].index("--repo") + 1] == str(tmp_path)


def test_repo_override_and_log_source(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    h = _ns(tmp_path, report={"ok": True, "findings": [1], "coverage": 1})
    r = grr.review_run(h, {"repo": str(repo)})
    assert r["repo"] == str(repo)
    assert "izvor=args" in h.logs[0]


def test_repo_not_allowed(tmp_path):
    h = _ns(tmp_path)
    r = grr.review_run(h, {"repo": str(tmp_path / "missing")})
    assert r == {"ok": False, "err": "repository not allowed or does not exist: %s" % (tmp_path / "missing"),
                 "findings": [], "ms": 0, "exit_code": None}
    assert h.calls == []


def test_repo_err_truncated(tmp_path):
    h = _ns(tmp_path)
    r = grr.review_run(h, {"repo": "/nonexistent/" + "x" * 500})
    assert len(r["err"]) == len("repository not allowed or does not exist: ") + 200


def test_log_failure_swallowed(tmp_path):
    h = _ns(tmp_path, log_exc=True, report={"ok": True, "findings": [1], "coverage": 1})
    assert grr.review_run(h, {})["ok"] is True


@pytest.mark.parametrize("base", ["main", "origin/feat-1", "v1.0^", "HEAD~2", "HEAD@1", "abc123"])
def test_base_valid(tmp_path, base):
    h = _ns(tmp_path, report={"ok": True, "findings": [1], "coverage": 1})
    r = grr.review_run(h, {"base": " %s " % base})
    assert r["base"] == base
    assert h.calls[0][0][h.calls[0][0].index("--base") + 1] == base


@pytest.mark.parametrize("base", ["a b", "x;rm", "$(id)", "a" * 121, "a`b`"])
def test_base_invalid(tmp_path, base):
    h = _ns(tmp_path)
    r = grr.review_run(h, {"base": base})
    assert r == {"ok": False, "err": "base is not a valid ref", "findings": [], "ms": 0, "exit_code": None}
    assert h.calls == []


def test_blank_base_defaults_head(tmp_path):
    h = _ns(tmp_path, report={"ok": True, "findings": [1], "coverage": 1})
    assert grr.review_run(h, {"base": "   "})["base"] == "HEAD"


@pytest.mark.parametrize("fo,exp", [("p0", "P0"), ("P1", "P1"), ("p0, p1", "P0,P1"), ("P0,P1", "P0,P1"),
                                    ("none", "none"), ("bogus", "none"), ("P2", "none"), (None, "none")])
def test_fail_on(tmp_path, fo, exp):
    h = _ns(tmp_path, report={"ok": True, "findings": [1], "coverage": 1})
    grr.review_run(h, {"fail_on": fo})
    c = h.calls[0][0]
    assert c[c.index("--fail-on") + 1] == exp


@pytest.mark.parametrize("t,exp_run,exp_arg", [(None, 150, "150"), (0, 150, "150"), (5, 10, "10"),
                                               (45, 45, "45"), ("90", 90, "90"), (1000, 600, "300"),
                                               (400, 400, "300"), ("abc", 150, "150")])
def test_timeout_clamp(tmp_path, t, exp_run, exp_arg):
    h = _ns(tmp_path, report={"ok": True, "findings": [1], "coverage": 1})
    grr.review_run(h, {"timeout": t})
    cmd, k = h.calls[0]
    assert k["timeout"] == exp_run
    assert cmd[cmd.index("--timeout") + 1] == exp_arg


def test_patch_ok(tmp_path):
    p = tmp_path / "x.diff"
    p.write_text("d")
    h = _ns(tmp_path, report={"ok": True, "findings": [1], "coverage": 1})
    r = grr.review_run(h, {"patch": str(p)})
    c = h.calls[0][0]
    assert c[-2:] == ["--patch", str(p)]
    assert r["patch"] == str(p)


def test_patch_not_allowed_none(tmp_path):
    h = _ns(tmp_path, wire_ok=lambda p, must_dir=False: None if not must_dir else str(tmp_path))
    r = grr.review_run(h, {"patch": "/etc/x"})
    assert r["ok"] is False and r["err"] == "patch file not allowed: /etc/x"
    assert r["exit_code"] is None and h.calls == []


def test_patch_is_dir_rejected(tmp_path):
    h = _ns(tmp_path)
    r = grr.review_run(h, {"patch": str(tmp_path)})
    assert r["ok"] is False and r["err"].startswith("patch file not allowed")


def test_tmp_dir_created_and_json_removed(tmp_path):
    h = _ns(tmp_path, report={"ok": True, "findings": [1], "coverage": 1})
    grr.review_run(h, {})
    out = h.calls[0][0][h.calls[0][0].index("--json") + 1]
    assert os.path.dirname(out) == str(tmp_path / "data" / "out")
    assert re.search(r"review_\d+_%d\.json$" % os.getpid(), out)
    assert (tmp_path / "data" / "out").is_dir()
    assert not os.path.exists(out)


def test_tmp_dir_fallback_tmp(tmp_path):
    blocker = tmp_path / "data"
    blocker.write_text("file")  # makedirs data/out fails
    h = _ns(tmp_path, report={"ok": True, "findings": [1], "coverage": 1})
    grr.review_run(h, {})
    out = h.calls[0][0][h.calls[0][0].index("--json") + 1]
    assert os.path.dirname(out) == "/tmp"


def test_workdir_resolution(tmp_path):
    h = _ns(tmp_path, workdir="/custom/wd", report={"ok": True, "findings": [1], "coverage": 1})
    grr.review_run(h, {})
    cmd, k = h.calls[0]
    assert cmd[1] == "/custom/wd/gama_review.py" and k["cwd"] == "/custom/wd"


def test_timeout_expired(tmp_path):
    exc = _real_subprocess.TimeoutExpired(cmd="x", timeout=30)
    h = _ns(tmp_path, run_exc=exc)
    r = grr.review_run(h, {"timeout": 30})
    assert r["ok"] is False and r["err"] == "timeout (30s)"
    assert r["exit_code"] == 124 and r["timeout"] is True and r["degraded"] is True
    assert r["findings"] == [] and r["coverage"] is None and r["repo"] == str(tmp_path)
    assert isinstance(r["ms"], int)


def test_run_exception(tmp_path):
    h = _ns(tmp_path, run_exc=OSError("x" * 500))
    r = grr.review_run(h, {})
    assert r["ok"] is False and r["err"] == "gama_review: " + "x" * 200
    assert r["exit_code"] is None and r["degraded"] is True and r["findings"] == []


def test_no_json_file_uses_stderr_tail(tmp_path):
    h = _ns(tmp_path, proc=_Proc(2, "out", "E" * 400))
    r = grr.review_run(h, {})
    assert r["ok"] is False and r["exit_code"] == 2 and r["degraded"] is True
    assert r["err"] == "gama_review did not return JSON: " + "E" * 300
    assert r["findings"] == [] and r["coverage"] is None


def test_no_json_falls_back_to_stdout_and_none_streams(tmp_path):
    h = _ns(tmp_path, proc=_Proc(1, "only-out", ""))
    assert grr.review_run(h, {})["err"].endswith("only-out")
    h = _ns(tmp_path, proc=types.SimpleNamespace(returncode=3, stdout=None, stderr=None))
    r = grr.review_run(h, {})
    assert r["err"] == "gama_review did not return JSON: " and r["exit_code"] == 3


@pytest.mark.parametrize("raw", ["not json", "[1,2]", '"s"', ""])
def test_invalid_or_nondict_json(tmp_path, raw):
    h = _ns(tmp_path, raw_report=raw, proc=_Proc(0, "", "boom"))
    r = grr.review_run(h, {})
    assert r["ok"] is False and r["err"].endswith("boom")
    out = h.calls[0][0][h.calls[0][0].index("--json") + 1]
    assert not os.path.exists(out)


@pytest.mark.parametrize("cov", [0, 0.0, None, "0"])
def test_no_diff(tmp_path, cov):
    h = _ns(tmp_path, report={"ok": True, "findings": [], "coverage": cov}, proc=_Proc(0))
    r = grr.review_run(h, {"base": "main"})
    assert r["ok"] is False and r["err"] == "no diff for review (coverage=0)"
    assert r["count"] == 0 and r["coverage"] == cov and r["degraded"] is True
    assert r["base"] == "main" and r["repo"] == str(tmp_path) and r["exit_code"] == 0


def test_empty_findings_not_ok_passes_through(tmp_path):
    h = _ns(tmp_path, report={"ok": False, "findings": [], "coverage": 0}, proc=_Proc(1))
    r = grr.review_run(h, {})
    assert r["ok"] is False and r["count"] == 0 and r["exit_code"] == 1
    assert "err" not in r and r["gate"] is None


def test_empty_findings_with_coverage_ok(tmp_path):
    h = _ns(tmp_path, report={"ok": True, "findings": [], "coverage": 0.8})
    r = grr.review_run(h, {})
    assert r["ok"] is True and r["count"] == 0 and r["coverage"] == 0.8


def test_full_result_shape(tmp_path):
    rep = {"ok": True, "findings": [{"file": "a", "severity": "P0"}, {"file": "b"}],
           "summary": {"P0": 1, "P1": 0, "P2": 1}, "coverage": 0.5, "degraded": 1,
           "elapsed_ms": 1234, "gate": "fail", "reviewers": ["a", "b"], "extra": "dropped"}
    h = _ns(tmp_path, report=rep, proc=_Proc(1))
    r = grr.review_run(h, {"base": "main", "fail_on": "P0"})
    assert set(r) == {"ok", "findings", "count", "summary", "coverage", "degraded", "ms", "wall_ms",
                      "exit_code", "gate", "reviewers", "base", "repo", "patch"}
    assert r["count"] == 2 and r["findings"] == rep["findings"] and r["summary"] == rep["summary"]
    assert r["degraded"] is True and r["ms"] == 1234 and r["gate"] == "fail"
    assert r["reviewers"] == ["a", "b"] and r["exit_code"] == 1 and r["wall_ms"] >= 0


def test_ms_fallback_when_no_elapsed(tmp_path):
    ticks = iter([100.0, 100.0, 100.5, 100.5, 100.5, 100.5, 100.5, 100.5])
    fake_time = types.SimpleNamespace(time=lambda: next(ticks, 100.5))
    h = _ns(tmp_path, report={"ok": True, "findings": [1], "coverage": 1}, time=fake_time)
    r = grr.review_run(h, {})
    assert r["ms"] == 500 and r["wall_ms"] == 500


def test_findings_null_treated_empty(tmp_path):
    h = _ns(tmp_path, report={"ok": True, "findings": None, "coverage": 2})
    r = grr.review_run(h, {})
    assert r["findings"] == [] and r["count"] == 0


def test_wrapper_forwards(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "review_run_core", lambda h, a: seen.append((h, a)) or {"ok": "fwd"})
    arg = {"repo": "x"}
    assert g.review_run(arg) == {"ok": "fwd"}
    assert seen[0][0] is sys.modules[g.__name__] and seen[0][1] is arg


def test_harness_provides_all_preamble_deps():
    for n in ("WORKDIR", "_data_root", "_re", "_review_repo_default", "_wire_ok", "json", "log", "os",
              "subprocess", "sys", "time"):
        assert hasattr(g, n), n
