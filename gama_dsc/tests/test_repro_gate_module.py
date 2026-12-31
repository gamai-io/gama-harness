"""Offline characterization tests for gama_repro_gate and the gama_harness _repro_gate wrapper."""
import os
import re
import shutil
import subprocess
import sys
import types
from types import SimpleNamespace

import pytest

import gama_harness as g
import gama_repro_gate as rg

TEXT = "please fix this bug in the parser"
OK_LOG = "REPRO_GATE_V1: OK (base rc=1, work rc=0, 0.0s)"


def _cp(rc=0, out="", err=""):
    return SimpleNamespace(returncode=rc, stdout=out, stderr=err)


class Run:
    def __init__(self, results=None):
        self.results = list(results or [])
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        r = self.results.pop(0) if self.results else _cp()
        if isinstance(r, BaseException):
            raise r
        return r


class Env:
    """Repo, base dir, fake harness namespace and fake gama_evidence module."""

    def __init__(self, tmp_path, monkeypatch):
        self.repo = tmp_path / "repo"
        self.repo.mkdir()
        (self.repo / "repro.py").write_text("print('x')\n")
        self.base = tmp_path / "base"
        self.base.mkdir()
        self.logs = []
        self.seen = {}
        self.allow = True
        self.run = Run([_cp(0), _cp(1)])
        self.write_idx = 3
        self.ev = SimpleNamespace(
            bundle=None, base=str(self.base), base_dir_val=str(self.base),
            get=lambda sid: self.ev.bundle,
            has_edits=lambda b: bool(b.get("edits")),
            green_test=lambda b: bool(b.get("green")),
            ensure_base=lambda sid, repo: self.ev.base,
            base_dir=lambda sid: self.ev.base_dir_val,
        )
        mod = types.ModuleType("gama_evidence")
        for k in ("get", "has_edits", "green_test", "ensure_base", "base_dir"):
            setattr(mod, k, (lambda name: lambda *a, **kw: getattr(self.ev, name)(*a, **kw))(k))
        monkeypatch.setitem(sys.modules, "gama_evidence", mod)
        monkeypatch.delenv("GAMA_REPRO_GATE", raising=False)
        monkeypatch.delenv("GAMA_PROJECT_DIR", raising=False)
        self.intent_calls = []
        self.h = SimpleNamespace(
            _REPRO_SEEN=self.seen,
            _intent_allows=self._intent,
            _last_write_idx=lambda traj: self.write_idx,
            _re=re,
            _repo_from_text=lambda t: str(self.repo),
            _repo_py=lambda r: "PY",
            log=self.logs.append,
            os=os,
            shutil=shutil,
            subprocess=SimpleNamespace(run=self.run),
            time=SimpleNamespace(time=lambda: 100.0),
        )

    def _intent(self, name, text="", sid=""):
        self.intent_calls.append((name, text, sid))
        return self.allow

    def traj(self):
        return [{"tool": "run_cmd", "ok": True, "args": {"cmd": "python repro.py"}}]

    def go(self, out=None, text=TEXT, sid="s1"):
        out = {"trajectory": self.traj()} if out is None else out
        return rg.repro_gate(self.h, out, text, sid=sid)


@pytest.fixture
def env(tmp_path, monkeypatch):
    return Env(tmp_path, monkeypatch)


# ---- skip paths -------------------------------------------------------------

@pytest.mark.parametrize("v", ["0", "false", "OFF", " no "])
def test_env_disabled(env, monkeypatch, v):
    monkeypatch.setenv("GAMA_REPRO_GATE", v)
    assert env.go() is None
    assert env.intent_calls == [] and env.run.calls == []


def test_intent_blocks(env):
    env.allow = False
    assert env.go() is None
    assert env.intent_calls == [("repro", TEXT, "s1")]
    assert env.run.calls == []


def test_out_not_dict(env):
    assert env.go(out=[1]) is None
    assert env.go(out="x") is None
    assert env.run.calls == []


@pytest.mark.parametrize("t", ["add a feature", "", None])
def test_not_bugfix_text(env, t):
    assert env.go(text=t) is None
    assert env.run.calls == []


@pytest.mark.parametrize("t", ["poprava", "ne radi", "repro", "issue", "FAILING", "greška"])
def test_bugfix_text_matches(env, t):
    assert env.go(text=t) is None or True
    assert env.run.calls  # got past the text filter


def test_bundle_edits_green_skips_and_logs(env):
    env.ev.bundle = {"edits": 1, "green": 1}
    assert env.go(sid="abc") is None
    assert env.logs == ["REPRO_GATE_SKIP_V1: bundle ima izmjenu + zelen test sid=abc"]
    assert env.run.calls == []


def test_bundle_without_green_continues(env):
    env.ev.bundle = {"edits": 1}
    env.go()
    assert len(env.run.calls) == 2


