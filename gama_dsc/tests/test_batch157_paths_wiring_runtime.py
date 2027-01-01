"""Batch 157 contracts: gama_core.runtime.harness_paths + startup_wiring (fake-harness, offline)."""

import json
import os
import subprocess
import sys
import textwrap
import threading
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SW = "gama_core.runtime.startup_wiring"
HP = "gama_core.runtime.harness_paths"


def _fn(module, name):
    try:
        mod = import_module(module)
    except ModuleNotFoundError as exc:
        if exc.name in (module, "gama_core.runtime"):
            pytest.skip(f"extracted Batch 157 module is not present: {module}")
        raise
    fn = getattr(mod, name, None)
    if fn is None:
        pytest.skip(f"{module}.{name} not present")
    return fn


def _h(**kw):
    return types.SimpleNamespace(**kw)


def _block(monkeypatch, *names):
    """Make `import <name>` raise ImportError."""
    for n in names:
        monkeypatch.setitem(sys.modules, n, None)


def _fake(monkeypatch, name, **attrs):
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    monkeypatch.setitem(sys.modules, name, m)
    return m


# ------------------------------------------------ optional module loaders
_LOADERS = [
    ("load_pubmem", "gama_pubmem", "_PUBMEM"),
    ("load_skillmem", "gama_skillmem", "SM"),
    ("load_resources", "gama_resources", "RES"),
    ("load_hands", "gama_hands", "HANDS"),
    ("load_costguard", "gama_costguard", "_COSTG"),
    ("load_telemetry", "gama_telemetry", "_TELE"),
]


@pytest.mark.parametrize("fname,modname,attr", _LOADERS)
def test_optional_loader_failure_sets_none(monkeypatch, fname, modname, attr):
    fn = _fn(SW, fname)
    _block(monkeypatch, modname)
    h = _h()
    fn(h)  # must not raise
    assert getattr(h, attr) is None


@pytest.mark.parametrize("fname,modname,attr", _LOADERS)
def test_optional_loader_success_sets_module(monkeypatch, fname, modname, attr):
    fn = _fn(SW, fname)
    m = _fake(monkeypatch, modname)
    h = _h()
    fn(h)
    assert getattr(h, attr) is m


def test_load_hooks_success(monkeypatch):
    fn = _fn(SW, "load_hooks")
    m = _fake(monkeypatch, "gama_hooks", load_hooks=lambda: {"pre": [1], "post": []})
    h = _h()
    fn(h)
    assert h._HK is m
    assert h._HK_HOOKS == {"pre": [1], "post": []}


def test_load_hooks_failure_on_import(monkeypatch):
    fn = _fn(SW, "load_hooks")
    _block(monkeypatch, "gama_hooks")
    h = _h()
    fn(h)
    assert h._HK is None
    assert h._HK_HOOKS == {}


def test_load_hooks_failure_in_loader(monkeypatch):
    fn = _fn(SW, "load_hooks")

    def boom():
        raise RuntimeError("x")

    _fake(monkeypatch, "gama_hooks", load_hooks=boom)
    h = _h()
    fn(h)
    assert h._HK is None
    assert h._HK_HOOKS == {}


def test_load_ssh_success(monkeypatch):
    fn = _fn(SW, "load_ssh")

    class Pool:
        pass

    _fake(monkeypatch, "gama_ssh", SSHPool=Pool)
    h = _h()
    fn(h)
    assert isinstance(h.SSH, Pool)


def test_load_ssh_failure(monkeypatch):
    fn = _fn(SW, "load_ssh")
    _block(monkeypatch, "gama_ssh")
    h = _h()
    fn(h)
    assert h.SSH is None
    assert h.gama_ssh is None


# ------------------------------------------------ data dir / agents dir
def test_init_data_dir_env(monkeypatch, tmp_path):
    fn = _fn(SW, "init_data_dir")
    target = tmp_path / "data" / "sub"
    monkeypatch.setenv("GAMA_DATA_DIR", str(target))
    h = _h(WORKDIR=str(tmp_path / "work"))
    fn(h)
    assert h.DATA_DIR == os.path.abspath(str(target))
    assert target.is_dir()


