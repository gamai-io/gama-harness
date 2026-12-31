"""Offline characterization tests for gama_file_put_blocked.file_put_blocked and harness wrapper g._file_put_blocked."""
import os
import types

import pytest

import gama_file_put_blocked as m
import gama_harness as g

SECRET = "writing secrets is not allowed"
SYMLINK = "symlinked path component is not allowed"


def _ns(deny_abs=(), deny_seg=(), deny_name=None, local_blocked=None, os_mod=os):
    return types.SimpleNamespace(
        _FS_DENY_ABS=set(deny_abs),
        _FS_DENY_SEG=set(deny_seg),
        _fs_deny_name=deny_name or (lambda p: False),
        _local_file_blocked=local_blocked or (lambda p: False),
        os=os_mod,
    )


def _raiser(*_a, **_k):
    raise RuntimeError("boom")


def test_empty_and_none_paths():
    h = _ns()
    for p in (None, "", "   "):
        assert m.file_put_blocked(h, p) == "empty path"
        assert m.file_put_blocked(h, p, local=False) == "empty path"


def test_clean_path_returns_falsy_empty_string(tmp_path):
    r = m.file_put_blocked(_ns(), str(tmp_path / "ok.txt"))
    assert r == "" and isinstance(r, str) and not r
    assert m.file_put_blocked(_ns(), "/srv/a/b.txt", local=False) == ""


def test_local_file_blocked_true_false_raising(tmp_path):
    p = str(tmp_path / "x.txt")
    assert m.file_put_blocked(_ns(local_blocked=lambda r: True), p) == SECRET
    assert m.file_put_blocked(_ns(local_blocked=lambda r: False), p) == ""
    assert m.file_put_blocked(_ns(local_blocked=_raiser), p) == "path validation failed"


def test_local_blocked_receives_raw():
    seen = []
    h = _ns(local_blocked=lambda r: seen.append(r) or False)
    m.file_put_blocked(h, "~/foo", local=True)
    m.file_put_blocked(h, "~/foo", local=False)
    assert seen[0] == os.path.expanduser("~/foo")
    assert seen[1] == "~/foo"


def test_deny_name_true_false_raising(tmp_path):
    p = str(tmp_path / "a.txt")
    assert m.file_put_blocked(_ns(deny_name=lambda c: True), p) == SECRET
    assert m.file_put_blocked(_ns(deny_name=lambda c: False), p) == ""
    seen = []
    m.file_put_blocked(_ns(deny_name=lambda c: seen.append(c) or False), p)
    assert p in seen
    assert m.file_put_blocked(_ns(deny_name=_raiser), p) == "path validation failed"


@pytest.mark.parametrize("name", [
    "providers.json", "HARNESS.JSON", "config.env", "_vault.json", "policy.json",
    "hooks.json", "mcp_servers.json", "sigil_control_token", "_token_ledger.db",
])
def test_blocked_basenames(name, tmp_path):
    assert m.file_put_blocked(_ns(), str(tmp_path / name)) == SECRET
    assert m.file_put_blocked(_ns(), "/r/" + name, local=False) == SECRET
    assert m.file_put_blocked(_ns(), "C:\\r\\" + name, local=False) == SECRET
    assert m.file_put_blocked(_ns(), "/r/" + name + "/", local=False) == SECRET


def test_similar_basename_not_blocked():
    assert m.file_put_blocked(_ns(), "/r/providers.json.bak", local=False) == ""


def test_deny_abs_exact_and_prefix():
    h = _ns(deny_abs={"/secret/dir"})
    assert m.file_put_blocked(h, "/secret/dir", local=False) == SECRET
    assert m.file_put_blocked(h, "/secret/dir/sub/f", local=False) == SECRET
    assert m.file_put_blocked(h, "/secret/dirx/f", local=False) == ""
    h2 = _ns(deny_abs=["/secret/dir/"])
    assert m.file_put_blocked(h2, "/secret/dir/f", local=False) == SECRET


def test_deny_abs_normalized_candidates():
    h = _ns(deny_abs={"/secret/dir"})
    assert m.file_put_blocked(h, "/a/../secret/dir/f", local=False) == SECRET
    assert m.file_put_blocked(h, "/a/../secret/dir/f", local=True) == SECRET
    assert m.file_put_blocked(h, "/secret//dir/f", local=False) == SECRET


