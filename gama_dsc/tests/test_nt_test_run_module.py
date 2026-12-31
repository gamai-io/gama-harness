"""Offline characterization tests for gama_nt_test_run.nt_test_run and harness wrapper g._nt_test_run."""
import os
import re
import shutil
import threading
import time
import types

import pytest

import gama_nt_test_run as m
import gama_harness as g


class _Var:
    def __init__(self, v=""):
        self.v = v

    def get(self):
        return self.v


class Env:
    """Builds fake harness + records _nt_run calls (module-global injected)."""

    def __init__(self, tmp_path, monkeypatch, **kw):
        self.calls = []
        self.stream_calls = []
        self.logs = []
        self.owner = kw.get("owner", False)
        self.external = kw.get("external", False)
        self.results = kw.get("results", {})  # key: first-argv-joined prefix -> dict
        self.default_result = kw.get("default_result", {"ok": True, "rc": 0, "out": "1 passed", "err": ""})
        self.roots_ok = kw.get("roots_ok", True)
        self.purged = []
        self.tfiles = kw.get("tfiles", [])
        self.tests_ran_calls = []
        self.tests_ran_raises = kw.get("tests_ran_raises", False)
        self.last_write = kw.get("last_write", {})
        self.sid = _Var(kw.get("sid", "s1"))
        self.tls = threading.local()
        self.tmp = str(tmp_path)

        def _nt_run(argv, cwd, timeout, env_extra=None, bg=False):
            self.calls.append((list(argv), cwd, timeout, env_extra, bg))
            for k, v in self.results.items():
                if " ".join(argv).startswith(k):
                    return dict(v)
            return dict(self.default_result)

        monkeypatch.setattr(m, "_nt_run", _nt_run, raising=False)

        def _nt_stream(argv, cwd, env_extra, persistent=False):
            self.stream_calls.append((list(argv), cwd, env_extra, persistent))
            return {"ok": True, "rc": 0, "out": "streamed", "err": "", "streamed": True}

        def _tests_ran(cmd, text):
            self.tests_ran_calls.append((cmd, text))
            if self.tests_ran_raises:
                raise RuntimeError("boom")
            return "passed" in text

        def _purge(cwd):
            self.purged.append(cwd)
            return 3

        self.ns = types.SimpleNamespace(
            _CUR_SID_V=self.sid,
            _LAST_WRITE=self.last_write,
            _NT_CMD_ALLOW=("pytest", "python3", "python", "bash", "sh", "node", "npm", "go"),
            _NT_DESTR=re.compile(r"\brm\s+-rf\b|\bmkfs\b"),
            _NT_SHELL_META=("|", "&", ";", ">", "<", "`", "$("),
            _WT_TLS=self.tls,
            _default_tool_cwd=lambda: self.tmp,
            _external_profile=lambda: self.external,
            _fs_ok=lambda p: os.path.realpath(p) if self.roots_ok else None,
            _ftv_test_files=lambda cwd, limit=60: list(self.tfiles),
            _nt_in_roots=lambda p: os.path.realpath(p) if self.roots_ok else None,
            _nt_purge_pycache=_purge,
            _nt_stream=_nt_stream,
            _nt_tests_ran=_tests_ran,
            _owner_active=lambda: self.owner,
            _repo_py=lambda cwd: "PY",
            _nt_run=_nt_run,
            log=lambda *a, **k: self.logs.append(a),
            os=os,
            shutil=shutil,
            time=time,
        )

    def run(self, args):
        return m.nt_test_run(self.ns, args)


@pytest.fixture
def env(tmp_path, monkeypatch):
    return Env(tmp_path, monkeypatch)


# ---------- cwd resolution ----------

def test_cwd_default_used_and_purged(env, tmp_path):
    (tmp_path / "tests").mkdir()
    r = env.run({})
    assert r["ok"] and r["pycache_purged"] == 3
    assert env.purged == [os.path.realpath(str(tmp_path))]
    assert env.calls[0][0] == ["PY", "-m", "pytest", "-q", "tests/"]


def test_cwd_missing_denied(env, tmp_path):
    r = env.run({"cwd": str(tmp_path / "nope")})
    assert r["ok"] is False and r["code"] == 403 and "cwd not allowed" in r["err"]


def test_cwd_outside_roots_denied(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, roots_ok=False)
    r = e.run({"cwd": str(tmp_path)})
    assert r["code"] == 403
    assert e.purged == []


