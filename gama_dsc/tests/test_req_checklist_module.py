"""Offline characterization tests for gama_req_checklist.req_checklist_missing."""
import os
import re
import subprocess
import sys
import types

import pytest

import gama_req_checklist as mod


class _Proc:
    def __init__(self, out=""):
        self.stdout = out


def _ns(req_split=None, proj="", content_ok=None, run=None):
    sub = types.SimpleNamespace(run=run or (lambda *a, **k: _Proc("")))
    return types.SimpleNamespace(
        _code_project_dir=lambda text, traj: proj,
        _content_ok=content_ok or (lambda p: (os.path.exists(p), "")),
        _re=re,
        _req_split=req_split or (lambda t: [x for x in t.splitlines() if x.strip()]),
        os=os,
        subprocess=sub,
    )


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("GAMA_PROJECT_DIR", raising=False)
    fake = types.ModuleType("gama_turnplan")
    fake.forbids_writes = lambda t: False
    monkeypatch.setitem(sys.modules, "gama_turnplan", fake)
    return fake


def test_empty_and_no_checklist():
    assert mod.req_checklist_missing(_ns(req_split=lambda t: []), "", [], "") == []
    assert mod.req_checklist_missing(_ns(req_split=lambda t: []), "hello", None, None) == []


def test_readonly_short_circuits(monkeypatch):
    sys.modules["gama_turnplan"].forbids_writes = lambda t: True
    called = []
    h = _ns(req_split=lambda t: called.append(1) or ["pokreni pytest"])
    assert mod.req_checklist_missing(h, "x", [], "") == []
    assert called == []


def test_turnplan_error_ignored(monkeypatch):
    def boom(t):
        raise RuntimeError("x")
    sys.modules["gama_turnplan"].forbids_writes = boom
    h = _ns(req_split=lambda t: ["pokreni pytest"])
    assert mod.req_checklist_missing(h, "x", [], "") == ["pytest rc=0 poslije izmjena"]


def test_req_split_exception_returns_empty():
    def boom(t):
        raise ValueError("bad")
    assert mod.req_checklist_missing(_ns(req_split=boom), "t", [], "") == []


def test_branch_mismatch_and_match(tmp_path):
    (tmp_path / ".git").mkdir()
    h = _ns(req_split=lambda t: ["napravi granu feature/x"], proj=str(tmp_path),
            run=lambda *a, **k: _Proc("main\n"))
    assert mod.req_checklist_missing(h, "t", [], "") == ["grana `feature/x` (sada `main`)"]
    h = _ns(req_split=lambda t: ["napravi granu feature/x"], proj=str(tmp_path),
            run=lambda *a, **k: _Proc("feature/x\n"))
    assert mod.req_checklist_missing(h, "t", [], "") == []


def test_branch_subprocess_error_and_env_project(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(tmp_path))

    def run(*a, **k):
        raise subprocess.TimeoutExpired("git", 15)
    h = _ns(req_split=lambda t: ["branch dev"], proj="/nonexistent", run=run)
    assert mod.req_checklist_missing(h, "t", [], "") == ["grana `dev` (sada `?`)"]


def test_commit_message(tmp_path):
    (tmp_path / ".git").mkdir()
    cmds = []

    def run(cmd, **k):
        cmds.append(cmd)
        return _Proc("other subject long\n")
    h = _ns(req_split=lambda t: ["commit s porukom 'fix bug'"], proj=str(tmp_path), run=run)
    assert mod.req_checklist_missing(h, "t", [], "") == ["commit poruka `fix bug` (zadnja `other subject long`)"]
    assert cmds[0][:3] == ["git", "-C", str(tmp_path)] and "log" in cmds[0]
    h = _ns(req_split=lambda t: ["commit s porukom 'fix bug'"], proj=str(tmp_path),
            run=lambda *a, **k: _Proc("fix bug"))
    assert mod.req_checklist_missing(h, "t", [], "") == []

    def err(*a, **k):
        raise OSError("no git")
    h = _ns(req_split=lambda t: ["message: \"abc\""], proj=str(tmp_path), run=err)
    assert mod.req_checklist_missing(h, "t", [], "") == ["commit poruka `abc` (zadnja ``)"]


def test_branch_without_git_dir_falls_through(tmp_path):
    h = _ns(req_split=lambda t: ["granu dev"], proj=str(tmp_path))
    assert mod.req_checklist_missing(h, "t", [], "") == []