def test_evidence_exception_ignored(env):
    def boom(sid):
        raise RuntimeError("x")
    env.ev.get = boom
    # evidence.get failure in base metadata lookup aborts gate after the work run
    assert env.go() is None
    assert len(env.run.calls) == 1


def test_repo_missing(env):
    env.h._repo_from_text = lambda t: ""
    assert env.go() is None
    env.h._repo_from_text = lambda t: "/nonexistent/zzz"
    assert env.go() is None
    assert env.run.calls == []


def test_repo_from_env_fallback(env, monkeypatch):
    env.h._repo_from_text = lambda t: ""
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(env.repo))
    env.go()
    assert len(env.run.calls) == 2


# ---- no repro script --------------------------------------------------------

def _no_script(tool="fs_edit", path="a.py", ok=True):
    return {"trajectory": [None, {"tool": tool, "ok": ok, "args": {"path": path}}]}


def test_no_script_no_write(env):
    env.write_idx = -1
    assert env.go(out=_no_script()) is None
    assert env.seen == {}


@pytest.mark.parametrize("tool,path,ok", [
    ("fs_edit", "README.md", True), ("fs_edit", "a.py", False), ("run_cmd", "a.py", True)])
def test_no_script_no_code_write(env, tool, path, ok):
    assert env.go(out=_no_script(tool, path, ok)) is None
    assert env.seen == {}


def test_no_script_hint_once(env):
    r = env.go(out=_no_script())
    assert r[0] == "nemas repro skriptu" and "repro.py" in r[1]
    assert env.seen == {"s1|repro|nema": 1}
    assert env.go(out=_no_script()) is None
    assert env.go(out=_no_script(), sid="s2")[0] == "nemas repro skriptu"
    assert env.run.calls == []


def test_no_script_file_arg_and_none_sid(env):
    out = {"trajectory": [{"tool": "apply_patch", "ok": True, "args": {"file": "X.TS"}}]}
    assert env.go(out=out, sid=None)[0] == "nemas repro skriptu"
    assert "|repro|nema" in env.seen


def test_no_script_trajectory_error_assumes_code(env):
    class Bad(list):
        n = 0

        def __iter__(self):
            Bad.n += 1
            if Bad.n > 1:
                raise RuntimeError("x")
            return super().__iter__()
    out = {"trajectory": Bad([{"args": {"path": "nope.py"}}])}
    assert env.go(out=out)[0] == "nemas repro skriptu"


def test_script_path_arg_missing_file(env):
    out = {"trajectory": [{"args": {"path": "missing_repro.py"}}]}
    env.write_idx = -1
    assert env.go(out=out) is None
    assert env.run.calls == []


def test_nondict_trajectory_items_skipped(env):
    out = {"trajectory": ["x", {"args": {"cmd": "python repro.py"}}]}
    env.go(out=out)
    assert len(env.run.calls) == 2


# ---- repro runs -------------------------------------------------------------

def test_work_fails(env):
    env.run.results = [_cp(2, "o" * 700, "ERR"), _cp(1)]
    r = env.go()
    assert r[0] == "repro pada i poslije tvoje izmjene"
    assert r[1].startswith("Tvoj repro i dalje pada:\n") and "ERR" in r[1]
    body = r[1].split("\n")[1]
    assert len(body) == 600 and body.endswith("ERR")
    assert env.seen == {"s1|repro|pada": 1}
    assert "REPRO_GATE_V1: repro PADA i poslije izmjene (rc=2)" in env.logs
    argv, kw = env.run.calls[0]
    assert argv == ["PY", "repro.py"] and kw["cwd"] == str(env.repo) and kw["timeout"] == 60
    assert kw["env"]["PYTHONDONTWRITEBYTECODE"] == "1"


def test_pytest_addopts_removed(env, monkeypatch):
    monkeypatch.setenv("PYTEST_ADDOPTS", "-x")
    env.go()
    assert all("PYTEST_ADDOPTS" not in kw["env"] for _, kw in env.run.calls)


def test_work_fails_dedup(env):
    env.run.results = [_cp(1), _cp(1), _cp(1), _cp(1)]
    assert env.go() is not None
    assert env.go() is None


def test_passes_on_base(env):
    env.run.results = [_cp(0), _cp(0)]
    r = env.go()
    assert r[0] == "repro ne reprodukuje bug"
    assert env.seen == {"s1|repro|base_ok": 1}
    assert "REPRO_GATE_V1: repro prolazi i na base kodu -> nije reprodukovao bug" in env.logs


def test_success_ok(env):
    assert env.go() is None
    assert env.seen == {"s1|repro|ok": 1}
    assert env.logs[-1] == OK_LOG
    assert any(x.startswith("REPRO_GATE_BASE_V1: method=None base=") for x in env.logs)
    argv, kw = env.run.calls[1]
    assert argv == ["PY", os.path.join(str(env.base), "repro.py")] and kw["cwd"] == str(env.base)
    assert (env.base / "repro.py").read_text() == "print('x')\n"