def test_init_data_dir_default_workdir(monkeypatch, tmp_path):
    fn = _fn(SW, "init_data_dir")
    monkeypatch.delenv("GAMA_DATA_DIR", raising=False)
    h = _h(WORKDIR=str(tmp_path))
    fn(h)
    assert h.DATA_DIR == str(tmp_path)


def test_init_data_dir_blank_env_uses_workdir(monkeypatch, tmp_path):
    fn = _fn(SW, "init_data_dir")
    monkeypatch.setenv("GAMA_DATA_DIR", "   ")
    h = _h(WORKDIR=str(tmp_path))
    fn(h)
    assert h.DATA_DIR == str(tmp_path)


def test_ensure_agents_dir_prefers_home_when_memory_exists(monkeypatch, tmp_path):
    fn = _fn(SW, "ensure_agents_dir")
    home = tmp_path / "home"
    (home / ".agents" / "memory").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    orig = tmp_path / "shared_agents"
    orig.mkdir()
    h = _h(_GAMA_AGENTS_DIR=str(orig))
    fn(h)
    assert h._GAMA_AGENTS_DIR == os.path.expanduser("~/.agents")


def test_ensure_agents_dir_keeps_when_no_home_memory(monkeypatch, tmp_path):
    fn = _fn(SW, "ensure_agents_dir")
    home = tmp_path / "home"
    (home / ".agents").mkdir(parents=True)  # no memory/ inside
    monkeypatch.setenv("HOME", str(home))
    h = _h(_GAMA_AGENTS_DIR=str(tmp_path / "orig"))
    fn(h)
    assert h._GAMA_AGENTS_DIR == str(tmp_path / "orig")


def test_ensure_agents_dir_keeps_when_own_memory_exists(monkeypatch, tmp_path):
    fn = _fn(SW, "ensure_agents_dir")
    home = tmp_path / "home"
    (home / ".agents" / "memory").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    orig = tmp_path / "orig"
    (orig / "memory").mkdir(parents=True)
    h = _h(_GAMA_AGENTS_DIR=str(orig))
    fn(h)
    assert h._GAMA_AGENTS_DIR == str(orig)


# ------------------------------------------------ atexit / plugins / lsp / calc
def test_register_atexit_registers_flush(monkeypatch):
    fn = _fn(SW, "register_atexit")
    import atexit

    got = []
    monkeypatch.setattr(atexit, "register", lambda f, *a, **k: got.append(f))
    calls = []
    h = _h(_ct_index_flush=lambda: calls.append(1))
    fn(h)
    assert len(got) == 1
    got[0]()
    assert calls == [1]


def test_register_atexit_swallows_errors(monkeypatch):
    fn = _fn(SW, "register_atexit")
    import atexit

    def boom(*a, **k):
        raise RuntimeError("no")

    monkeypatch.setattr(atexit, "register", boom)
    fn(_h(_ct_index_flush=lambda: None))


def test_init_plugin_paths_default(monkeypatch, tmp_path):
    fn = _fn(SW, "init_plugin_paths")
    monkeypatch.delenv("GAMA_PLUGIN_DIR", raising=False)
    monkeypatch.delenv("GAMA_PLUGINS_DISABLED", raising=False)
    h = _h(_HERE_DIR=str(tmp_path))
    fn(h)
    assert h.PLUGIN_DIR == os.path.join(str(tmp_path), "plugins")
    assert h._PLUGINS_DISABLED_PATH == os.path.join(str(tmp_path), "_plugins_disabled.json")


def test_init_plugin_paths_env_dir(monkeypatch, tmp_path):
    fn = _fn(SW, "init_plugin_paths")
    pd = tmp_path / "pl" / "plugins"
    monkeypatch.setenv("GAMA_PLUGIN_DIR", str(pd) + "/")
    monkeypatch.delenv("GAMA_PLUGINS_DISABLED", raising=False)
    h = _h(_HERE_DIR="/nonexistent")
    fn(h)
    assert h.PLUGIN_DIR == str(pd) + "/"
    assert h._PLUGINS_DISABLED_PATH == os.path.join(str(tmp_path / "pl"), "_plugins_disabled.json")