def test_diff_evidence():
    h = _ns(req_split=lambda t: ["prikazi diff"])
    assert mod.req_checklist_missing(h, "t", [], "") == ["prikazan git diff"]
    assert mod.req_checklist_missing(h, "t", [], "diff --git a b") == []
    assert mod.req_checklist_missing(h, "t", [], "@@ -1 +1 @@") == []
    traj = [{"tool": "run", "args": {"cmd": "git DIFF HEAD"}, "ok": True}]
    assert mod.req_checklist_missing(h, "t", traj, "") == []
    # non-dict trajectory entries ignored
    assert mod.req_checklist_missing(h, "t", ["x", None], "") == ["prikazan git diff"]


def test_pytest_evidence_and_negation():
    h = _ns(req_split=lambda t: ["pokreni pytest"])
    assert mod.req_checklist_missing(h, "t", [], "") == ["pytest rc=0 poslije izmjena"]
    ok = [{"tool": "bash", "ok": True, "args": {"cmd": "python -m PyTest -q"}}]
    assert mod.req_checklist_missing(h, "t", ok, "") == []
    bad = [{"tool": "run", "ok": False, "args": {"cmd": "pytest"}}]
    assert mod.req_checklist_missing(h, "t", bad, "") == ["pytest rc=0 poslije izmjena"]
    wrongtool = [{"tool": "read", "ok": True, "args": {"cmd": "pytest"}}]
    assert mod.req_checklist_missing(h, "t", wrongtool, "") == ["pytest rc=0 poslije izmjena"]
    h = _ns(req_split=lambda t: ["nemoj pokretati pytest"])
    assert mod.req_checklist_missing(h, "t", [], "") == []
    h = _ns(req_split=lambda t: ["bez pokretanja testove"])
    assert mod.req_checklist_missing(h, "t", [], "") == []


def test_function_lookup(tmp_path):
    (tmp_path / "a.py").write_text("async def my_func(x):\n    pass\n")
    sub = tmp_path / "node_modules"
    sub.mkdir()
    (sub / "b.py").write_text("def hidden_fn():\n    pass\n")
    h = _ns(req_split=lambda t: ["dodaj funkciju my_func", "dodaj funkciju hidden_fn",
                                 "dodaj funkciju nema_je"], proj=str(tmp_path))
    assert mod.req_checklist_missing(h, "t", [], "") == [
        "funkcija `hidden_fn` u kodu", "funkcija `nema_je` u kodu"]


def test_function_without_project_falls_to_files():
    h = _ns(req_split=lambda t: ["funkciju foo_bar u notes.md"],
            content_ok=lambda p: (False, "empty"))
    assert mod.req_checklist_missing(h, "t", [], "") == ["fajl `notes.md`"]


def test_file_checks(tmp_path):
    (tmp_path / "ok.md").write_text("hi")
    seen = []

    def cok(p):
        seen.append(p)
        return (os.path.exists(p), "")
    h = _ns(req_split=lambda t: ["napisi ok.md", "napisi missing.txt, other.json",
                                 "apsolutno /tmp/zz_nope/abs.py"],
            proj=str(tmp_path), content_ok=cok)
    out = mod.req_checklist_missing(h, "t", [], "")
    assert out == ["fajl `missing.txt`", "fajl `/tmp/zz_nope/abs.py`"]
    assert seen[0] == os.path.join(str(tmp_path), "ok.md")
    assert "other.json" not in " ".join(seen)  # break after first path


def test_content_ok_exception_counts_missing():
    def boom(p):
        raise RuntimeError("x")
    h = _ns(req_split=lambda t: ["file a.txt"], content_ok=boom)
    assert mod.req_checklist_missing(h, "t", [], "") == ["fajl `a.txt`"]


def test_no_match_requirement_ignored():
    assert mod.req_checklist_missing(_ns(req_split=lambda t: ["be nice"]), "t", [], "") == []


def test_result_capped_at_six():
    h = _ns(req_split=lambda t: ["f%d.txt" % i for i in range(10)],
            content_ok=lambda p: (False, ""))
    out = mod.req_checklist_missing(h, "t", [], "")
    assert len(out) == 6 and out[0] == "fajl `f0.txt`"


def test_wrapper_delegation(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    got = []
    monkeypatch.setattr(gh, "_req_checklist_missing_core",
                        lambda harness, t, tr, s: got.append((harness, t, tr, s)) or ["x"])
    assert gh._req_checklist_missing("T", [1], "S") == ["x"]
    assert got[0][0] is sys.modules[gh.__name__]
    assert got[0][1:] == ("T", [1], "S")
