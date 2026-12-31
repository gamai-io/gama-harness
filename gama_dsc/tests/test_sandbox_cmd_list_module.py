"""Offline characterization tests for gama_sandbox_cmd_list and its harness wrapper."""
import contextvars
import os
import shutil
import types

import pytest

import gama_sandbox_cmd_list as mod


def _ns(tmp_path, *, sid="", out=None, repos=None, no_limit=False,
        superadmin=False, owner=False, masks=None):
    """The seven attributes read by sandbox_cmd_list, with observable stubs."""
    calls = {"mem": 0, "limit": 0, "superadmin": [], "masks": 0}
    sid_var = contextvars.ContextVar("sandbox_sid", default=sid)
    sid_var.set(sid)
    out = str(out or (tmp_path / "out"))
    repos = str(repos or (tmp_path / "repos"))

    def mem_scope():
        calls["mem"] += 1
        return (owner, "", "owner" if owner else "user")

    def limit():
        calls["limit"] += 1
        return no_limit

    def is_superadmin(value):
        calls["superadmin"].append(value)
        return superadmin

    def wrap_masks():
        calls["masks"] += 1
        if isinstance(masks, BaseException):
            raise masks
        return ["--tmpfs", "/secret"] if masks is None else masks

    return types.SimpleNamespace(
        _CUR_SID_V=sid_var,
        _GAMA_OUT_DIR=out,
        _GAMA_REPOS_DIR=repos,
        _mem_scope=mem_scope,
        _no_limit=limit,
        _sandbox_wrap_mask_args=wrap_masks,
        _superadmin=is_superadmin,
        calls=calls,
    )


@pytest.fixture
def fake_bwrap(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: "/fake/bwrap" if name == "bwrap" else None)


def _argv(h, tmp_path, cmd="echo hi", cwd=None, **kw):
    return mod.sandbox_cmd_list(h, cmd, str(cwd or tmp_path), **kw)


