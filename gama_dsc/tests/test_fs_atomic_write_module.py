"""Offline characterization tests for gama_fs_atomic_write and its wrapper."""

import os as real_os
import stat
import threading as real_threading
import types
from pathlib import Path

import pytest

import gama_fs_atomic_write as mod
import gama_harness as g


def _os_namespace(**overrides):
    names = (
        "open", "write", "fsync", "close", "replace", "remove", "chmod",
        "getpid", "stat", "O_WRONLY", "O_CREAT", "O_TRUNC",
    )
    ns = {name: getattr(real_os, name) for name in names}
    ns["path"] = real_os.path
    ns.update(overrides)
    return types.SimpleNamespace(**ns)


def _harness(lock=None, os_module=None, threading=None):
    return types.SimpleNamespace(
        _FS_WRITE_LOCK=lock or real_threading.RLock(),
        os=os_module or _os_namespace(),
        threading=threading or real_threading,
    )


class _Lock:
    def __init__(self):
        self.events = []
        self.held = False

    def __enter__(self):
        self.events.append("enter")
        self.held = True
        return self

    def __exit__(self, exc_type, exc, tb):
        self.events.append(("exit", exc_type))
        self.held = False
        return False


def test_data_variants_are_encoded_or_written_and_return_true(tmp_path):
    cases = [
        ("text.txt", "ž č 😀\n", "ž č 😀\n".encode("utf-8")),
        ("bytes.bin", b"\x00\xff", b"\x00\xff"),
        ("bytearray.bin", bytearray(b"abc"), b"abc"),
        ("none.txt", None, b"None"),
        ("empty.txt", "", b""),
        ("large.txt", "x" * 100_000, b"x" * 100_000),
    ]
    h = _harness()

    for name, data, expected in cases:
        path = tmp_path / name
        assert mod.fs_atomic_write(h, path, data) is True
        assert path.read_bytes() == expected


def test_path_coercion_variants_remain_under_tmp_path(tmp_path):
    targets = {
        "str": tmp_path / "str.txt",
        "pathlib": tmp_path / "pathlib.txt",
        "unicode": tmp_path / "ž.txt",
    }
    h = _harness()
    assert mod.fs_atomic_write(h, str(targets["str"]), "s") is True
    assert mod.fs_atomic_write(h, targets["pathlib"], "p") is True
    assert mod.fs_atomic_write(h, str(targets["unicode"]), "u") is True
    assert [p.read_text(encoding="utf-8") for p in targets.values()] == ["s", "p", "u"]


def test_none_and_bytes_paths_are_stringified_but_redirected_to_tmp(tmp_path):
    target_none = tmp_path / "none-path.txt"
    target_bytes = tmp_path / "bytes-path.txt"
    original_realpath = real_os.path.realpath

    class _Path:
        dirname = staticmethod(real_os.path.dirname)
        basename = staticmethod(real_os.path.basename)
        join = staticmethod(real_os.path.join)
        isfile = staticmethod(real_os.path.isfile)

        @staticmethod
        def realpath(value):
            if value == "None":
                return str(target_none)
            if value == str(b"bytes-path"):
                return str(target_bytes)
            return original_realpath(value)

    h = _harness(os_module=_os_namespace(path=_Path()))
    assert mod.fs_atomic_write(h, None, "n") is True
    assert mod.fs_atomic_write(h, b"bytes-path", "b") is True
    assert target_none.read_text() == "n"
    assert target_bytes.read_text() == "b"


def test_default_and_custom_modes_for_new_and_existing_files(tmp_path):
    new_path = tmp_path / "new"
    assert mod.fs_atomic_write(_harness(), new_path, "x") is True
    assert stat.S_IMODE(new_path.stat().st_mode) == 0o644

    custom = tmp_path / "custom"
    assert mod.fs_atomic_write(_harness(), custom, "x", default_mode=0o600) is True
    assert stat.S_IMODE(custom.stat().st_mode) == 0o600

    existing = tmp_path / "existing"
    existing.write_bytes(b"old")
    real_os.chmod(existing, 0o640)
    assert mod.fs_atomic_write(_harness(), existing, "new", default_mode=0o777) is True
    assert existing.read_text() == "new"
    assert stat.S_IMODE(existing.stat().st_mode) == 0o640


