# -*- coding: utf-8 -*-
"""Offline characterization tests for extracted gama_final_verify_run + harness wrapper."""
import json as _json
import os
import re
import subprocess
import types

import pytest

import gama_final_verify_run as fvr
import gama_harness as g


class Var:
    def __init__(self, v=""):
        self.v = v

    def get(self):
        return self.v


def _touch(p, text=""):
    os.makedirs(os.path.dirname(str(p)), exist_ok=True)
    with open(str(p), "w") as f:
        f.write(text)
    return str(p)


def _write_idx(traj):
    idx = -1
    for i, t in enumerate(traj or []):
        if isinstance(t, dict) and t.get("tool") in ("write", "edit", "write_file"):
            idx = i
    return idx


def make_h(tmp_path, **over):
    """Fake harness namespace; records calls in h.calls / h.logs."""
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    h = types.SimpleNamespace()
    h.calls = []
    h.logs = []
    h.WORKDIR = str(work)
    h._HARBOR_BRIDGE_V = Var("")
    h._HARBOR_BRIDGE_BY_SID = {}
    h._SHELL_CODE_EXTS = (".py", ".js", ".go")
    h._code_like = lambda t: bool(t and "```" in str(t))
    h._ct_shell_targets = lambda cmd, cwd: []
    h._cwd_effective = lambda: str(work)
    h._ftv_agent_full_run = lambda traj: None
    h._ftv_baseline = lambda *a, **k: (None, False)
    h._ftv_failures = lambda out: set(re.findall(r"FAILED (\S+)", str(out or "")))
    h._ftv_none = lambda why, sid: None
    h._ftv_project_root = lambda root: root
    h._ftv_test_files = lambda root, limit=60: sorted(
        os.path.join(dp, f) for dp, _, fs in os.walk(root) for f in fs
        if f.startswith("test_") and f.endswith(".py"))
    h._last_write_idx = _write_idx
    h._re = re
    h._repo_py = lambda root: "py"
    h._test_output_failed = lambda out: "FAILED" in str(out or "")
    h.json = _json
    h.log = lambda msg, *a, **k: h.logs.append(str(msg))
    h.os = os
    h.shutil = types.SimpleNamespace(which=lambda n: "/bin/" + n)
    h.subprocess = types.SimpleNamespace(
        run=lambda argv, **kw: types.SimpleNamespace(returncode=0, stderr=b"", stdout=b""))

    def run(argv, cwd, label, lang, timeout, env_extra=None):
        h.calls.append((list(argv), cwd, label, lang, timeout, env_extra))
        return dict(h.run_result)
    h._ftv_run = run
    h.run_result = {"ok": True, "cmd": "x", "lang": "python", "rc": 0, "out": "ok", "sec": 1.0}
    for k, v in over.items():
        setattr(h, k, v)
    return h


