"""Offline characterization tests for gama_file_list.file_list and its wrapper."""

import stat
import types

import pytest

import gama_file_list as m
import gama_harness as g


def _ns(ssh=None, sftp=None):
    """The extracted module reads exactly these two attributes at call time."""
    return types.SimpleNamespace(SSH=ssh, _sftp=sftp)


class _Sftp:
    def __init__(self, names, stats=None, list_exc=None, close_exc=None):
        self.names = names
        self.stats = stats or {}
        self.list_exc = list_exc
        self.close_exc = close_exc
        self.calls = []

    def listdir(self, path):
        self.calls.append(("listdir", path))
        if self.list_exc:
            raise self.list_exc
        return self.names

    def stat(self, path):
        self.calls.append(("stat", path))
        return self.stats[path]

    def close(self):
        self.calls.append(("close",))
        if self.close_exc:
            raise self.close_exc


class _St:
    def __init__(self, mode, size=0):
        self.st_mode = mode
        self.st_size = size


def test_local_listing_is_sorted_and_formats_entries(tmp_path):
    (tmp_path / "z.txt").write_bytes(b"123")
    (tmp_path / "a-dir").mkdir()
    out = m.file_list(_ns(), "local", str(tmp_path))

    assert out == {
        "ok": True,
        "node": "local",
        "path": str(tmp_path),
        "items": [
            {"name": "a-dir", "size": (tmp_path / "a-dir").stat().st_size, "dir": True},
            {"name": "z.txt", "size": 3, "dir": False},
        ],
        "count": 2,
        "via": "local",
    }


@pytest.mark.parametrize("node", ["", "localhost", "127.0.0.1", "self", "ovaj", "ova", "ovo", "lokalno", "tu", "localnode"])
def test_local_node_aliases_and_relative_traversal_paths(tmp_path, monkeypatch, node):
    (tmp_path / "parent").mkdir()
    (tmp_path / "parent" / "inside.txt").write_text("x", encoding="utf-8")
    monkeypatch.chdir(tmp_path / "parent")

    out = m.file_list(_ns(), node, "../parent/./")

    assert out["ok"] is True
    assert out["path"] == "../parent/./"
    assert [item["name"] for item in out["items"]] == ["inside.txt"]


def test_local_empty_path_is_reported_as_error():
    out = m.file_list(_ns(), "local", "")

    assert out["ok"] is False
    assert out["node"] == "local"
    assert out["path"] == ""
    assert out["err"]


def test_missing_node_and_none_ssh_are_access_denied():
    for node in ("server", None):
        assert m.file_list(_ns(ssh=None), node, "/tmp") == {
            "ok": False,
            "node": node,
            "path": "/tmp",
            "err": "access denied",
        }


def test_sftp_success_sorts_skips_dot_entries_formats_paths_and_closes():
    sf = _Sftp(
        ["z.txt", ".", "sub", "..", "a.txt"],
        {
            "/remote/sub": _St(stat.S_IFDIR, 4096),
            "/remote/z.txt": _St(stat.S_IFREG, 12),
            "/remote/a.txt": _St(stat.S_IFREG, 2),
        },
    )
    out = m.file_list(_ns(ssh=object(), sftp=lambda node: sf), "node1", "/remote/")

    assert out["ok"] is True and out["via"] == "sftp"
    assert out["count"] == 3
    assert out["items"] == [
        {"name": "a.txt", "size": 2, "dir": False},
        {"name": "sub", "size": 4096, "dir": True},
        {"name": "z.txt", "size": 12, "dir": False},
    ]
    assert sf.calls[-1] == ("close",)


def test_sftp_stat_failure_becomes_zero_size_file_and_close_failure_is_ignored():
    sf = _Sftp(["broken"], {}, close_exc=RuntimeError("close failed"))
    out = m.file_list(_ns(ssh=object(), sftp=lambda node: sf), "node1", "/x")

    assert out["ok"] is True
    assert out["items"] == [{"name": "broken", "size": 0, "dir": False}]