def test_existing_directory_fails_without_replacing_it(tmp_path):
    directory = tmp_path / "directory"
    directory.mkdir()
    with pytest.raises(IsADirectoryError):
        mod.fs_atomic_write(_harness(), directory, b"x")
    assert directory.is_dir()


def test_symlink_writes_real_target_and_preserves_target_mode(tmp_path):
    target = tmp_path / "target"
    target.write_bytes(b"old")
    real_os.chmod(target, 0o640)
    link = tmp_path / "link"
    link.symlink_to(target)

    assert mod.fs_atomic_write(_harness(), link, b"new", default_mode=0o600) is True
    assert target.read_bytes() == b"new"
    assert link.is_symlink()
    assert stat.S_IMODE(target.stat().st_mode) == 0o640


def test_lock_covers_write_and_is_released_after_success(tmp_path):
    lock = _Lock()
    seen = []
    os_module = _os_namespace()
    for name in ("open", "write", "fsync", "close", "replace", "chmod"):
        original = getattr(os_module, name)

        def wrapped(*args, _name=name, _original=original, **kwargs):
            seen.append((_name, lock.held))
            return _original(*args, **kwargs)

        setattr(os_module, name, wrapped)

    assert mod.fs_atomic_write(_harness(lock=lock, os_module=os_module), tmp_path / "x", "x") is True
    assert lock.events == ["enter", ("exit", None)]
    assert seen and all(held for _, held in seen)


def test_lock_is_released_when_open_fails(tmp_path):
    lock = _Lock()
    boom = OSError("open failed")
    os_module = _os_namespace(open=lambda *args, **kwargs: (_ for _ in ()).throw(boom))
    with pytest.raises(OSError, match="open failed"):
        mod.fs_atomic_write(_harness(lock=lock, os_module=os_module), tmp_path / "x", "x")
    assert lock.events == ["enter", ("exit", OSError)]
    assert not lock.held


def test_fsync_close_and_chmod_errors_are_swallowed(tmp_path):
    def fail(*args, **kwargs):
        raise OSError("ignored")

    os_module = _os_namespace(fsync=fail, close=fail, chmod=fail)
    path = tmp_path / "x"
    assert mod.fs_atomic_write(_harness(os_module=os_module), path, "x") is True
    assert path.read_text() == "x"


def test_write_error_is_raised_and_replace_is_not_attempted(tmp_path):
    calls = []

    def fail_write(*args, **kwargs):
        calls.append("write")
        raise OSError("write failed")

    def unexpected_replace(*args, **kwargs):
        calls.append("replace")
        raise AssertionError("replace must not run")

    os_module = _os_namespace(write=fail_write, replace=unexpected_replace)
    with pytest.raises(OSError, match="write failed"):
        mod.fs_atomic_write(_harness(os_module=os_module), tmp_path / "x", b"x")
    assert calls == ["write"]


def test_replace_error_removes_temp_and_is_reraised(tmp_path):
    calls = []

    def fail_replace(temp, destination):
        calls.append((temp, destination))
        raise OSError("rename failed")

    os_module = _os_namespace(replace=fail_replace)
    destination = tmp_path / "x"
    with pytest.raises(OSError, match="rename failed"):
        mod.fs_atomic_write(_harness(os_module=os_module), destination, b"x")
    assert calls and calls[0][1] == str(destination)
    assert not list(tmp_path.glob(".*.tmp.*"))
    assert not destination.exists()


def test_wrapper_uses_harness_namespace_and_forwards_default_mode_by_keyword(monkeypatch, tmp_path):
    calls = []

    def fake_core(namespace, path, data, **kwargs):
        calls.append((namespace, path, data, kwargs))
        return True

    monkeypatch.setattr(g, "_fs_atomic_write_core", fake_core)
    path = tmp_path / "wrapper"
    assert g._fs_atomic_write(path, "data") is True
    assert g._fs_atomic_write(path, b"data", default_mode=0o600) is True
    assert calls == [
        (g, path, "data", {"default_mode": 0o644}),
        (g, path, b"data", {"default_mode": 0o600}),
    ]