@pytest.fixture
def proj(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_FINAL_TEST_VERIFY", raising=False)
    monkeypatch.delenv("GAMA_FTV_TRUST_FULL", raising=False)
    monkeypatch.delenv("GAMA_FTV_TARGET_ONLY", raising=False)
    p = tmp_path / "proj"
    src = _touch(p / "foo.py", "x=1\n")
    _touch(p / "tests" / "test_foo.py", "import foo\n")
    traj = [{"tool": "write", "args": {"path": src}, "ok": True}]
    return types.SimpleNamespace(root=str(p), src=src, traj=traj)


def fv(h, traj, text=None, sid="s1"):
    return fvr.final_test_verify(h, sid, traj, text=text)


# ---------------- early exits ----------------

def test_harbor_bridge_var_skips(tmp_path, proj):
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    h._HARBOR_BRIDGE_V = Var("bridge")
    assert fv(h, proj.traj) == ("none", "harbor_bridge")
    assert h.calls == []


def test_harbor_bridge_by_sid_skips(tmp_path, proj):
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    h._HARBOR_BRIDGE_BY_SID["s1"] = "b"
    assert fv(h, proj.traj, sid="s1") == ("none", "harbor_bridge")
    assert fv(h, proj.traj, sid="other") != ("none", "harbor_bridge")


def test_killswitch(tmp_path, proj, monkeypatch):
    monkeypatch.setenv("GAMA_FINAL_TEST_VERIFY", "off")
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    assert fv(h, proj.traj) == ("none", "early")
    assert h.calls == []


def test_no_writes(tmp_path, proj):
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    assert fv(h, []) == ("none", "early")
    assert fv(h, None) == ("none", "early")


def test_not_code(tmp_path):
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    f = _touch(tmp_path / "docs" / "notes.txt", "hi")
    traj = [{"tool": "write", "args": {"path": f}}]
    assert fv(h, traj, text="plain prose") == ("none", "early")
    assert h.calls == []


def test_exception_returns_none(tmp_path, proj):
    def boom(traj):
        raise RuntimeError("x")
    h = make_h(tmp_path, _last_write_idx=boom)
    assert fv(h, proj.traj) is None


def test_root_not_dir(tmp_path):
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    traj = [{"tool": "write", "args": {"path": "/nonexistent_dir_zz/a.py"}}]
    assert fv(h, traj) == ("none", "early")


def test_workdir_root_skipped(tmp_path):
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    f = _touch(tmp_path / "work" / "a.py", "x")
    assert fv(h, [{"tool": "write", "args": {"path": f}}]) == ("none", "early")


def test_run_all_sh_root_skipped(tmp_path, proj):
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    _touch(os.path.join(proj.root, "tests", "run_all.sh"), "")
    assert fv(h, proj.traj) == ("none", "early")


# ---------------- trust full-run ----------------

def test_trust_target_only(tmp_path, proj):
    h = make_h(tmp_path, _ftv_agent_full_run=lambda traj: ("pytest -q", "5 passed"))
    r = fv(h, proj.traj)
    assert r["ok"] is True and r["trusted"] == "agent_f2p" and r["cmd"] == "pytest -q"
    assert h.calls == []


def test_trust_full_suite(tmp_path, proj, monkeypatch):
    monkeypatch.setenv("GAMA_FTV_TARGET_ONLY", "0")
    h = make_h(tmp_path, _ftv_agent_full_run=lambda traj: ("pytest", "ok"))
    r = fv(h, proj.traj)
    assert r["trusted"] == "agent_full_suite"
    assert any("FTV_TRUST_FULL_RUN_V1" in m for m in h.logs)


def test_trust_disabled(tmp_path, proj, monkeypatch):
    monkeypatch.setenv("GAMA_FTV_TRUST_FULL", "0")
    h = make_h(tmp_path, _ftv_agent_full_run=lambda traj: ("pytest", "ok"))
    r = fv(h, proj.traj)
    assert "trusted" not in r and h.calls


# ---------------- python path ----------------

def test_main_no_tests(tmp_path):
    """Python write with no test files and no config -> early None."""
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    f = _touch(tmp_path / "solo" / "bar.py", "x")
    assert fv(h, [{"tool": "write", "args": {"path": f}}]) == ("none", "early")
    assert any("nema test fajlova" in m for m in h.logs)
    assert h.calls == []


def test_no_matching_tests(tmp_path, proj):
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    _touch(os.path.join(proj.root, "tests", "test_foo.py"), "unrelated\n")
    other = _touch(os.path.join(proj.root, "zzz.py"), "x")
    r = fv(h, [{"tool": "write", "args": {"path": other}}])
    assert r == ("none", "no_matching_tests")


def test_full_run_green(tmp_path, proj):
    h = make_h(tmp_path)
    r = fv(h, proj.traj)
    assert r["ok"] is True and r["n_files"] == 1
    argv, cwd, label, lang, to, env = h.calls[0]
    assert argv[:4] == ["py", "-m", "pytest", "-q"]
    assert argv[-1] == os.path.join("tests", "test_foo.py")
    assert cwd == proj.root and lang == "python" and to == 150


def test_full_run_failed_baseline_new(tmp_path, proj):
    h = make_h(tmp_path)
    h.run_result = {"ok": False, "rc": 1, "out": "FAILED a::t1\nFAILED a::t2", "sec": 1}
    h._ftv_baseline = lambda *a, **k: ({"a::t1"}, True)
    r = fv(h, proj.traj)
    assert r["ok"] is False and r["new_failures"] == 1 and r["baseline_failed"] == 1
    assert r["new_failures_list"] == ["a::t2"] and r["rc_raw"] == 1


def test_baseline_delta_zero_flips_ok(tmp_path, proj):
    h = make_h(tmp_path)
    h.run_result = {"ok": False, "rc": 1, "out": "FAILED a::t1", "sec": 1}
    h._ftv_baseline = lambda *a, **k: ({"a::t1"}, True)
    r = fv(h, proj.traj)
    assert r["ok"] is True and "base-red" in r["note"]
    assert any("FTV_BASELINE_DELTA_V1" in m for m in h.logs)


def test_baseline_not_ok_leaves_result(tmp_path, proj):
    h = make_h(tmp_path)
    h.run_result = {"ok": False, "rc": 1, "out": "FAILED a::t1", "sec": 1}
    r = fv(h, proj.traj)
    assert r["ok"] is False and "new_failures" not in r


def test_baseline_skipped_on_collect_rc(tmp_path, proj):
    called = []
    h = make_h(tmp_path)
    h.run_result = {"ok": False, "rc": 5, "out": "no tests ran", "sec": 1}
    h._ftv_baseline = lambda *a, **k: called.append(1) or (set(), True)
    r = fv(h, proj.traj)
    assert r["ok"] is False and not called


def test_timeout_skipped(tmp_path, proj):
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    h.run_result = {"skipped": True, "timeout": True}
    assert fv(h, proj.traj) == ("none", "early")


def test_timeout_result_passthrough(tmp_path, proj):
    h = make_h(tmp_path)
    h.run_result = {"ok": False, "rc": -9, "timeout": True, "out": "", "sec": 150}
    r = fv(h, proj.traj)
    assert r["timeout"] is True and r["ok"] is False


def test_probe_failed(tmp_path, proj):
    h = make_h(tmp_path)
    h.subprocess = types.SimpleNamespace(
        run=lambda argv, **kw: types.SimpleNamespace(returncode=1, stderr=b"no pytest"))
    r = fv(h, proj.traj)
    assert r["note"] == "probe_failed" and r["ok"] is False and r["lang"] == "python"
    assert h.calls == []


def test_probe_exception(tmp_path, proj):
    def raiser(argv, **kw):
        raise OSError("nope")
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    h.subprocess = types.SimpleNamespace(run=raiser)
    assert fv(h, proj.traj) == ("none", "early")
    assert any("probe_exc" in m for m in h.logs)


def test_script_test_trusted(tmp_path, proj):
    h = make_h(tmp_path)
    h.run_result = {"ok": False, "rc": 5, "out": "no tests ran", "sec": 2}
    traj = proj.traj + [{"tool": "run", "ok": True,
                         "args": {"cmd": "python3 foo.py"},
                         "result": {"rc": 0, "out": "all good"}}]
    r = fv(h, traj)
    assert r["ok"] is True and r["trusted"] == "agent_script" and r["rc"] == 0


def test_script_test_not_trusted_when_output_failed(tmp_path, proj):
    h = make_h(tmp_path)
    h.run_result = {"ok": False, "rc": 5, "out": "no tests ran", "sec": 2}
    traj = proj.traj + [{"tool": "run", "ok": True,
                         "args": {"cmd": "python3 foo.py"},
                         "result": {"rc": 0, "out": "FAILED x"}}]
    assert fv(h, traj)["ok"] is False


def test_auto_collection_with_config(tmp_path):
    h = make_h(tmp_path, _ftv_test_files=lambda root, limit=60: [])
    p = tmp_path / "cfgp"
    f = _touch(p / "m.py", "x")
    _touch(p / "pytest.ini", "[pytest]\n")
    r = fv(h, [{"tool": "write", "args": {"path": f}}])
    assert r["n_files"] == 0
    assert h.calls[0][0][-1] == "." and h.calls[0][4] == 120


def test_auto_collection_skipped(tmp_path):
    h = make_h(tmp_path, _ftv_test_files=lambda root, limit=60: [],
               _ftv_none=lambda why, sid: ("none", why))
    h.run_result = {"skipped": True}
    p = tmp_path / "cfgp"
    f = _touch(p / "m.py", "x")
    _touch(p / "pyproject.toml", "[tool.pytest.ini_options]\n")
    assert fv(h, [{"tool": "write", "args": {"path": f}}]) == ("none", "early")
    assert any("auto-kolekcija skipped" in m for m in h.logs)


def test_many_files_trimmed_to_8(tmp_path):
    p = tmp_path / "many"
    f = _touch(p / "m.py", "x")
    files = [_touch(p / "tests" / ("test_%d.py" % i), "m") for i in range(12)]
    h = make_h(tmp_path, _ftv_test_files=lambda root, limit=60: list(files))
    r = fv(h, [{"tool": "write", "args": {"path": f}}])
    assert r["n_files"] == 8


# ---------------- shell targets ----------------

def test_shell_target_parsing(tmp_path, proj):
    seen = []

    def targets(cmd, cwd):
        seen.append((cmd, cwd))
        return [proj.src]
    h = make_h(tmp_path, _ct_shell_targets=targets)
    traj = [{"tool": "write", "args": {"cmd": "cat > foo.py", "cwd": proj.root}}]
    r = fv(h, traj)
    assert seen == [("cat > foo.py", proj.root)]
    assert r["ok"] is True and h.calls[0][1] == proj.root


def test_shell_target_non_code_ext_ignored(tmp_path):
    f = _touch(tmp_path / "w" / "a.txt", "x")
    h = make_h(tmp_path, _ct_shell_targets=lambda c, w: [f],
               _ftv_none=lambda why, sid: ("none", why))
    traj = [{"tool": "write", "args": {"command": "echo > a.txt"}}]
    assert fv(h, traj) == ("none", "early")


# ---------------- other languages ----------------

def test_go_module(tmp_path):
    p = tmp_path / "gop"
    f = _touch(p / "main.go", "package main")
    _touch(p / "go.mod", "module x")
    h = make_h(tmp_path)
    h.run_result = {"ok": True, "rc": 0, "lang": "go"}
    r = fv(h, [{"tool": "write", "args": {"path": f}}])
    assert r["ok"] is True
    argv, cwd, label, lang, to, env = h.calls[0]
    assert argv == ["go", "test", "./..."] and env == {"GOFLAGS": "-mod=mod"} and to == 240


def test_go_missing_binary(tmp_path):
    p = tmp_path / "gop"
    f = _touch(p / "main.go", "package main")
    _touch(p / "go.mod", "module x")
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    h.shutil = types.SimpleNamespace(which=lambda n: None)
    assert fv(h, [{"tool": "write", "args": {"path": f}}]) == ("none", "early")


def test_node_without_modules_skipped(tmp_path):
    p = tmp_path / "np"
    f = _touch(p / "a.js", "x")
    _touch(p / "package.json", _json.dumps({"scripts": {"test": "jest"}}))
    h = make_h(tmp_path, _ftv_none=lambda why, sid: ("none", why))
    assert fv(h, [{"tool": "write", "args": {"path": f}}]) == ("none", "early")
    assert h.calls == []


def test_node_with_modules_runs(tmp_path):
    p = tmp_path / "np"
    f = _touch(p / "a.js", "x")
    _touch(p / "package.json", _json.dumps({"scripts": {"test": "jest"}}))
    os.makedirs(p / "node_modules")
    h = make_h(tmp_path)
    r = fv(h, [{"tool": "write", "args": {"path": f}}])
    assert r["n_files"] == 0 and h.calls[0][0] == ["npm", "test", "--silent"]


def test_node_script_node_test_without_modules(tmp_path):
    p = tmp_path / "np"
    f = _touch(p / "a.js", "x")
    _touch(p / "package.json", _json.dumps({"scripts": {"test": "node --test"}}))
    h = make_h(tmp_path)
    fv(h, [{"tool": "write", "args": {"path": f}}])
    assert h.calls and h.calls[0][3] == "node"


def test_rust_needs_lock(tmp_path):
    p = tmp_path / "rs"
    f = _touch(p / "lib.rs", "x")
    _touch(p / "Cargo.toml", "")
    h = make_h(tmp_path)
    assert fv(h, [{"tool": "write", "args": {"path": f}}]) is None
    _touch(p / "Cargo.lock", "")
    fv(h, [{"tool": "write", "args": {"path": f}}])
    assert h.calls[0][0] == ["cargo", "test", "-q"]
    assert h.calls[0][5] == {"CARGO_NET_OFFLINE": "true"}


# ---------------- wrapper / live harness seams ----------------

def test_wrapper_forwards_text_kwarg(monkeypatch):
    seen = {}

    def fake(harness, sid, traj, text=None):
        seen.update(h=harness, sid=sid, traj=traj, text=text)
        return "R"
    monkeypatch.setattr(g, "_final_test_verify_core", fake)
    assert g._final_test_verify("s", [1], text="T") == "R"
    assert seen["h"] is g and seen["text"] == "T" and seen["traj"] == [1]
    g._final_test_verify("s", [1])
    assert seen["text"] is None


def test_wrapper_is_module_function():
    assert g._final_test_verify_core is fvr.final_test_verify


def test_live_harness_seams_exist():
    for name in ("WORKDIR", "_HARBOR_BRIDGE_V", "_HARBOR_BRIDGE_BY_SID", "_SHELL_CODE_EXTS",
                 "_code_like", "_ct_shell_targets", "_cwd_effective", "_ftv_agent_full_run",
                 "_ftv_baseline", "_ftv_failures", "_ftv_none", "_ftv_project_root",
                 "_ftv_run", "_ftv_test_files", "_last_write_idx", "_re", "_repo_py",
                 "_test_output_failed", "json", "log", "os", "shutil", "subprocess", "time"):
        assert hasattr(g, name), name


def test_live_no_writes_and_killswitch(monkeypatch):
    monkeypatch.delenv("GAMA_FINAL_TEST_VERIFY", raising=False)
    monkeypatch.delenv("GAMA_HARBOR_BRIDGE", raising=False)
    assert g._final_test_verify("sid-none", [], "") in (None, g._ftv_none("early", "sid-none"))
    monkeypatch.setenv("GAMA_FINAL_TEST_VERIFY", "0")
    traj = [{"tool": "write", "args": {"path": "/tmp/x.py"}}]
    assert g._final_test_verify("sid-none", traj, "") in (None, g._ftv_none("early", "sid-none"))


def test_live_wrapper_uses_monkeypatched_seam(monkeypatch, tmp_path):
    monkeypatch.delenv("GAMA_FINAL_TEST_VERIFY", raising=False)
    monkeypatch.setattr(g, "_HARBOR_BRIDGE_BY_SID", {"sx": "b"})
    monkeypatch.setattr(g, "_ftv_none", lambda why, sid: ("none", why))
    assert g._final_test_verify("sx", [{"tool": "write", "args": {"path": "a.py"}}]) == ("none", "harbor_bridge")
