# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_review_gate_v2 (offline, fake harness)."""
import json as _json
import os
import re
import threading
import time
import types

import gama_harness as g
import gama_review_gate_v2 as rgm


class SyncThread:
    """threading.Thread stand-in running target inline on start()."""
    def __init__(self, target=None, daemon=None, **kw):
        self.target = target

    def start(self):
        self.target()


class FakeThreading:
    Thread = SyncThread


class NoopThread:
    def __init__(self, target=None, daemon=None, **kw):
        self.target = target

    def start(self):
        pass


def sev(item_sev="P1", path="a.py", line=3, issue="bad"):
    return {"severity": item_sev, "file": path, "path": path, "line": line, "issue": issue}


def make_h(tmp_path, mode="warn", profile="code", files=None, touched=None, diff="DIFF",
           run=None, compact=None, tests_after=False, async_threads=True, autofix=None,
           timeout=30):
    logs, calls = [], {"fail": [], "run": [], "diff": [], "compact": [], "autofix": []}

    def _run(args, cap):
        calls["run"].append((dict(args), cap))
        return run(args, cap) if callable(run) else (run if run is not None else {})

    def _compact(fnd, fmap=None):
        calls["compact"].append((fnd, fmap))
        if compact is not None:
            return compact(fnd, fmap) if callable(compact) else compact
        return list(fnd)

    def _gate_fail(out, why):
        calls["fail"].append(why)
        out["gate_fail"] = why

    def _gd(paths):
        calls["diff"].append(list(paths))
        return diff

    def _af(fnd, fmap):
        calls["autofix"].append((fnd, fmap))
        return autofix

    h = types.SimpleNamespace(
        WORKDIR=str(tmp_path),
        _RG2_ASYNC_LAST={},
        _RG2_ASYNC_LOCK=threading.Lock(),
        _RG2_ASYNC_SEM=threading.Semaphore(1),
        _RG2_PATCH_DIR=str(tmp_path / "patches"),
        _gate_fail=_gate_fail,
        _gate_git_diff=_gd,
        _gate_touched_paths=lambda out: list(touched or []),
        _profile=lambda: profile,
        _rg2_autofix=_af,
        _rg2_compact=_compact,
        _rg2_is_code=lambda p: str(p).endswith(".py"),
        _rg2_mode=(mode if callable(mode) else (lambda: mode)),
        _rg2_patch_from_changes=lambda fs: "MANIFEST_PATCH",
        _rg2_run_bounded=_run,
        _rg2_timeout=lambda: timeout,
        _rg2_turn_changes=lambda: list(files or []),
        _traj_tests_after_last_change=(tests_after if callable(tests_after) else (lambda out: tests_after)),
        log=lambda *a: logs.append(a),
        os=os, json=_json, re=re, time=time,
        threading=FakeThreading if async_threads else types.SimpleNamespace(Thread=NoopThread),
    )
    return h, logs, calls


def clear_env(monkeypatch):
    for k in ("GAMA_REVIEW_GENERAL", "GAMA_REVIEW_PIPELINE_SYNC_CAP", "GAMA_REVIEW_ASYNC_WARN"):
        monkeypatch.delenv(k, raising=False)


# ---------- skip / non-code paths ----------