def test_basic_argv_exact_shape_and_mask_call(tmp_path, fake_bwrap):
    out = tmp_path / "out"
    out.mkdir()
    h = _ns(tmp_path, out=out)

    got = _argv(h, tmp_path, "echo 'hi there'")

    assert got[:8] == ["/fake/bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
    assert got[8:10] == ["--die-with-parent", "--tmpfs"]
    assert got[10:12] == ["/secret", "--bind"]
    assert got[-3:] == ["/bin/bash", "-lc", "echo 'hi there'"]
    bind_pairs = [got[i + 1:i + 3] for i, value in enumerate(got) if value == "--bind"]
    assert [str(out), str(out)] in bind_pairs
    assert got[-6:] == ["--unshare-net", "--chdir", str(tmp_path), "/bin/bash", "-lc", "echo 'hi there'"]
    assert h.calls["masks"] == 1


@pytest.mark.parametrize("cmd", [None, "", ["echo", "hi"], "žć雪"])
@pytest.mark.parametrize("cwd", [None, "", ["not", "a", "path"], "žć雪"])
def test_cmd_and_cwd_variants_fail_closed_without_real_directory(tmp_path, fake_bwrap, cmd, cwd):
    h = _ns(tmp_path)
    result = mod.sandbox_cmd_list(h, cmd, cwd)
    assert result is None
    assert h.calls["masks"] == 0


def test_cmd_variants_are_stringified_when_cwd_is_valid(tmp_path, fake_bwrap):
    for cmd in (None, "", ["echo", "hi"], "žć雪"):
        got = _argv(_ns(tmp_path), tmp_path, cmd)
        assert got[-1] == str(cmd)


@pytest.mark.parametrize("gate", ["no_limit", "superadmin"])
def test_permission_gates_return_none_before_imports_or_masks(tmp_path, fake_bwrap, gate):
    h = _ns(tmp_path, no_limit=gate == "no_limit", superadmin=gate == "superadmin", sid="SID-ž")
    assert _argv(h, tmp_path) is None
    assert h.calls["masks"] == 0
    if gate == "superadmin":
        assert h.calls["superadmin"] == ["SID-ž"]


def test_auto_owner_and_mem_scope_exception_are_unsandboxed(tmp_path, fake_bwrap):
    owner = _ns(tmp_path, owner=True)
    assert _argv(owner, tmp_path) is None
    assert owner.calls["mem"] == 1

    h = _ns(tmp_path)
    h._mem_scope = lambda: (_ for _ in ()).throw(RuntimeError("context unavailable"))
    assert _argv(h, tmp_path) is None


@pytest.mark.parametrize("value", ["0", "false", "off", "no", "never"])
def test_exec_disabled_modes_return_none(tmp_path, fake_bwrap, monkeypatch, value):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", value)
    assert _argv(_ns(tmp_path), tmp_path) is None


@pytest.mark.parametrize("value", ["1", "true", "on", "yes"])
def test_bypass_modes_return_none(tmp_path, fake_bwrap, monkeypatch, value):
    monkeypatch.setenv("GAMA_SANDBOX_BYPASS", value)
    assert _argv(_ns(tmp_path), tmp_path) is None


def test_network_isolation_variants(tmp_path, fake_bwrap, monkeypatch):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", "workspace")
    monkeypatch.setenv("GAMA_SANDBOX_NET", "yes")
    assert "--unshare-net" not in _argv(_ns(tmp_path), tmp_path)
    for value in ("", "0", "false", "off", "no"):
        monkeypatch.setenv("GAMA_SANDBOX_NET", value)
        assert "--unshare-net" in _argv(_ns(tmp_path), tmp_path)


def test_out_and_repos_paths_are_writable_but_unrelated_cwd_is_not(tmp_path, fake_bwrap):
    out = tmp_path / "out"
    repos = tmp_path / "repos"
    outside = "/"
    for path in (out, repos):
        path.mkdir()
    h = _ns(tmp_path, out=out, repos=repos)

    outside_argv = _argv(h, tmp_path, cwd=outside)
    bind_pairs = [outside_argv[i + 1:i + 3] for i, value in enumerate(outside_argv) if value == "--bind"]
    assert [str(out), str(out)] in bind_pairs
    assert [outside, outside] not in bind_pairs

    for cwd in (out, out / "nested", repos, repos / "nested"):
        cwd.mkdir(exist_ok=True)
        got = _argv(h, tmp_path, cwd=cwd)
        assert [str(cwd), str(cwd)] in [got[i:i + 2] for i in range(len(got) - 1)]


@pytest.mark.parametrize("masks", [["--ro-bind", "/x", "/y"], ("--tmpfs", "/x"), []])
def test_mask_results_are_inserted_verbatim(tmp_path, fake_bwrap, masks):
    got = _argv(_ns(tmp_path, masks=masks), tmp_path)
    assert got[9:9 + len(masks)] == list(masks)


def test_mask_error_and_unexpected_internal_errors_return_none(tmp_path, fake_bwrap):
    assert _argv(_ns(tmp_path, masks=ValueError("mask failed")), tmp_path) is None
    h = _ns(tmp_path)
    h._GAMA_OUT_DIR = object()
    assert mod.sandbox_cmd_list(h, "echo hi", "/") is None


def test_missing_bwrap_returns_none(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert _argv(_ns(tmp_path), tmp_path) is None


def test_wrapper_forwards_live_harness_module_and_preserves_shapes(monkeypatch):
    import gama_harness as g

    seen = []

    def fake(harness, cmd, cwd):
        seen.append((harness, cmd, cwd))
        return {"shape": "dict"} if cmd == "dict" else ["shape", cmd, cwd] if cmd == "list" else None

    monkeypatch.setattr(g, "_sandbox_cmd_list_core", fake)
    assert g._sandbox_cmd_list("dict", "cwd-1") == {"shape": "dict"}
    assert g._sandbox_cmd_list("list", "cwd-2") == ["shape", "list", "cwd-2"]
    assert g._sandbox_cmd_list("none", None) is None
    assert seen == [(g, "dict", "cwd-1"), (g, "list", "cwd-2"), (g, "none", None)]
