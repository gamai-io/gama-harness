"""Batch 171 (A): offline tests for lazy startup (LazyModule, lazy paramiko/requests/psutil)."""
import importlib
import os
import subprocess
import sys
import threading
import time
import types

import pytest

from gama_core.boot.lazy import LazyModule, lazy_callable, lazy_module, is_lazy_module

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _fake_mod(name="fakemod_b171", **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    return m


# ------------------------------------------------------------------ LazyModule
def test_constructor_does_not_load():
    calls = []
    lm = LazyModule("x_b171", loader=lambda: calls.append(1) or _fake_mod(a=1))
    assert calls == []
    assert is_lazy_module(lm)
    assert "not loaded" in repr(lm)
    assert not is_lazy_module(_fake_mod())


def test_loads_once_and_caches():
    calls = []

    def loader():
        calls.append(1)
        return _fake_mod(a=1, b=2)

    lm = lazy_module("x_b171", loader)
    assert lm.a == 1 and lm.b == 2 and lm.a == 1
    assert calls == [1]
    assert "not loaded" not in repr(lm)


def test_string_loader_and_default_loader():
    lm = LazyModule("json")
    assert lm.dumps({"a": 1}) == '{"a": 1}'
    lm2 = LazyModule("alias_b171", "json")
    assert lm2.loads("[1]") == [1]


def test_bad_loader_type():
    with pytest.raises(TypeError):
        LazyModule("x", loader=123)


def test_missing_attr_raises_attribute_error():
    lm = LazyModule("x_b171", lambda: _fake_mod(a=1))
    with pytest.raises(AttributeError):
        lm.nope
    assert getattr(lm, "nope", "d") == "d"
    with pytest.raises(AttributeError):
        lm._lazy_nothing


def test_import_failure_propagates_and_is_retried():
    state = {"n": 0}

    def loader():
        state["n"] += 1
        if state["n"] == 1:
            raise ImportError("boom")
        return _fake_mod(ok=True)

    lm = LazyModule("x_b171", loader)
    with pytest.raises(ImportError):
        lm.ok
    assert lm.ok is True
    assert state["n"] == 2


def test_nonexistent_module_raises_import_error():
    lm = LazyModule("definitely_not_a_module_b171")
    with pytest.raises(ImportError):
        lm.anything


def test_thread_safe_single_load():
    calls = []
    gate = threading.Event()

    def loader():
        calls.append(1)
        time.sleep(0.05)
        return _fake_mod(v=7)

    lm = LazyModule("x_b171", loader)
    out = []

    def work():
        gate.wait()
        out.append(lm.v)

    ts = [threading.Thread(target=work) for _ in range(8)]
    for t in ts:
        t.start()
    gate.set()
    for t in ts:
        t.join(5)
    assert out == [7] * 8
    assert len(calls) == 1


def test_wraps_module_metadata():
    import json
    lm = LazyModule("json")
    assert lm.__file__ == json.__file__
    assert lm.__spec__ is json.__spec__
    assert "dumps" in dir(lm)


def test_metadata_missing_on_target():
    lm = LazyModule("x_b171", lambda: _fake_mod())
    with pytest.raises(AttributeError):
        lm.__path__


def test_trace_env_writes_stderr(monkeypatch, capsys):
    monkeypatch.setenv("GAMA_IMPORT_TRACE", "1")
    LazyModule("x_b171", lambda: _fake_mod(a=1)).a
    assert "[lazy] x_b171 load ok" in capsys.readouterr().err
    monkeypatch.setenv("GAMA_IMPORT_TRACE", "0")
    LazyModule("y_b171", lambda: _fake_mod(a=1)).a
    assert capsys.readouterr().err == ""


def test_lazy_callable():
    calls = []

    def ml():
        calls.append(1)
        return _fake_mod(fn=lambda x: x + 1)

    f = lazy_callable(ml, "fn")
    assert calls == []
    assert f(1) == 2 and f(5) == 6
    assert calls == [1]
    assert f.__name__ == "fn"
    assert lazy_callable("json", "dumps")([1]) == "[1]"
    with pytest.raises(TypeError):
        lazy_callable(5, "x")
    with pytest.raises(ValueError):
        lazy_callable("json", "")


# ------------------------------------------------------------------ helpers for blocked imports
class _Blocker:
    def __init__(self, *names):
        self.names = set(names)

    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in self.names:
            raise ImportError("blocked: " + name)
        return None


@pytest.fixture
def block(monkeypatch):
    def _do(*names):
        for n in names:
            monkeypatch.delitem(sys.modules, n, raising=False)
        monkeypatch.setattr(sys, "meta_path", [_Blocker(*names)] + list(sys.meta_path))
    return _do


def _fresh(name, monkeypatch):
    monkeypatch.delitem(sys.modules, name, raising=False)
    return importlib.import_module(name)


# ------------------------------------------------------------------ gama_ssh
def test_ssh_importable_with_paramiko_blocked(block, monkeypatch):
    block("paramiko")
    ssh = _fresh("gama_ssh", monkeypatch)
    try:
        assert "paramiko" not in sys.modules
        pool = ssh.SSHPool()
        assert pool is not None
        assert ssh.paramiko is None
        assert ssh.HAVE_PARAMIKO is False
        r = pool.exec("nohost", "true")
        assert r["ok"] is False and "paramiko" in r["err"]
        with pytest.raises(ssh.SSHError):
            pool.connect("nohost")
        with pytest.raises(AttributeError):
            ssh.no_such_attr_b171
    finally:
        sys.modules.pop("gama_ssh", None)


def test_ssh_import_does_not_import_paramiko(monkeypatch):
    monkeypatch.delitem(sys.modules, "paramiko", raising=False)
    ssh = _fresh("gama_ssh", monkeypatch)
    try:
        assert "paramiko" not in sys.modules
        assert callable(ssh.SSHPool) and callable(ssh.load_hosts)
    finally:
        sys.modules.pop("gama_ssh", None)


def test_ssh_attr_access_uses_injected_fake(monkeypatch):
    fake = types.ModuleType("paramiko")
    monkeypatch.setitem(sys.modules, "paramiko", fake)
    ssh = _fresh("gama_ssh", monkeypatch)
    try:
        assert ssh.paramiko is fake
        assert ssh.HAVE_PARAMIKO is True
    finally:
        sys.modules.pop("gama_ssh", None)


def test_ssh_explicit_override_wins(monkeypatch):
    ssh = _fresh("gama_ssh", monkeypatch)
    try:
        monkeypatch.setattr(ssh, "HAVE_PARAMIKO", False, raising=False)
        monkeypatch.setattr(ssh, "paramiko", None, raising=False)
        assert ssh.SSHPool().exec("a", "b")["ok"] is False
    finally:
        sys.modules.pop("gama_ssh", None)


# ------------------------------------------------------------------ gama_resources
def test_resources_importable_with_requests_psutil_blocked(block, monkeypatch):
    block("requests", "psutil")
    res = _fresh("gama_resources", monkeypatch)
    try:
        assert "requests" not in sys.modules and "psutil" not in sys.modules
        assert res.requests is None
        assert res.psutil is None
        assert res._requests_mod() is None and res._psutil_mod() is None
        with pytest.raises(AttributeError):
            res.no_such_attr_b171
        assert isinstance(res._metrics(), dict)
    finally:
        sys.modules.pop("gama_resources", None)


def test_resources_probe_uses_overridden_requests(monkeypatch):
    res = _fresh("gama_resources", monkeypatch)
    try:
        seen = []
        fake = types.SimpleNamespace(
            get=lambda url, timeout=None: seen.append(url) or types.SimpleNamespace(status_code=200))
        monkeypatch.setattr(res, "requests", fake, raising=False)
        out = res._probe("http://x.invalid/")
        assert out[0] is True and seen == ["http://x.invalid/"]
    finally:
        sys.modules.pop("gama_resources", None)


def test_resources_import_no_eager_deps():
    code = ("import sys, gama_resources; "
            "assert 'requests' not in sys.modules, 'requests'; "
            "assert 'psutil' not in sys.modules, 'psutil'; print('ok')")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "ok" in r.stdout


# ------------------------------------------------------------------ subprocess: harness
def test_harness_import_no_paramiko_and_core_attrs():
    code = ("import sys, gama_harness as h\n"
            "assert 'paramiko' not in sys.modules, 'paramiko loaded'\n"
            "assert hasattr(h, 'json') and hasattr(h, 'os')\n"
            "print('ok')\n")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "ok" in r.stdout


def test_existing_wrappers_remain():
    import gama_usage_add
    import gama_prompt_cache_apply
    import gama_usage_file_agg
    import gama_token_ledger
    assert callable(gama_usage_add.usage_add)
    assert callable(gama_prompt_cache_apply.prompt_cache_apply)
    assert callable(gama_usage_file_agg.usage_file_agg)
    assert callable(gama_token_ledger.token_ledger_record)