def test_mode_off_returns_false(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, _, _ = make_h(tmp_path, mode="off")
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is False and out == {}


def test_non_dict_out_returns_false(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, _, _ = make_h(tmp_path)
    assert rgm.review_gate_v2(h, "t", None) is False
    assert rgm.review_gate_v2(h, "t", "x") is False


def test_mode_exception_falls_back_to_warn(tmp_path, monkeypatch):
    clear_env(monkeypatch)

    def boom():
        raise RuntimeError("x")
    h, _, _ = make_h(tmp_path, mode=boom, tests_after=True)
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is True
    assert out["review"]["mode"] == "warn"


def test_plan_mode_returns_false(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, _, _ = make_h(tmp_path)
    out = {"mode": "plan"}
    assert rgm.review_gate_v2(h, "t", out) is False and "review" not in out


def test_general_profile_skipped(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, _, _ = make_h(tmp_path, profile="general")
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is True
    assert out["review"] == {"verdict": "skipped", "findings": [], "degraded": False, "ms": 0,
                             "mode": "warn", "pipeline": "gama_review.py",
                             "source": "general_profile", "reason": "general_fast"}


def test_general_profile_env_enables_review(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GAMA_REVIEW_GENERAL", "yes")
    h, _, _ = make_h(tmp_path, profile="general", touched=[])
    assert rgm.review_gate_v2(h, "t", {}) is False  # proceeds, no code paths


def test_tests_passed_skip(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, logs, _ = make_h(tmp_path, tests_after=True)
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is True
    assert out["review"]["source"] == "tests_passed"
    assert out["review"]["reason"] == "tests_passed_after_last_change"
    assert out["review_gate"] == "skipped"
    assert "REVIEW_GATE_V2 skipped(tests_passed_after_last_change) mode=warn" in logs[0][0]


def test_tests_after_exception_ignored(tmp_path, monkeypatch):
    clear_env(monkeypatch)

    def boom(out):
        raise RuntimeError("x")
    h, _, _ = make_h(tmp_path, tests_after=boom, touched=[])
    assert rgm.review_gate_v2(h, "t", {}) is False


def test_no_code_paths_returns_false(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, _, calls = make_h(tmp_path, touched=["README.md", "x.txt"])
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is False
    assert calls["diff"] == [] and out == {}


# ---------- touched paths / diff ----------

def test_git_path_filters_code_and_empty_diff(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, _, calls = make_h(tmp_path, touched=["a.py", "b.md"], diff="  \n")
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is True
    assert calls["diff"] == [["a.py"]]
    r = out["review"]
    assert r["verdict"] == "skipped" and r["reason"] == "no diff" and r["source"] == "git"
    assert calls["run"] == []


def test_manifest_empty_patch(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, _, _ = make_h(tmp_path, files=[{"path": "/x/a.py"}])
    h._rg2_patch_from_changes = lambda fs: None
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is True
    assert out["review"]["source"] == "manifest" and out["review"]["reason"] == "no diff"


def test_patch_write_failure_degraded(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    blocker = tmp_path / "patches"
    blocker.write_text("file, not dir")
    h, _, calls = make_h(tmp_path, touched=["a.py"])
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is True
    r = out["review"]
    assert r["verdict"] == "degraded" and r["degraded"] is True
    assert r["err"].startswith("patch: ") and calls["run"] == []


# ---------- sync run: pass/fail/timeout ----------

def test_sync_pass(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GAMA_REVIEW_ASYNC_WARN", "0")
    h, logs, calls = make_h(tmp_path, touched=["a.py"], run={"findings": [], "ms": 42})
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is True
    r = out["review"]
    assert r["verdict"] == "pass" and r["ms"] == 42 and r["degraded"] is False
    assert r["summary"] == {"P0": 0, "P1": 0, "P2": 0} and r["files"] == []
    assert r["source"] == "git"
    assert out["review_gate"] == "pass"
    assert "review_findings" not in out
    args, cap = calls["run"][0]
    assert args["repo"] == str(tmp_path) and args["base"] == "HEAD"
    assert args["fail_on"] == "none" and cap == 15.0 and args["timeout"] == 15
    # patch file removed
    assert os.listdir(h._RG2_PATCH_DIR) == []
    assert any("REVIEW_GATE_V2 pass" in l[0] for l in logs)


def test_sync_patch_file_content(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GAMA_REVIEW_ASYNC_WARN", "0")
    seen = {}

    def run(args, cap):
        with open(args["patch"], encoding="utf-8") as fh:
            seen["body"] = fh.read()
        seen["name"] = os.path.basename(args["patch"])
        return {}
    h, _, _ = make_h(tmp_path, touched=["a.py"], diff="THE DIFF", run=run)
    rgm.review_gate_v2(h, "t", {})
    assert seen["body"] == "THE DIFF"
    assert re.match(r"reviewv2_\d+_%d\.patch$" % os.getpid(), seen["name"])


def test_sync_warn_with_findings(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GAMA_REVIEW_ASYNC_WARN", "off")
    fnd = [sev("P0", "/w/a.py", 7, "boom"), sev("P2", "b.py", 1, "meh")]
    h, _, _ = make_h(tmp_path, files=[{"path": "/w/a.py"}], run={"findings": fnd})
    out = {}
    rgm.review_gate_v2(h, "t", out)
    r = out["review"]
    assert r["verdict"] == "warn" and r["summary"] == {"P0": 1, "P1": 0, "P2": 1}
    assert r["files"] == ["/w/a.py"] and r["source"] == "manifest"
    assert out["review_gate"] == "block"  # v1 compat mapping of warn
    assert out["review_findings"] == "P0 a.py:7 boom; P2 b.py:1 meh"
    assert "ok" not in out


def test_file_map_passed_to_compact(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GAMA_REVIEW_ASYNC_WARN", "0")
    h, _, calls = make_h(tmp_path, files=[{"path": "/w/a.py"}], run={"findings": [sev()]})
    rgm.review_gate_v2(h, "t", {})
    assert calls["compact"][0][1] == {"w/a.py": "/w/a.py", "/w/a.py": "/w/a.py"}
    assert calls["autofix"][0][1] == calls["compact"][0][1]


def test_enforce_block_p0(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    fnd = [sev("P0", "a.py", 5, "sql inj"), sev("P1", "b.py", 2, "x")]
    h, _, calls = make_h(tmp_path, mode="enforce", touched=["a.py"], run={"findings": fnd},
                         autofix={"applied": 1})
    out = {"say": "done  "}
    assert rgm.review_gate_v2(h, "t", out) is True
    assert out["review"]["verdict"] == "block"
    assert out["review_gate"] == "block"
    assert out["ok"] is False and out["verified"] is False
    assert calls["fail"] == ["review_block"] and out["gate_fail"] == "review_block"
    assert out["say"] == "done\n\n⚠️ Review gate (P0):\n- a.py:5 sql inj"
    assert out["review"]["autofix"] == {"applied": 1}
    assert calls["run"][0][0]["fail_on"] == "P0"


def test_enforce_skips_async(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, _, calls = make_h(tmp_path, mode="enforce", touched=["a.py"], run={})
    out = {}
    rgm.review_gate_v2(h, "t", out)
    assert out["review"]["verdict"] == "pass" and len(calls["run"]) == 1


def test_block_empty_say(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, _, _ = make_h(tmp_path, mode="enforce", touched=["a.py"], run={"findings": [sev("P0")]})
    out = {}
    rgm.review_gate_v2(h, "t", out)
    assert out["say"].startswith("⚠️ Review gate (P0):")


def test_degraded_cases(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GAMA_REVIEW_ASYNC_WARN", "0")
    for res in ({"degraded": True}, {"timeout": True}, {"err": "oops" * 100}):
        h, _, _ = make_h(tmp_path, touched=["a.py"], run=res)
        out = {}
        rgm.review_gate_v2(h, "t", out)
        r = out["review"]
        assert r["verdict"] == "degraded" and r["degraded"] is True
        assert out["review_gate"] == "unavailable"
        if "err" in res:
            assert len(r["err"]) == 200


def test_err_with_findings_not_degraded(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GAMA_REVIEW_ASYNC_WARN", "0")
    h, _, _ = make_h(tmp_path, touched=["a.py"], run={"err": "e", "findings": [sev("P2")]})
    out = {}
    rgm.review_gate_v2(h, "t", out)
    assert out["review"]["verdict"] == "warn" and out["review"]["err"] == "e"


def test_timeout_skipped(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GAMA_REVIEW_ASYNC_WARN", "0")
    monkeypatch.setenv("GAMA_REVIEW_PIPELINE_SYNC_CAP", "9")
    h, logs, _ = make_h(tmp_path, touched=["a.py"], run={"_timeout": True})
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is True
    r = out["review"]
    assert r["verdict"] == "skipped" and r["reason"] == "skipped(timeout)" and r["timeout_s"] == 9.0
    assert out["review_gate"] == "skipped"
    assert logs[-1][1] == "warn" and os.listdir(h._RG2_PATCH_DIR) == []


def test_cap_clamping_and_bad_value(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GAMA_REVIEW_ASYNC_WARN", "0")
    for env, cap in (("1", 3.0), ("100", 30.0), ("junk", 15.0)):
        monkeypatch.setenv("GAMA_REVIEW_PIPELINE_SYNC_CAP", env)
        h, _, calls = make_h(tmp_path, touched=["a.py"], run={}, timeout=100)
        rgm.review_gate_v2(h, "t", {})
        assert calls["run"][0][1] == cap
        assert calls["run"][0][0]["timeout"] == int(cap)


def test_timeout_min_uses_rg2_timeout(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GAMA_REVIEW_ASYNC_WARN", "0")
    h, _, calls = make_h(tmp_path, touched=["a.py"], run={}, timeout=1)
    rgm.review_gate_v2(h, "t", {})
    assert calls["run"][0][0]["timeout"] == 3


def test_review_findings_truncated_and_limited(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("GAMA_REVIEW_ASYNC_WARN", "0")
    fnd = [sev("P2", "f%d.py" % i, i, "x" * 300) for i in range(12)]
    h, _, _ = make_h(tmp_path, touched=["a.py"], run={"findings": fnd})
    out = {}
    rgm.review_gate_v2(h, "t", out)
    assert len(out["review_findings"]) == 1200


# ---------- async / semaphore ----------

def test_async_pending_runs_bg(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    fnd = [sev("P0"), sev("P1"), sev("P1")]
    h, logs, calls = make_h(tmp_path, touched=["a.py"],
                            run={"findings": fnd, "degraded": True, "_timeout": True})
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is True
    assert out["review"] == {"verdict": "pending", "findings": [], "degraded": False, "ms": 0,
                             "mode": "warn", "pipeline": "gama_review.py", "source": "git",
                             "async": True}
    assert out["review_gate"] == "warn_async"
    args, cap = calls["run"][0]
    assert args["fail_on"] == "none" and cap == 15.0
    last = h._RG2_ASYNC_LAST["last"]
    assert last["findings"] == 3 and last["sev"] == {"P0": 1, "P1": 2, "P2": 0}
    assert last["degraded"] is True and last["timeout"] is True and last["source"] == "git"
    # semaphore released, patch removed
    assert h._RG2_ASYNC_SEM.acquire(blocking=False)
    assert os.listdir(h._RG2_PATCH_DIR) == []
    assert any("REVIEW_GATE_V2_ASYNC done" in l[0] for l in logs)


def test_async_bg_exception_logged_and_cleaned(tmp_path, monkeypatch):
    clear_env(monkeypatch)

    def boom(a, c):
        raise RuntimeError("kaboom")
    h, logs, _ = make_h(tmp_path, touched=["a.py"], run=boom)
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is True
    assert out["review"]["verdict"] == "pending"
    assert any(l[0].startswith("REVIEW_GATE_V2_ASYNC err: kaboom") and l[1] == "warn" for l in logs)
    assert h._RG2_ASYNC_SEM.acquire(blocking=False)
    assert os.listdir(h._RG2_PATCH_DIR) == []


def test_async_non_dict_result(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, _, _ = make_h(tmp_path, touched=["a.py"], run=lambda a, c: None)
    rgm.review_gate_v2(h, "t", {})
    last = h._RG2_ASYNC_LAST["last"]
    assert last["findings"] == 0 and last["degraded"] is False and last["timeout"] is False


def test_async_busy_skipped(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, logs, calls = make_h(tmp_path, touched=["a.py"])
    assert h._RG2_ASYNC_SEM.acquire(blocking=False)
    out = {}
    assert rgm.review_gate_v2(h, "t", out) is True
    r = out["review"]
    assert r["verdict"] == "skipped" and r["reason"] == "async_busy" and r["source"] == "git"
    assert out["review_gate"] == "skipped" and calls["run"] == []
    assert os.listdir(h._RG2_PATCH_DIR) == []
    assert any("busy" in l[0] for l in logs)


def test_async_thread_not_run_keeps_patch_until_bg(tmp_path, monkeypatch):
    clear_env(monkeypatch)
    h, _, calls = make_h(tmp_path, touched=["a.py"], async_threads=False)
    out = {}
    rgm.review_gate_v2(h, "t", out)
    assert out["review"]["verdict"] == "pending" and calls["run"] == []
    # semaphore is still held; NOTE: current implementation's outer finally removes the patch
    # immediately even in async mode (known defect: background review may miss its patch file)
    assert len(os.listdir(h._RG2_PATCH_DIR)) == 0
    assert not h._RG2_ASYNC_SEM.acquire(blocking=False)


# ---------- wrapper delegation ----------

def test_wrapper_delegates_with_harness_module(monkeypatch):
    seen = {}

    def fake(harness, text, out):
        seen["args"] = (harness, text, out)
        return "sentinel"
    monkeypatch.setattr(g, "_review_gate_v2_core", fake)
    o = {}
    assert g._review_gate_v2("txt", o) == "sentinel"
    assert seen["args"][0] is g and seen["args"][1] == "txt" and seen["args"][2] is o


def test_wrapper_core_is_module_function():
    assert g._review_gate_v2_core is rgm.review_gate_v2
