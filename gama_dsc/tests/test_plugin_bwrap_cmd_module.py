"""Offline characterization tests for gama_plugin_bwrap_cmd.plugin_bwrap_cmd and harness wrapper g._plugin_bwrap_cmd."""
import glob
import os
import types

import pytest

import gama_harness as g
import gama_plugin_bwrap_cmd as m


def _harness(which="/usr/bin/bwrap", exists=None, isdir=None, environ=None):
    """Fake harness namespace with only os and shutil (module preamble deps)."""
    exists_set = set(exists or [])
    isdir_set = set(isdir or [])
    fake_os = types.SimpleNamespace(
        path=types.SimpleNamespace(
            exists=lambda p: p in exists_set,
            isdir=lambda p: p in isdir_set,
            abspath=os.path.abspath,
        ),
        environ=dict(environ or {}),
    )
    fake_shutil = types.SimpleNamespace(which=lambda n: which if n == "bwrap" else None)
    return types.SimpleNamespace(os=fake_os, shutil=fake_shutil)


@pytest.fixture(autouse=True)
def _no_glob(monkeypatch):
    monkeypatch.setattr(glob, "glob", lambda pat: [])


def _pairs(a, flag):
    return [a[i + 1:i + 3] for i, x in enumerate(a) if x == flag]


def _env(a):
    return {a[i + 1]: a[i + 2] for i, x in enumerate(a) if x == "--setenv"}


def test_missing_bwrap_returns_none():
    assert m.plugin_bwrap_cmd(_harness(which=None, exists=[]), ["ls"], "/w", "/p") is None


def test_which_empty_falls_back_to_usr_bin():
    a = m.plugin_bwrap_cmd(_harness(which="", exists=["/usr/bin/bwrap"]), ["ls"], "/w", "/p")
    assert a[0] == "/usr/bin/bwrap"


def test_which_path_used_and_base_flags():
    a = m.plugin_bwrap_cmd(_harness(which="/opt/bwrap"), ["echo", "hi"], "/w", "/p")
    assert isinstance(a, list)
    assert a[:3] == ["/opt/bwrap", "--die-with-parent", "--unshare-all"]
    assert ["/", "/"] in _pairs(a, "--ro-bind")
    assert ["/proc/sys", "/proc/sys"] in _pairs(a, "--ro-bind")
    assert ["/tmp", "/tmp"] in _pairs(a, "--bind")
    assert "--share-net" not in a
    assert a[a.index("--") + 1:] == ["echo", "hi"]


def test_net_flag():
    h = _harness()
    assert "--share-net" in m.plugin_bwrap_cmd(h, [], "/w", "/p", net=True)
    assert "--share-net" not in m.plugin_bwrap_cmd(h, [], "/w", "/p", net=False)


def test_rw_binds_only_existing():
    a = m.plugin_bwrap_cmd(_harness(exists=["/p", "/w"]), [], "/w", "/p")
    assert _pairs(a, "--bind") == [["/tmp", "/tmp"], ["/p", "/p"], ["/w", "/w"]]
    b = m.plugin_bwrap_cmd(_harness(exists=[]), [], "/w", "/p")
    assert _pairs(b, "--bind") == [["/tmp", "/tmp"]]


def test_pdir_and_cwd_path_objects(tmp_path):
    p = tmp_path / "plug"
    p.mkdir()
    a = m.plugin_bwrap_cmd(_harness(exists=[str(p)]), [], p, p)
    assert _pairs(a, "--bind").count([str(p), str(p)]) == 2
    assert a[a.index("--chdir") + 1] == str(p)


def test_fs_roots_filtering():
    h = _harness(exists=["/p", "/data", "/p/sub", "/tmp/x", "/etc", "/etc/ssl"])
    a = m.plugin_bwrap_cmd(h, [], "/w", "/p",
                           fs_roots=["/data", "/p/sub", "/tmp/x", "/etc", "/etc/ssl", "/missing", "", None])
    ro = _pairs(a, "--ro-bind")
    assert ["/data", "/data"] in ro
    for bad in ("/p/sub", "/tmp/x", "/etc", "/etc/ssl", "/missing"):
        assert [bad, bad] not in ro


def test_fs_roots_bad_items_skipped():
    class Boom:
        def __str__(self):
            raise RuntimeError("x")
    a = m.plugin_bwrap_cmd(_harness(exists=["/d"]), [], "/w", "/p", fs_roots=[Boom(), "/d"])
    assert ["/d", "/d"] in _pairs(a, "--ro-bind")