def test_sftp_listdir_failure_falls_back_to_quoted_ssh_and_preserves_path():
    calls = []

    class SSH:
        @staticmethod
        def exec(node, command, timeout=60):
            calls.append((node, command, timeout))
            return {"stdout": "b/\na\n"}

    path = "/tmp/a b; echo unsafe"
    out = m.file_list(_ns(SSH, lambda node: (_ for _ in ()).throw(RuntimeError("no sftp"))), "node1", path)

    assert out == {
        "ok": True,
        "node": "node1",
        "path": path,
        "items": [{"name": "b", "dir": True}, {"name": "a", "dir": False}],
        "count": 2,
        "via": "ssh",
    }
    assert calls[0][1] == "ls -1p -- '/tmp/a b; echo unsafe' 2>/dev/null"


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        ({"out": "one\ntwo/\n"}, ["one", "two"]),
        ("one\ntwo/\n", ["one", "two"]),
        (None, ["None"]),
        ({"stderr": "ignored"}, []),
    ],
)
def test_ssh_fallback_result_shapes(result, expected):
    class SSH:
        @staticmethod
        def exec(node, command, timeout=60):
            return result

    out = m.file_list(_ns(ssh=SSH, sftp=lambda node: None), "node", ".")

    assert [item["name"] for item in out["items"]] == expected
    assert out["count"] == len(expected)
    assert out["via"] == "ssh"


def test_ssh_exec_error_is_returned_and_sftp_failure_is_hidden():
    class SSH:
        @staticmethod
        def exec(*args, **kwargs):
            raise RuntimeError("SSH result error")

    out = m.file_list(_ns(ssh=SSH, sftp=lambda node: None), "node", "/x")

    assert out == {"ok": False, "node": "node", "path": "/x", "err": "SSH result error"}


@pytest.mark.parametrize("timeout", [60, 7, "7", None, -10, 10**9])
def test_timeout_default_custom_string_invalid_and_unclamped_values_are_forwarded(timeout):
    calls = []

    class SSH:
        @staticmethod
        def exec(node, command, timeout=60):
            calls.append(timeout)
            return ""

    out = m.file_list(_ns(ssh=SSH, sftp=lambda node: None), "node", ".", timeout=timeout)

    assert out["ok"] is True
    assert calls == [timeout]


def test_sftp_items_are_truncated_to_200_but_count_keeps_full_listing():
    names = ["%03d" % i for i in range(205)]
    sf = _Sftp(names, {"/x/%03d" % i: _St(stat.S_IFREG, i) for i in range(205)})
    out = m.file_list(_ns(ssh=object(), sftp=lambda node: sf), "node", "/x")

    assert len(out["items"]) == 200
    assert out["count"] == 205
    assert out["items"][0]["name"] == "000"
    assert out["items"][-1]["name"] == "199"


def test_ssh_items_are_truncated_to_200_but_count_keeps_full_listing():
    class SSH:
        @staticmethod
        def exec(*args, **kwargs):
            return "\n".join("%03d" % i for i in range(205))

    out = m.file_list(_ns(ssh=SSH, sftp=lambda node: None), "node", "/x")

    assert len(out["items"]) == 200
    assert out["count"] == 205
    assert out["items"][-1] == {"name": "199", "dir": False}


def test_harness_wrapper_defaults_and_keyword_forwarding(monkeypatch):
    calls = []

    def core(harness, node, path=".", timeout=60):
        calls.append((harness, node, path, timeout))
        return {"ok": True}

    monkeypatch.setattr(g, "file_list_core", core)
    assert g.file_list("node") == {"ok": True}
    assert g.file_list("node", path="/tmp/x", timeout="custom") == {"ok": True}

    assert calls == [(g, "node", ".", 60), (g, "node", "/tmp/x", "custom")]