def test_init_plugin_paths_disabled_env(monkeypatch, tmp_path):
    fn = _fn(SW, "init_plugin_paths")
    monkeypatch.setenv("GAMA_PLUGINS_DISABLED", "/x/dis.json")
    monkeypatch.delenv("GAMA_PLUGIN_DIR", raising=False)
    h = _h(_HERE_DIR=str(tmp_path))
    fn(h)
    assert h._PLUGINS_DISABLED_PATH == "/x/dis.json"
    monkeypatch.setenv("GAMA_PLUGIN_DIR", str(tmp_path / "p"))
    h2 = _h(_HERE_DIR=str(tmp_path))
    fn(h2)
    assert h2._PLUGINS_DISABLED_PATH == "/x/dis.json"


class _FakeThread:
    instances = []

    def __init__(self, *a, **k):
        self.kw = k
        self.started = False
        _FakeThread.instances.append(self)

    def start(self):
        self.started = True


def test_start_lsp_warmup_disabled(monkeypatch):
    fn = _fn(SW, "start_lsp_warmup")
    _FakeThread.instances = []
    monkeypatch.setattr(threading, "Thread", _FakeThread)
    for v in ("0", "false", "off", "no"):
        monkeypatch.setenv("GAMA_LSP_WARMUP", v)
        fn(_h(_lsp_warmup=lambda: None))
    assert _FakeThread.instances == []


def test_start_lsp_warmup_default_starts_thread(monkeypatch):
    fn = _fn(SW, "start_lsp_warmup")
    _FakeThread.instances = []
    monkeypatch.setattr(threading, "Thread", _FakeThread)
    monkeypatch.delenv("GAMA_LSP_WARMUP", raising=False)
    target = lambda: None  # noqa: E731
    fn(_h(_lsp_warmup=target))
    assert len(_FakeThread.instances) == 1
    t = _FakeThread.instances[0]
    assert t.started
    assert t.kw.get("target") is target
    assert t.kw.get("daemon") is True


def test_start_lsp_warmup_swallows_thread_errors(monkeypatch):
    fn = _fn(SW, "start_lsp_warmup")

    class Bad:
        def __init__(self, *a, **k):
            raise RuntimeError("no threads")

    monkeypatch.setattr(threading, "Thread", Bad)
    monkeypatch.delenv("GAMA_LSP_WARMUP", raising=False)
    fn(_h(_lsp_warmup=lambda: None))


def test_register_calc_tool_calls_register(monkeypatch):
    fn = _fn(SW, "register_calc_tool")
    got = []
    _fake(monkeypatch, "gama_tools.registry", register=lambda n, f: got.append((n, f)))
    calc = lambda a: a  # noqa: E731
    fn(_h(_calc_tool=calc))
    assert got and got[0][0] == "calc"


def test_register_calc_tool_swallows_errors(monkeypatch):
    fn = _fn(SW, "register_calc_tool")

    def boom(n, f):
        raise RuntimeError("x")

    _fake(monkeypatch, "gama_tools.registry", register=boom)
    fn(_h(_calc_tool=lambda a: a))
    _block(monkeypatch, "gama_tools.registry")
    fn(_h(_calc_tool=lambda a: a))


# ------------------------------------------------ init_paths
def _paths_h(tmp_path):
    work = str(tmp_path / "work")
    data = str(tmp_path / "data")
    return _h(os=os, sys=sys, WORKDIR=work, DATA_DIR=data, _HERE_DIR=work)


def test_init_paths_defaults(monkeypatch, tmp_path):
    fn = _fn(HP, "init_paths")
    monkeypatch.delenv("GAMA_HOOKS_FILE", raising=False)
    monkeypatch.delenv("GAMA_APPROVALS_FILE", raising=False)
    h = _paths_h(tmp_path)
    fn(h)
    assert h.LOG_PATH == os.path.join(h.WORKDIR, "harness.log")
    assert h.SESSION_FILE == os.path.join(h.DATA_DIR, "_sessions.json")
    assert h.CHANGES_DIR == os.path.join(h.DATA_DIR, "_changes")
    assert h.CHANGES_INDEX == os.path.join(h.CHANGES_DIR, "index.json")
    assert h.CHECK_DIR == os.path.join(h.DATA_DIR, "checkpoints")
    assert h.HOOKS_FILE == os.path.join(h.DATA_DIR, "hooks.json")
    assert h.APPROVALS_FILE == os.path.join(h.DATA_DIR, "_approvals.json")