def test_cwd_from_wt_tls(env, tmp_path):
    d = tmp_path / "wt"
    d.mkdir()
    (d / "tests").mkdir()
    env.tls.dir = str(d)
    env.run({})
    assert env.calls[0][1] == os.path.realpath(str(d))


def test_cwd_arg_overrides_tls(env, tmp_path):
    d = tmp_path / "a"
    d.mkdir()
    env.tls.dir = str(tmp_path)
    env.run({"cwd": str(d), "cmd": "pytest -q"})
    assert env.calls[0][1] == os.path.realpath(str(d))


def test_owner_bypass_ignores_roots(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, owner=True, roots_ok=False)
    r = e.run({"cwd": str(tmp_path), "cmd": "pytest"})
    assert r["ok"] is True


def test_owner_missing_dir_denied(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, owner=True)
    assert e.run({"cwd": str(tmp_path / "x")})["code"] == 403


def test_external_profile_uses_fs_ok(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, external=True, roots_ok=False)
    assert e.run({"cwd": str(tmp_path), "cmd": "pytest"})["code"] == 403
    e2 = Env(tmp_path, monkeypatch, external=True, roots_ok=True)
    assert e2.run({"cwd": str(tmp_path), "cmd": "pytest"})["ok"] is True


# ---------- timeout ----------

def test_timeout_default_300(env):
    env.run({"cmd": "pytest"})
    assert env.calls[0][2] == 300


def test_timeout_arg_and_floor(env):
    env.run({"cmd": "pytest", "timeout": 50})
    assert env.calls[0][2] == 50
    env.run({"cmd": "pytest", "timeout": 1})
    assert env.calls[1][2] == 5


def test_timeout_capped_by_env(env, monkeypatch):
    monkeypatch.setenv("GAMA_TEST_RUN_TIMEOUT", "60")
    env.run({"cmd": "pytest", "timeout": 500})
    assert env.calls[0][2] == 60


def test_timeout_bad_value_falls_back_120(env):
    env.run({"cmd": "pytest", "timeout": "abc"})
    assert env.calls[0][2] == 120


# ---------- cmd gates ----------

@pytest.mark.parametrize("meta", ["|", "&", ";", ">", "<", "`", "$("])
def test_shell_meta_blocked(env, meta):
    r = env.run({"cmd": "pytest a %s b" % meta})
    assert r["ok"] is False and r["code"] == 403 and "shell" in r["err"]
    assert env.calls == []


def test_shell_meta_allowed_for_owner(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, owner=True)
    e.run({"cmd": "echo a; echo b"})
    assert e.calls and e.calls[0][0][0] == "echo"


def test_destructive_blocked(env):
    r = env.run({"cmd": "rm -rf x"})
    assert r["code"] == 403 and "destructive" in r["err"]


def test_destructive_allowed_for_owner(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, owner=True)
    e.run({"cmd": "rm -rf x"})
    assert e.calls[0][0] == ["rm", "-rf", "x"]


def test_parse_error(env):
    r = env.run({"cmd": "pytest 'unterminated"})
    assert r["ok"] is False and r["err"].startswith("cmd parse:")
    assert "code" not in r


def test_not_in_allowlist(env):
    r = env.run({"cmd": "curl http://x"})
    assert r["code"] == 403 and "allowlist" in r["err"] and "curl" in r["err"]


def test_allowlist_uses_basename(env):
    env.run({"cmd": "/usr/bin/pytest -q"})
    assert env.calls[0][0] == ["/usr/bin/pytest", "-q"]


def test_allowlist_bypassed_for_owner(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, owner=True)
    e.run({"cmd": "curl x"})
    assert e.calls[0][0] == ["curl", "x"]


@pytest.mark.parametrize("cmd,frag", [
    ("python3 -c print(1)", "-c not allowed"),
    ("python -c x", "-c not allowed"),
    ("bash -c x", "-c is not allowed"),
    ("sh -c x", "-c is not allowed"),
    ("node -e x", "-e is not allowed"),
])
def test_inline_code_flags_blocked(env, cmd, frag):
    r = env.run({"cmd": cmd})
    assert r["code"] == 403 and frag in r["err"]


def test_inline_code_flags_owner_ok(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, owner=True)
    assert e.run({"cmd": "python3 -c x"})["ok"]