def test_deny_seg():
    h = _ns(deny_seg={".ssh"})
    assert m.file_put_blocked(h, "/home/u/.ssh/id", local=False) == SECRET
    assert m.file_put_blocked(h, "C:\\u\\.ssh\\id", local=False) == SECRET
    assert m.file_put_blocked(h, "/home/u/ssh/id", local=False) == ""
    assert m.file_put_blocked(h, "/home/u/.ssh.d/id", local=False) == ""


def test_relative_resolves_against_cwd_local(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    h = _ns(deny_abs={os.path.realpath(str(tmp_path / "sec"))})
    assert m.file_put_blocked(h, "sec/f", local=True) == SECRET
    # non-local does not absolutize
    assert m.file_put_blocked(h, "sec/f", local=False) == ""


def test_traversal_local(tmp_path, monkeypatch):
    (tmp_path / "ok").mkdir()
    monkeypatch.chdir(tmp_path / "ok")
    h = _ns(deny_abs={os.path.realpath(str(tmp_path / "sec"))})
    assert m.file_put_blocked(h, "../sec/f") == SECRET


def test_symlinked_component_rejected(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    os.symlink(real, link)
    assert m.file_put_blocked(_ns(), str(link / "f.txt")) == SYMLINK
    assert m.file_put_blocked(_ns(), str(real / "f.txt")) == ""
    os.symlink(real / "t", real / "fl")  # dangling symlink as final component
    assert m.file_put_blocked(_ns(), str(real / "fl")) == SYMLINK
    # not enforced for remote paths
    assert m.file_put_blocked(_ns(), str(link / "f.txt"), local=False) == ""


def test_symlink_precedes_deny_check(tmp_path):
    real = tmp_path / "sec"
    real.mkdir()
    link = tmp_path / "ln"
    os.symlink(real, link)
    h = _ns(deny_abs={str(real)})
    assert m.file_put_blocked(h, str(link / "f")) == SYMLINK


def test_realpath_and_islink_exceptions_swallowed():
    fake_path = types.SimpleNamespace(
        expanduser=os.path.expanduser, abspath=os.path.abspath, normpath=os.path.normpath,
        realpath=_raiser, sep="/", join=os.path.join, basename=os.path.basename,
        islink=_raiser,
    )
    fake_os = types.SimpleNamespace(path=fake_path)
    assert m.file_put_blocked(_ns(os_mod=fake_os), "/x/y.txt") == ""


def test_os_failure_gives_validation_failed():
    bad = types.SimpleNamespace(path=types.SimpleNamespace(expanduser=_raiser))
    assert m.file_put_blocked(_ns(os_mod=bad), "/x") == "path validation failed"
    # non-local skips expanduser but basename still needs os.path
    assert m.file_put_blocked(_ns(os_mod=bad), "/x", local=False) == "path validation failed"


def test_unicode_paths(tmp_path):
    assert m.file_put_blocked(_ns(), str(tmp_path / "résumé_日本.txt")) == ""
    assert m.file_put_blocked(_ns(deny_seg={"秘密"}), "/a/秘密/f", local=False) == SECRET


def test_non_string_path_stringified():
    assert m.file_put_blocked(_ns(), 12345, local=False) == ""
    assert m.file_put_blocked(_ns(), 0, local=False) == "empty path"


def test_live_harness_deny_cases(tmp_path):
    assert g._file_put_blocked("") == "empty path"
    assert g._file_put_blocked(None) == "empty path"
    assert g._file_put_blocked("/tmp/providers.json") == SECRET
    assert g._file_put_blocked("/remote/providers.json", local=False) == SECRET
    r = g._file_put_blocked(str(tmp_path / "plain.txt"))
    assert isinstance(r, str)
    assert r in ("", SYMLINK)


def test_wrapper_default_local_true_and_forwarding(monkeypatch):
    calls = []

    def fake(harness, path, local=None):
        calls.append((harness, path, local))
        return "sentinel"

    monkeypatch.setattr(g, "_file_put_blocked_core", fake)
    assert g._file_put_blocked("p") == "sentinel"
    assert g._file_put_blocked("q", local=False) == "sentinel"
    assert g._file_put_blocked("r", False) == "sentinel"
    assert calls[0] == (g, "p", True)
    assert calls[1] == (g, "q", False)
    assert calls[2] == (g, "r", False)