def test_init_paths_env_overrides(monkeypatch, tmp_path):
    fn = _fn(HP, "init_paths")
    monkeypatch.setenv("GAMA_HOOKS_FILE", str(tmp_path / "my_hooks.json"))
    monkeypatch.setenv("GAMA_APPROVALS_FILE", str(tmp_path / "my_appr.json"))
    h = _paths_h(tmp_path)
    fn(h)
    assert h.HOOKS_FILE == str(tmp_path / "my_hooks.json")
    assert h.APPROVALS_FILE == str(tmp_path / "my_appr.json")
    assert h.SESSION_FILE == os.path.join(h.DATA_DIR, "_sessions.json")


# ------------------------------------------------ real harness subprocess
_SCRIPT = textwrap.dedent(
    """
    import json, os, sys
    sys.path.insert(0, %(root)r)
    import gama_harness as h
    R = {}
    for n in ("LOG_PATH", "CHECK_DIR", "SESSION_FILE", "HOOKS_FILE", "_SLASH_DIR",
              "PLUGIN_DIR", "CHANGES_INDEX", "APPROVALS_FILE", "DATA_DIR", "WORKDIR",
              "_HK", "_HK_HOOKS", "SM", "SSH", "_PUBMEM", "RES", "HANDS", "_COSTG", "_TELE"):
        R[n] = hasattr(h, n)
    R["ctx"] = any(k.endswith("_CTX") for k in dir(h))
    R["data_dir"] = h.DATA_DIR
    R["session"] = h.SESSION_FILE
    R["check"] = h.CHECK_DIR
    R["hooks"] = h.HOOKS_FILE
    R["log"] = h.LOG_PATH
    R["slash"] = h._SLASH_DIR
    print("RESULT_JSON=" + json.dumps(R))
    """
)


def test_real_harness_import_subprocess(tmp_path):
    data = tmp_path / "gdata"
    env = dict(os.environ)
    env["GAMA_DATA_DIR"] = str(data)
    env["GAMA_LSP_WARMUP"] = "0"
    for k in ("GAMA_HOOKS_FILE", "GAMA_APPROVALS_FILE", "GAMA_PLUGIN_DIR"):
        env.pop(k, None)
    p = subprocess.run(
        [sys.executable, "-c", _SCRIPT % {"root": str(ROOT)}],
        capture_output=True, text=True, timeout=180, env=env, cwd=str(tmp_path),
    )
    assert p.returncode == 0, p.stderr[-2000:]
    line = [ln for ln in p.stdout.splitlines() if ln.startswith("RESULT_JSON=")][-1]
    R = json.loads(line[len("RESULT_JSON="):])
    for n in ("LOG_PATH", "CHECK_DIR", "SESSION_FILE", "HOOKS_FILE", "_SLASH_DIR", "PLUGIN_DIR",
              "CHANGES_INDEX", "APPROVALS_FILE", "_HK", "_HK_HOOKS", "SM", "SSH", "_PUBMEM",
              "RES", "HANDS", "_COSTG", "_TELE"):
        assert R[n], n
    assert R["ctx"]
    assert R["data_dir"] == os.path.abspath(str(data))
    assert data.is_dir()
    assert R["session"] == os.path.join(R["data_dir"], "_sessions.json")
    assert R["check"] == os.path.join(R["data_dir"], "checkpoints")
    assert R["hooks"] == os.path.join(R["data_dir"], "hooks.json")
    assert R["log"].endswith("harness.log")
    assert os.path.basename(R["slash"]) == "commands"


def test_monolith_anchors_intact():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    for anchor in ("PLUGIN_LOADER_V1", "CHECKPOINT_V1", "CHANGES_V1", "CUA_HOOK_V1"):
        assert anchor in src, anchor