def test_whitespace_cmd_is_treated_as_empty_autodetect(env, tmp_path):
    (tmp_path / "tests").mkdir()
    env.run({"cmd": "   "})
    assert env.calls[0][0][-1] == "tests/"


# ---------- cmd execution and results ----------

def test_cmd_success_fields(env):
    r = env.run({"cmd": "pytest -q"})
    assert r["ok"] and r["pycache_purged"] == 3 and r["tests_ran"] is True
    assert env.tests_ran_calls[0] == ("pytest -q", "1 passed\n")


def test_cmd_failure_returned_without_fallback(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, default_result={"ok": False, "rc": 1, "out": "1 failed", "err": "E"})
    r = e.run({"cmd": "pytest"})
    assert r["ok"] is False and r["rc"] == 1 and r["tests_ran"] is False


def test_cmd_timeout_result_passthrough(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, default_result={"ok": False, "err": "timeout", "rc": -9, "out": ""})
    r = e.run({"cmd": "pytest", "timeout": 10})
    assert r["err"] == "timeout" and r["tests_ran"] is False
    assert e.calls[0][2] == 10


def test_tests_ran_exception_gives_false(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, tests_ran_raises=True)
    assert e.run({"cmd": "pytest"})["tests_ran"] is False


def test_none_out_err_handled(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, default_result={"ok": True, "out": None, "err": None})
    r = e.run({"cmd": "pytest"})
    assert e.tests_ran_calls[0][1] == "\nNone" or isinstance(e.tests_ran_calls[0][1], str)
    assert r["tests_ran"] is False


def test_npm_fallback_to_autodetect_without_package_json(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, results={"npm": {"ok": False, "rc": 1, "out": "", "err": "x"}})
    (tmp_path / "tests").mkdir()
    r = e.run({"cmd": "npm test"})
    assert r["ok"] is True
    assert e.calls[0][0] == ["npm", "test"]
    assert e.calls[1][0] == ["PY", "-m", "pytest", "-q", "tests/"]
    assert any("AUTOFALLBACK" in a[0] for a in e.logs)


def test_npm_failure_with_package_json_returned(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, results={"npm": {"ok": False, "rc": 1, "out": "", "err": "x"}})
    (tmp_path / "package.json").write_text("{}")
    r = e.run({"cmd": "npm test"})
    assert r["ok"] is False and len(e.calls) == 1


# ---------- stream ----------

def test_stream_used_for_cmd(env):
    r = env.run({"cmd": "pytest", "stream": True, "persistent": 1})
    assert r["streamed"] is True and r["out"] == "streamed"
    assert env.calls == []
    assert env.stream_calls == [(["pytest"], os.path.realpath(env.tmp), None, True)]


def test_stream_non_persistent_default(env):
    env.run({"cmd": "pytest", "stream": True})
    assert env.stream_calls[0][3] is False


def test_no_stream_uses_real_run(env):
    env.run({"cmd": "pytest"})
    assert env.stream_calls == [] and len(env.calls) == 1
    assert env.calls[0][3:] == (None, False)


# ---------- auto-detect ----------

def test_autodetect_tests_dir(env, tmp_path):
    (tmp_path / "tests").mkdir()
    r = env.run({})
    assert r["tests_ran"] is True
    assert env.tests_ran_calls[0][0] == "pytest tests/"


def test_autodetect_pytest_ini(env, tmp_path):
    (tmp_path / "pytest.ini").write_text("")
    r = env.run({})
    assert env.calls[0][0] == ["PY", "-m", "pytest", "-q"]
    assert r["ok"] and r["pycache_purged"] == 3


def test_autodetect_pytest_no_tests_falls_through_to_bare(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, results={"PY -m pytest": {"ok": False, "rc": 5, "out": "no tests ran", "err": ""}})
    (tmp_path / "pyproject.toml").write_text("")
    (tmp_path / "a.py").write_text("x=1")
    r = e.run({})
    # pytest rc 5 -> no bare test files -> py_compile
    assert e.calls[-1][0][:3] == ["python3", "-m", "py_compile"]
    assert r["tests_ran"] is False


def test_autodetect_pytest_real_failure_returned(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, results={"PY -m pytest": {"ok": False, "rc": 1, "out": "1 failed", "err": ""}})
    (tmp_path / "tox.ini").write_text("")
    r = e.run({})
    assert r["ok"] is False and r["rc"] == 1 and len(e.calls) == 1