def test_success_dedup_second_call(env):
    env.run.results = [_cp(0), _cp(1), _cp(0), _cp(1)]
    env.go()
    n = len(env.logs)
    assert env.go() is None
    assert OK_LOG not in env.logs[n:]


def test_base_method_logged(env):
    env.ev.bundle = {"base": {"method": "copy"}}
    env.go()
    assert any("method=copy" in x for x in env.logs)


def test_abs_path_replaced_in_base_copy(env):
    (env.repo / "repro.py").write_text("P=%r\n" % str(env.repo))
    env.go()
    assert (env.base / "repro.py").read_text() == "P=%r\n" % str(env.base)
    assert "REPRO_GATE_ABS_REPLACED_V1: %s -> %s" % (env.repo, env.base) in env.logs


def test_empty_script_copyfile(env):
    (env.repo / "repro.py").write_text("")
    env.go()
    assert (env.base / "repro.py").exists()


def test_pycache_removed(env):
    pc = env.repo / "__pycache__"
    pc.mkdir()
    (pc / "a.pyc").write_text("x")
    env.go()
    assert not pc.exists()


def test_nested_script_relpath(env):
    (env.repo / "sub").mkdir()
    (env.repo / "sub" / "my_repro.py").write_text("1\n")
    out = {"trajectory": [{"args": {"path": str(env.repo / "sub" / "my_repro.py")}}]}
    env.go(out=out)
    assert env.run.calls[0][0] == ["PY", os.path.join("sub", "my_repro.py")]
    assert (env.base / "sub" / "my_repro.py").exists()


def test_script_outside_repo_uses_abs_and_basename(env, tmp_path):
    ext = tmp_path / "ext_repro.py"
    ext.write_text("1\n")
    out = {"trajectory": [{"args": {"path": str(ext)}}]}
    env.go(out=out)
    assert env.run.calls[0][0] == ["PY", str(ext)]
    assert (env.base / "ext_repro.py").exists()


# ---- error / timeout paths --------------------------------------------------

def test_work_run_timeout(env):
    env.run.results = [subprocess.TimeoutExpired("x", 60)]
    assert env.go() is None
    assert env.seen == {} and len(env.run.calls) == 1


def test_work_run_oserror(env):
    env.run.results = [OSError("nope")]
    assert env.go() is None
    assert env.seen == {}


def test_base_run_timeout(env):
    env.run.results = [_cp(0), subprocess.TimeoutExpired("x", 60)]
    assert env.go() is None
    assert env.seen == {}


@pytest.mark.parametrize("base,bdir", [("", ""), ("/nonexistent/b", "/nonexistent/b")])
def test_no_base_snapshot(env, base, bdir):
    env.ev.base, env.ev.base_dir_val = base, bdir
    assert env.go() is None
    assert env.logs[-1] == "REPRO_GATE_SKIP_V1: nema pravog base snapshot-a sid=s1"
    assert len(env.run.calls) == 1


def test_base_dir_fallback(env):
    env.ev.base = None
    assert env.go() is None
    assert env.seen == {"s1|repro|ok": 1}


def test_ensure_base_raises(env):
    def boom(sid, repo):
        raise RuntimeError("x")
    env.ev.ensure_base = boom
    assert env.go() is None
    assert env.seen == {}


def test_outer_exception_swallowed(env):
    env.h._intent_allows = lambda *a, **k: 1 / 0
    assert env.go() is None


def test_missing_harness_attr_raises_attributeerror():
    with pytest.raises(AttributeError):
        rg.repro_gate(SimpleNamespace(), {}, TEXT)


# ---- wrapper / live seam ----------------------------------------------------

def test_wrapper_delegates_with_sid_kwarg(monkeypatch):
    seen = {}

    def fake(h, out, text, sid=""):
        seen.update(h=h, out=out, text=text, sid=sid)
        return ("r", "h")
    monkeypatch.setattr(g, "_repro_gate_core", fake)
    assert g._repro_gate({"a": 1}, "t", sid="S") == ("r", "h")
    assert seen == {"h": sys.modules[g.__name__], "out": {"a": 1}, "text": "t", "sid": "S"}
    g._repro_gate({}, "t")
    assert seen["sid"] == ""


def test_wrapper_core_is_module_function():
    assert g._repro_gate_core is rg.repro_gate


def test_live_harness_has_required_attrs():
    for n in ("_REPRO_SEEN", "_intent_allows", "_last_write_idx", "_re", "_repo_from_text",
              "_repo_py", "log", "os", "shutil", "subprocess", "time"):
        assert hasattr(g, n), n
    assert isinstance(g._REPRO_SEEN, dict)


def test_live_harness_non_dict_and_disabled(monkeypatch):
    assert g._repro_gate("notdict", TEXT, sid="live") is None
    monkeypatch.setenv("GAMA_REPRO_GATE", "off")
    assert g._repro_gate({"trajectory": []}, TEXT, sid="live") is None