def test_secret_masking_fixed_and_glob(monkeypatch):
    h = _harness(exists=["/etc/gama-harness.env", "/etc/gama-hc-token.env", "/etc/gama-x.env"])
    monkeypatch.setattr(glob, "glob", lambda pat: (
        ["/etc/gama-hc-token.env"] if "token" in pat
        else ["/etc/gama-harness.env", "/etc/gama-x.env", "/etc/gama-gone.env"]))
    a = m.plugin_bwrap_cmd(h, [], "/w", "/p")
    nulls = [p[1] for p in _pairs(a, "--ro-bind") if p[0] == "/dev/null"]
    assert "/etc/gama-hc-token.env" in nulls
    assert "/etc/gama-x.env" in nulls
    assert "/etc/gama-gone.env" not in nulls
    assert nulls.count("/etc/gama-harness.env") == 1


def test_secret_not_masked_when_absent():
    assert "/dev/null" not in m.plugin_bwrap_cmd(_harness(exists=[]), [], "/w", "/p")


def test_tmpfs_for_existing_secret_dirs():
    a = m.plugin_bwrap_cmd(_harness(isdir=["~/.ssh", "workspace/.aws"]), [], "/w", "/p")
    tm = [a[i + 1] for i, x in enumerate(a) if x == "--tmpfs"]
    assert tm == ["/run", "~/.ssh", "workspace/.aws"]


def test_chdir_default_and_clearenv():
    h = _harness()
    for cwd in (None, ""):
        a = m.plugin_bwrap_cmd(h, [], cwd, "/p")
        i = a.index("--chdir")
        assert a[i + 1] == "/tmp"
        assert a[i + 2] == "--clearenv"


def test_env_defaults_from_environ():
    h = _harness(environ={"PATH": "/x/bin", "LANG": "en_US"})
    assert _env(m.plugin_bwrap_cmd(h, [], "/w", "/p")) == {"PATH": "/x/bin", "LANG": "en_US", "HOME": "/tmp"}


def test_env_defaults_when_environ_empty():
    h = _harness(environ={})
    assert _env(m.plugin_bwrap_cmd(h, [], "/w", "/p")) == {
        "PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/tmp"}


def test_extra_env_overrides_stringified_none_skipped():
    h = _harness(environ={"PATH": "/x"})
    a = m.plugin_bwrap_cmd(h, [], "/w", "/p", extra_env={"HOME": "/h", "N": 5, "SKIP": None, "PATH": "/y"})
    e = _env(a)
    assert e["HOME"] == "/h" and e["N"] == "5" and e["PATH"] == "/y"
    assert "SKIP" not in e


def test_extra_env_not_mutated():
    ev = {"A": "1"}
    m.plugin_bwrap_cmd(_harness(), [], "/w", "/p", extra_env=ev)
    assert ev == {"A": "1"}


def test_cmd_tuple_appended_verbatim_no_quoting():
    a = m.plugin_bwrap_cmd(_harness(), ("sh", "-c", "echo 'a b' $X"), "/w", "/p")
    assert a[-3:] == ["sh", "-c", "echo 'a b' $X"]
    assert a[-4] == "--"


def test_empty_cmd_ends_with_separator():
    assert m.plugin_bwrap_cmd(_harness(), [], "/w", "/p")[-1] == "--"


def test_cmd_none_raises():
    with pytest.raises(TypeError):
        m.plugin_bwrap_cmd(_harness(), None, "/w", "/p")


def test_harness_missing_attrs_raises():
    with pytest.raises(AttributeError):
        m.plugin_bwrap_cmd(types.SimpleNamespace(), [], "/w", "/p")


def test_wrapper_forwards_defaults(monkeypatch):
    seen = {}

    def fake(h, cmd, cwd, pdir, net=None, fs_roots=None, extra_env=None):
        seen.update(h=h, cmd=cmd, cwd=cwd, pdir=pdir, net=net, fs_roots=fs_roots, extra_env=extra_env)
        return ["R"]
    monkeypatch.setattr(g, "_plugin_bwrap_cmd_core", fake)
    assert g._plugin_bwrap_cmd(["c"], "/w", "/p") == ["R"]
    assert seen["h"] is g
    assert (seen["cmd"], seen["cwd"], seen["pdir"]) == (["c"], "/w", "/p")
    assert seen["net"] is False and seen["fs_roots"] is None and seen["extra_env"] is None


def test_wrapper_forwards_keywords(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_plugin_bwrap_cmd_core", lambda h, *a, **k: seen.update(a=a, k=k))
    assert g._plugin_bwrap_cmd(["c"], "/w", "/p", net=True, fs_roots=["/r"], extra_env={"A": "b"}) is None
    assert seen["a"] == (["c"], "/w", "/p")
    assert seen["k"] == {"net": True, "fs_roots": ["/r"], "extra_env": {"A": "b"}}


def test_wrapper_real_none_when_no_bwrap(monkeypatch):
    monkeypatch.setattr(g.shutil, "which", lambda n: None)
    real_exists = os.path.exists
    monkeypatch.setattr(g.os.path, "exists", lambda p: False if p == "/usr/bin/bwrap" else real_exists(p))
    assert g._plugin_bwrap_cmd(["x"], "/tmp", "/tmp") is None
