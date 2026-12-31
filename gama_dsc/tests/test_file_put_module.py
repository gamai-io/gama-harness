"""Offline characterization tests for gama_file_put.file_put and its wrapper."""
import base64
import os
import types

import pytest

import gama_file_put as mod
import gama_harness as g


class _RemoteFile:
    def __init__(self, sink, fail=None):
        self.sink = sink
        self.fail = fail

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def write(self, data):
        if self.fail:
            raise self.fail
        self.sink.append(data)


class _Sftp:
    def __init__(self, sink, open_error=None, write_error=None):
        self.sink = sink
        self.open_error = open_error
        self.write_error = write_error
        self.opened = []
        self.closed = 0

    def open(self, path, mode):
        self.opened.append((path, mode))
        if self.open_error:
            raise self.open_error
        return _RemoteFile(self.sink, self.write_error)

    def close(self):
        self.closed += 1


def _harness(*, local=False, blocked=None, sftp=None, local_result=False,
             is_local=None):
    sftp_fn = sftp if callable(sftp) else (lambda node: sftp)
    return types.SimpleNamespace(
        _file_put_blocked=blocked or (lambda path, local=False: ""),
        _is_local_target=is_local or (lambda node: local),
        _sftp=sftp_fn,
        os=os,
        local_result=local_result,
    )


def test_local_text_write_and_result_shape(tmp_path):
    path = tmp_path / "nested" / "note.txt"

    result = mod.file_put(_harness(local=True), "node", str(path), content="čć")

    assert result == {
        "ok": True,
        "node": "node",
        "path": str(path),
        "bytes": len("čć".encode("utf-8")),
        "via": "local",
    }
    assert path.read_bytes() == "čć".encode("utf-8")


@pytest.mark.parametrize("node", [None, "", "local", "localhost", "127.0.0.1", "self", "ovaj", "ova", "ovo", "lokalno", "tu"])
def test_local_node_variants_use_local_path(tmp_path, node):
    path = tmp_path / ("f-%s.txt" % ("none" if node is None else repr(node)))
    result = mod.file_put(_harness(), node, path, content="x")

    assert result["ok"] is True
    assert result["via"] == "local"
    assert path.read_bytes() == b"x"


@pytest.mark.parametrize("content", [None, "", b"bytes", "ž"])
def test_local_content_variants_are_stringified_then_utf8_encoded(tmp_path, content):
    path = tmp_path / "content.bin"

    result = mod.file_put(_harness(local=True), None, path, content=content)

    expected = str(content if content is not None else "").encode("utf-8")
    assert result["ok"] is True and result["bytes"] == len(expected)
    assert path.read_bytes() == expected


@pytest.mark.parametrize("b64", [None, "", base64.b64encode(b"\x00\xff").decode(), b"aGk="])
def test_local_b64_variants_take_precedence(tmp_path, b64):
    path = tmp_path / "encoded.bin"
    result = mod.file_put(_harness(local=True), "local", path, content="ignored", b64=b64)

    expected = str("ignored").encode() if not b64 else base64.b64decode(b64)
    assert result["ok"] is True
    assert path.read_bytes() == expected


def test_local_b64_decode_failure_is_local_error(tmp_path):
    path = tmp_path / "bad.bin"

    result = mod.file_put(_harness(local=True), "local", path, b64="not-base64")

    assert result == {
        "ok": False,
        "node": "local",
        "path": path,
        "err": "local: Invalid base64-encoded string: number of data characters (9) cannot be 1 more than a multiple of 4",
        "via": "local",
    }


def test_local_blocked_result_is_propagated_before_writing(tmp_path):
    path = tmp_path / "blocked.txt"
    calls = []

    def blocked(raw_path, local=False):
        calls.append((raw_path, local))
        return "blocked by test"

    result = mod.file_put(_harness(local=True, blocked=blocked), "local", path, content="x")

    assert result == {"ok": False, "node": "local", "path": path, "err": "blocked by test"}
    assert calls == [(str(path), True)]
    assert not path.exists()


def test_remote_write_and_b64_result_shape():
    sink = []
    sftp = _Sftp(sink)
    h = _harness(sftp=sftp, is_local=lambda node: False)

    result = mod.file_put(h, "srv", "/tmp/remote.bin", content="ignored", b64="aGk=")

    assert result == {"ok": True, "node": "srv", "path": "/tmp/remote.bin", "bytes": 2}
    assert sink == [b"hi"]
    assert sftp.opened == [("/tmp/remote.bin", "wb")] and sftp.closed == 1


@pytest.mark.parametrize("remote_path", [None, "", b"bin", "ž/файл"])
def test_remote_path_variants_reach_blocker_and_sftp(remote_path):
    sink = []
    sftp = _Sftp(sink)
    seen = []

    def blocked(path, local=False):
        seen.append((path, local))
        return ""

    result = mod.file_put(_harness(blocked=blocked, sftp=sftp, is_local=lambda _: False), "srv", remote_path, content=None)

    assert result["ok"] is True
    assert result["bytes"] == 0
    assert seen == [(remote_path, False)]
    assert sftp.opened == [(remote_path, "wb")]


def test_remote_content_bytes_is_stringified_and_unicode_is_utf8():
    for content in (b"bytes", "ž"):
        sink = []
        sftp = _Sftp(sink)
        result = mod.file_put(_harness(sftp=sftp, is_local=lambda _: False), "srv", "/x", content=content)
        expected = str(content).encode("utf-8")
        assert result["bytes"] == len(expected) and sink == [expected]


def test_remote_blocked_result_is_propagated_without_sftp_call():
    calls = []
    h = _harness(
        blocked=lambda path, local=False: "remote blocked",
        sftp=lambda node: calls.append(node),
        is_local=lambda _: False,
    )

    result = mod.file_put(h, "srv", "/secret", content="x")

    assert result == {"ok": False, "node": "srv", "path": "/secret", "err": "remote blocked"}
    assert calls == []


def test_missing_node_sftp_error_is_caught():
    result = mod.file_put(_harness(sftp=lambda node: (_ for _ in ()).throw(RuntimeError("unknown node"))), "srv", "/x", content="x")

    assert result == {"ok": False, "node": "srv", "path": "/x", "err": "sftp: unknown node"}


def test_missing_sftp_dependency_fails_at_module_preamble():
    h = _harness()
    del h._sftp

    with pytest.raises(AttributeError):
        mod.file_put(h, "srv", "/x", content="x")


def test_remote_write_failure_returns_sftp_error_and_does_not_close():
    sftp = _Sftp([], write_error=RuntimeError("write failed"))

    result = mod.file_put(_harness(sftp=sftp, is_local=lambda _: False), "srv", "/x", content="x")

    assert result == {"ok": False, "node": "srv", "path": "/x", "err": "sftp: write failed"}
    assert sftp.closed == 0


def test_wrapper_defaults_and_keyword_forwarding(monkeypatch):
    calls = []

    def fake(harness, node, remote_path, content=None, b64=None):
        calls.append((harness, node, remote_path, content, b64))
        return None

    monkeypatch.setattr(g, "file_put_core", fake)
    assert g.file_put("srv", "/x") is None
    assert g.file_put(node="n", remote_path="p", content="text", b64="Yg==") is None

    assert calls == [
        (g, "srv", "/x", None, None),
        (g, "n", "p", "text", "Yg=="),
    ]
