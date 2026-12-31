"""Offline characterization tests for gama_jr_rotate and its harness wrapper."""
import builtins
import os
import threading
from types import SimpleNamespace

import gama_harness as g
import gama_jr_rotate as mod


def make_h(**over):
    h = SimpleNamespace(
        _JR_FILE_LOCK=threading.Lock(),
        _JR_IO_LOCK=threading.Lock(),
        _JR_KEEP_LINES=2,
        _JR_LOCK=threading.Lock(),
        _JR_MAX_BYTES=10,
        _JR_ROT_PENDING=set(),
        os=os,
        threading=threading,
    )
    for key, value in over.items():
        setattr(h, key, value)
    return h


def write(path, data):
    path.write_bytes(data)
    return str(path)


def test_missing_file_returns_false_and_clears_pending(tmp_path):
    p = str(tmp_path / "missing journal.log")
    h = make_h(_JR_ROT_PENDING={p})

    assert mod.jr_rotate(h, p) is False
    assert h._JR_ROT_PENDING == set()
    assert h._JR_IO_LOCK.acquire(blocking=False) is True
    h._JR_IO_LOCK.release()


def test_empty_file_at_zero_threshold_is_not_rotated(tmp_path):
    p = tmp_path / "empty.log"
    p.write_bytes(b"")
    h = make_h(_JR_MAX_BYTES=0, _JR_ROT_PENDING={p})

    assert mod.jr_rotate(h, p) is False
    assert p.read_bytes() == b""
    assert h._JR_ROT_PENDING == set()


def test_small_file_is_not_rotated(tmp_path):
    p = tmp_path / "nested dir" / "small.log"
    p.parent.mkdir()
    data = b"one\ntwo\n"
    write(p, data)
    h = make_h(_JR_MAX_BYTES=len(data))

    assert mod.jr_rotate(h, str(p)) is False
    assert p.read_bytes() == b"one\ntwo\n"


def test_large_file_keeps_last_nonblank_lines_and_returns_bool(tmp_path):
    p = tmp_path / "large.log"
    write(p, b"first\n  \n second \n\nthird\n")
    h = make_h(_JR_MAX_BYTES=1, _JR_KEEP_LINES=2, _JR_ROT_PENDING={str(p)})

    result = mod.jr_rotate(h, str(p))

    assert result is True
    assert p.read_bytes() == b" second \nthird\n"
    assert h._JR_ROT_PENDING == set()
    assert not list(tmp_path.glob("*.rot.*.tmp"))


def test_path_object_and_spaces_are_supported(tmp_path):
    p = tmp_path / "a path" / "journal with spaces.log"
    p.parent.mkdir()
    write(p, b"a\nb\nc\n")
    h = make_h(_JR_MAX_BYTES=0, _JR_KEEP_LINES=1, _JR_ROT_PENDING={p})

    assert mod.jr_rotate(h, p) is True
    assert p.read_bytes() == b"c\n"
    assert h._JR_ROT_PENDING == set()


def test_keep_lines_zero_uses_python_negative_zero_slice(tmp_path):
    p = tmp_path / "zero.log"
    write(p, b"a\nb\n")
    h = make_h(_JR_MAX_BYTES=0, _JR_KEEP_LINES=0)

    assert mod.jr_rotate(h, str(p)) is True
    assert p.read_bytes() == b"a\nb\n"


def test_bytes_appended_before_file_lock_are_preserved(tmp_path):
    p = tmp_path / "append.log"
    write(p, b"old\n")
    real_path = os.path

    class AppendOnEnter:
        def __enter__(self):
            with open(p, "ab") as f:
                f.write(b"new-after-read\n")
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    h = make_h(_JR_MAX_BYTES=1, _JR_KEEP_LINES=1, _JR_FILE_LOCK=AppendOnEnter())
    h.os = SimpleNamespace(path=real_path, replace=os.replace, exists=os.path.exists, remove=os.remove)

    assert mod.jr_rotate(h, str(p)) is True
    assert p.read_bytes() == b"old\nnew-after-read\n"


def test_io_lock_timeout_returns_false_without_release(tmp_path):
    class BusyLock:
        def __init__(self):
            self.calls = []

        def acquire(self, **kwargs):
            self.calls.append(kwargs)
            return False

        def release(self):
            raise AssertionError("a lock not acquired must not be released")

    p = str(tmp_path / "not-used.log")
    io_lock = BusyLock()
    h = make_h(_JR_IO_LOCK=io_lock, _JR_ROT_PENDING={p})

    assert mod.jr_rotate(h, p) is False
    assert io_lock.calls == [{"timeout": 0.5}]
    assert h._JR_ROT_PENDING == set()


def test_getsize_error_is_swallowed_and_locks_are_released(tmp_path):
    p = str(tmp_path / "size-error.log")

    class BadPath:
        def getsize(self, value):
            assert value == p
            raise OSError("gone")

    h = make_h()
    h.os = SimpleNamespace(path=BadPath(), replace=os.replace, exists=os.path.exists, remove=os.remove)

    assert mod.jr_rotate(h, p) is False
    assert h._JR_IO_LOCK.acquire(blocking=False) is True
    h._JR_IO_LOCK.release()


def test_write_error_returns_false_and_removes_partial_tmp(tmp_path, monkeypatch):
    p = tmp_path / "write-error.log"
    write(p, b"x" * 20)
    h = make_h(_JR_MAX_BYTES=1)
    real_open = builtins.open

    def bad_open(path, mode="r", *args, **kwargs):
        if str(path).endswith(".rot.%d.tmp" % threading.get_ident()) and mode == "wb":
            raise OSError("write failed")
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", bad_open)
    assert mod.jr_rotate(h, str(p)) is False
    assert p.read_bytes() == b"x" * 20
    assert not list(tmp_path.glob("*.tmp"))


def test_rename_and_delete_errors_are_swallowed(tmp_path):
    p = tmp_path / "rename-error.log"
    write(p, b"x" * 20)

    def bad_replace(source, target):
        assert target == str(p)
        assert os.path.exists(source)
        raise OSError("rename failed")

    def bad_remove(path):
        raise OSError("delete failed")

    h = make_h(_JR_MAX_BYTES=1)
    h.os = SimpleNamespace(
        path=os.path,
        replace=bad_replace,
        exists=os.path.exists,
        remove=bad_remove,
    )

    assert mod.jr_rotate(h, str(p)) is False
    assert list(tmp_path.glob("*.tmp"))
    assert h._JR_ROT_PENDING == set()


def test_file_lock_exception_returns_false_and_releases_io_lock(tmp_path):
    p = tmp_path / "lock-error.log"
    write(p, b"x" * 20)

    class BrokenLock:
        def __enter__(self):
            raise RuntimeError("lock failed")

        def __exit__(self, exc_type, exc, tb):
            return False

    h = make_h(_JR_MAX_BYTES=1, _JR_FILE_LOCK=BrokenLock())
    assert mod.jr_rotate(h, str(p)) is False
    assert h._JR_IO_LOCK.acquire(blocking=False) is True
    h._JR_IO_LOCK.release()


def test_wrapper_forwards_harness_module_and_path(monkeypatch, tmp_path):
    p = str(tmp_path / "wrapper.log")
    seen = []

    def fake(harness, path):
        seen.append((harness, path))
        return {"shape": "stub-result"}

    monkeypatch.setattr(g, "_jr_rotate_core", fake)
    assert g._jr_rotate(p) == {"shape": "stub-result"}
    assert seen == [(g, p)]
