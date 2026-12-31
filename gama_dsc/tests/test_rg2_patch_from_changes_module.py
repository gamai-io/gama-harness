"""Offline characterization tests for gama_rg2_patch_from_changes and its wrapper."""
import types

import pytest

import gama_rg2_patch_from_changes as m
import gama_harness as g

H = types.SimpleNamespace()


def _w(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return str(p)


def _entry(path, before=None, after=None, existed=True):
    d = {"path": path, "existed": existed}
    if before is not None:
        d["before_path"] = before
    if after is not None:
        d["after_path"] = after
    return d


@pytest.mark.parametrize("files", [None, [], (), {}, ""])
def test_empty_inputs_return_empty_str(files):
    assert m.rg2_patch_from_changes(H, files) == ""


def test_modified_hunk_and_headers(tmp_path):
    b = _w(tmp_path, "b", "one\ntwo\nthree\n")
    a = _w(tmp_path, "a", "one\nTWO\nthree\n")
    out = m.rg2_patch_from_changes(H, [_entry("src/x.py", b, a)])
    assert isinstance(out, str)
    assert out.startswith("diff --git a/src/x.py b/src/x.py\n--- a/src/x.py\n+++ b/src/x.py\n")
    assert "@@ -1,3 +1,3 @@" in out
    assert "\n-two\n+TWO\n" in out
    assert " one" in out and " three" in out
    assert out.endswith("\n")


def test_added_uses_dev_null(tmp_path):
    a = _w(tmp_path, "a", "hello\nworld\n")
    out = m.rg2_patch_from_changes(H, [_entry("/new.txt", None, a, existed=False)])
    assert "diff --git a/new.txt b/new.txt\n--- /dev/null\n+++ b/new.txt\n" in out
    assert "@@ -0,0 +1,2 @@" in out
    assert "+hello\n+world\n" in out


def test_deleted_file(tmp_path):
    b = _w(tmp_path, "b", "bye\n")
    out = m.rg2_patch_from_changes(H, [_entry("gone.txt", b, None)])
    assert "--- a/gone.txt\n+++ b/gone.txt\n" in out
    assert "@@ -1 +0,0 @@" in out
    assert "-bye" in out


def test_binary_skipped(tmp_path):
    b = _w(tmp_path, "b", b"\x00\x01")
    a = _w(tmp_path, "a", b"text\n")
    assert m.rg2_patch_from_changes(H, [_entry("bin", b, a)]) == ""
    assert m.rg2_patch_from_changes(H, [_entry("bin", None, b, existed=False)]) == ""


def test_both_empty_or_identical_skipped(tmp_path):
    e1 = _w(tmp_path, "e1", b"")
    e2 = _w(tmp_path, "e2", b"")
    s1 = _w(tmp_path, "s1", "same\n")
    s2 = _w(tmp_path, "s2", "same\n")
    assert m.rg2_patch_from_changes(H, [_entry("e", e1, e2), _entry("s", s1, s2)]) == ""


def test_empty_to_content(tmp_path):
    e = _w(tmp_path, "e", b"")
    a = _w(tmp_path, "a", "x\n")
    out = m.rg2_patch_from_changes(H, [_entry("f", e, a)])
    assert "+x" in out and "@@ -0,0 +1 @@" in out


def test_multiline_multiple_hunks(tmp_path):
    before = "\n".join("l%d" % i for i in range(30)) + "\n"
    lines = before.splitlines()
    lines[2] = "CHANGED2"
    lines[25] = "CHANGED25"
    b = _w(tmp_path, "b", before)
    a = _w(tmp_path, "a", "\n".join(lines) + "\n")
    out = m.rg2_patch_from_changes(H, [_entry("big", b, a)])
    assert out.count("\n@@ ") == 2
    assert "-l2\n+CHANGED2" in out and "-l25\n+CHANGED25" in out


def test_crlf_and_no_trailing_newline(tmp_path):
    b = _w(tmp_path, "b", "a\r\nb")
    a = _w(tmp_path, "a", "a\r\nc")
    out = m.rg2_patch_from_changes(H, [_entry("w", b, a)])
    assert "-b\n+c\n" in out
    assert "\r" not in out


def test_unicode_content_and_path(tmp_path):
    b = _w(tmp_path, "b", "olá\n")
    a = _w(tmp_path, "a", "olá mundo ✓\n")
    out = m.rg2_patch_from_changes(H, [_entry("dir/日本.txt", b, a)])
    assert "diff --git a/dir/日本.txt b/dir/日本.txt" in out
    assert "-olá\n+olá mundo ✓" in out


def test_invalid_utf8_replaced(tmp_path):
    b = _w(tmp_path, "b", b"\xff\n")
    a = _w(tmp_path, "a", b"ok\n")
    out = m.rg2_patch_from_changes(H, [_entry("f", b, a)])
    assert "-�\n+ok" in out


def test_missing_files_treated_as_empty(tmp_path):
    a = _w(tmp_path, "a", "x\n")
    out = m.rg2_patch_from_changes(H, [_entry("f", str(tmp_path / "nope"), a)])
    assert "+x" in out
    assert m.rg2_patch_from_changes(H, [_entry("f", str(tmp_path / "nope"), str(tmp_path / "nope2"))]) == ""


def test_missing_or_blank_path_skipped(tmp_path):
    a = _w(tmp_path, "a", "x\n")
    files = [{"after_path": a}, {"path": "", "after_path": a}, {"path": None, "after_path": a}]
    assert m.rg2_patch_from_changes(H, files) == ""


def test_multiple_entries_concatenated_in_order(tmp_path):
    a1 = _w(tmp_path, "a1", "1\n")
    a2 = _w(tmp_path, "a2", "2\n")
    out = m.rg2_patch_from_changes(H, [_entry("p1", None, a1, False), _entry("p2", None, a2, False)])
    assert out.index("diff --git a/p1") < out.index("diff --git a/p2")
    assert out.count("diff --git") == 2


def test_leading_slashes_stripped(tmp_path):
    a = _w(tmp_path, "a", "x\n")
    out = m.rg2_patch_from_changes(H, [_entry("//abs/p", None, a, False)])
    assert "diff --git a/abs/p b/abs/p" in out


def test_malformed_values_raise_or_skip(tmp_path):
    with pytest.raises(AttributeError):
        m.rg2_patch_from_changes(H, ["notadict"])
    with pytest.raises(AttributeError):
        m.rg2_patch_from_changes(H, [None])
    with pytest.raises(TypeError):
        m.rg2_patch_from_changes(H, 5)
    # non-str path coerced via str()
    a = _w(tmp_path, "a", "x\n")
    out = m.rg2_patch_from_changes(H, [{"path": 123, "after_path": a}])
    assert "diff --git a/123 b/123" in out and "/dev/null" in out


def test_unreadable_path_types_treated_empty():
    out = m.rg2_patch_from_changes(H, [{"path": "p", "before_path": 12345678, "after_path": "/nonexistent/zz"}])
    assert out == ""


def test_harness_unused():
    assert m.rg2_patch_from_changes(None, None) == ""


def test_wrapper_forwards_harness_and_files(monkeypatch):
    calls = []

    def fake(h, files):
        calls.append((h, files))
        return "SENTINEL"

    monkeypatch.setattr(g, "_rg2_patch_from_changes_core", fake)
    files = [{"path": "x"}]
    assert g._rg2_patch_from_changes(files) == "SENTINEL"
    assert calls == [(g, files)]


@pytest.mark.parametrize("ret", [None, {"a": 1}, "s"])
def test_wrapper_passes_through_result_shapes(monkeypatch, ret):
    monkeypatch.setattr(g, "_rg2_patch_from_changes_core", lambda h, f: ret)
    assert g._rg2_patch_from_changes(None) is ret


def test_wrapper_real_end_to_end(tmp_path):
    a = _w(tmp_path, "a", "z\n")
    out = g._rg2_patch_from_changes([_entry("q", None, a, False)])
    assert "diff --git a/q b/q" in out