def test_autodetect_bare_test_files(env, tmp_path):
    (tmp_path / "test_x.py").write_text("")
    env.run({})
    assert env.calls[0][0] == ["PY", "-m", "pytest", "-q"]


def test_autodetect_bare_suffix_test(env, tmp_path):
    (tmp_path / "x_test.py").write_text("")
    env.run({})
    assert env.calls[0][0][1:3] == ["-m", "pytest"]


def test_autodetect_go(env, tmp_path):
    (tmp_path / "go.mod").write_text("")
    env.run({})
    assert env.calls[0][0] == ["go", "test", "./..."]
    assert env.tests_ran_calls[0][0] == "go test ./..."


def test_autodetect_cargo(env, tmp_path):
    (tmp_path / "Cargo.toml").write_text("")
    env.run({})
    assert env.calls[0][0] == ["cargo", "test", "--quiet", "--offline"]


def test_cargo_offline_fallback_to_check(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, results={
        "cargo test": {"ok": False, "rc": 101, "out": "", "err": "failed to download"},
        "cargo check": {"ok": True, "rc": 0, "out": "ok", "err": ""},
    })
    (tmp_path / "Cargo.toml").write_text("")
    r = e.run({})
    assert r["ok"] is True
    assert e.tests_ran_calls[0][0] == "cargo check --quiet --offline"


def test_cargo_real_failure_stays(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, results={"cargo test": {"ok": False, "rc": 101, "out": "", "err": "assertion"}})
    (tmp_path / "Cargo.toml").write_text("")
    r = e.run({})
    assert r["ok"] is False and len(e.calls) == 1


def test_autodetect_npm(env, tmp_path):
    (tmp_path / "package.json").write_text("{}")
    env.run({})
    assert env.calls[0][0] == ["npm", "test", "--silent"]


def test_npm_no_test_specified_tsc(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, results={"npm": {"ok": False, "rc": 1, "out": "no test specified", "err": ""}})
    (tmp_path / "package.json").write_text("{}")
    (tmp_path / "tsconfig.json").write_text("{}")
    monkeypatch.setattr(shutil, "which", lambda n: "/bin/tsc")
    e.run({})
    assert e.calls[-1][0] == ["tsc", "--noEmit", "-p", "."]


def test_npm_no_test_specified_without_tsc(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, results={"npm": {"ok": False, "rc": 1, "out": "no test specified", "err": ""}})
    (tmp_path / "package.json").write_text("{}")
    r = e.run({})
    assert r["ok"] is False and len(e.calls) == 1


def test_tsconfig_only_with_tsc(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch)
    (tmp_path / "tsconfig.json").write_text("{}")
    monkeypatch.setattr(shutil, "which", lambda n: "/bin/tsc")
    e.run({})
    assert e.calls[0][0][0] == "tsc"


def test_tsconfig_without_tsc_falls_to_nothing(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch)
    (tmp_path / "tsconfig.json").write_text("{}")
    monkeypatch.setattr(shutil, "which", lambda n: None)
    r = e.run({})
    assert r["ok"] is False and "nothing to test" in r["err"]


def test_py_compile_fallback(env, tmp_path):
    (tmp_path / "a.py").write_text("x=1")
    r = env.run({})
    assert env.calls[0][0] == ["python3", "-m", "py_compile", str(tmp_path / "a.py")]
    assert r["tests_ran"] is False


def test_py_compile_skips_ignored_dirs(env, tmp_path):
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "z.py").write_text("")
    r = env.run({})
    assert r["ok"] is False and "nothing to test" in r["err"]


def test_bash_syntax_check(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch)
    (tmp_path / "a.sh").write_text("echo")
    r = e.run({})
    assert r["ok"] is True and r["tests_ran"] is False
    assert r["cmd"].startswith("bash -n (1")
    assert e.calls[0][0] == ["bash", "-n", str(tmp_path / "a.sh")]


def test_bash_syntax_failure(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch, results={"bash": {"ok": False, "rc": 2, "out": "", "err": "syntax"}})
    (tmp_path / "a.sh").write_text("if")
    r = e.run({})
    assert r["ok"] is False and r["rc"] == 2 and "syntax" in r["out"]


def test_nothing_to_test(env, tmp_path):
    r = env.run({})
    assert r["ok"] is False and "nothing to test" in r["err"] and str(env.tmp) in r["err"]


# ---------- relevance (last write) ----------

def test_relevance_runs_matching_tests(tmp_path, monkeypatch):
    mod = tmp_path / "foo.py"
    mod.write_text("x=1")
    t1 = tmp_path / "test_foo.py"
    t1.write_text("")
    t2 = tmp_path / "test_other.py"
    t2.write_text("import foo")
    t3 = tmp_path / "test_nomatch.py"
    t3.write_text("nothing")
    e = Env(tmp_path, monkeypatch, last_write={"s1": str(mod)}, tfiles=[str(t1), str(t2), str(t3)])
    r = e.run({})
    assert e.calls[0][0] == ["PY", "-m", "pytest", "-q", str(t1), str(t2)]
    assert r["pycache_purged"] == 3 and r["tests_ran"] is True
    assert e.tests_ran_calls[0][0] == "pytest (2 fajla za foo)"


def test_relevance_caps_at_four(tmp_path, monkeypatch):
    mod = tmp_path / "foo.py"
    mod.write_text("")
    ts = []
    for i in range(6):
        p = tmp_path / ("test_foo%d.py" % i)
        p.write_text("")
        ts.append(str(p))
    e = Env(tmp_path, monkeypatch, last_write={"s1": str(mod)}, tfiles=ts)
    e.run({})
    assert e.calls[0][0][4:] == ts[:4]


def test_relevance_no_hit_py_compile(tmp_path, monkeypatch):
    mod = tmp_path / "foo.py"
    mod.write_text("")
    t = tmp_path / "test_bar.py"
    t.write_text("zzz")
    e = Env(tmp_path, monkeypatch, last_write={"s1": str(mod)}, tfiles=[str(t)])
    r = e.run({})
    assert e.calls[0][0] == ["PY", "-m", "py_compile", str(mod)]
    assert r["pycache_purged"] == 3


def test_relevance_skipped_for_init(tmp_path, monkeypatch):
    mod = tmp_path / "__init__.py"
    mod.write_text("")
    e = Env(tmp_path, monkeypatch, last_write={"s1": str(mod)}, tfiles=[str(tmp_path / "t.py")])
    e.run({})
    # no tfiles considered -> falls to py_compile autodetect of dir
    assert e.calls[0][0][:3] == ["python3", "-m", "py_compile"]


def test_relevance_ignored_for_other_session_or_non_py(tmp_path, monkeypatch):
    mod = tmp_path / "foo.txt"
    mod.write_text("")
    e = Env(tmp_path, monkeypatch, last_write={"s1": str(mod)}, tfiles=[str(tmp_path / "test_foo.py")])
    r = e.run({})
    assert "nothing to test" in r["err"]


def test_relevance_not_used_when_cmd_given(tmp_path, monkeypatch):
    mod = tmp_path / "foo.py"
    mod.write_text("")
    t = tmp_path / "test_foo.py"
    t.write_text("")
    e = Env(tmp_path, monkeypatch, last_write={"s1": str(mod)}, tfiles=[str(t)])
    e.run({"cmd": "pytest -q"})
    assert e.calls[0][0] == ["pytest", "-q"] and len(e.calls) == 1


# ---------- wrapper ----------

def test_wrapper_delegates_with_harness_module(monkeypatch):
    seen = []

    def fake(h, args):
        seen.append((h, args))
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "_nt_test_run_core", fake)
    a = {"cmd": "pytest"}
    assert g._nt_test_run(a) == {"ok": True, "sentinel": 1}
    assert seen[0][0] is g and seen[0][1] is a


def test_wrapper_imports_core():
    assert g._nt_test_run_core is m.nt_test_run


def test_wrapper_live_denied_cwd(tmp_path):
    r = g._nt_test_run({"cwd": str(tmp_path / "definitely_missing_dir")})
    assert r["ok"] is False and "cwd" in r["err"]


def test_harness_exposes_names_used_by_module():
    for n in ("_CUR_SID_V", "_LAST_WRITE", "_NT_CMD_ALLOW", "_NT_DESTR", "_NT_SHELL_META", "_WT_TLS",
              "_default_tool_cwd", "_external_profile", "_fs_ok", "_ftv_test_files", "_nt_in_roots",
              "_nt_purge_pycache", "_nt_stream", "_nt_tests_ran", "_owner_active", "_repo_py", "log",
              "os", "shutil", "time", "_nt_run"):
        assert hasattr(g, n), n
