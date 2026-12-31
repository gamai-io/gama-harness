"""Offline characterization tests for gama_try_fast_file_edit and its wrapper."""

import inspect
import os
import re
import types

import pytest

import gama_try_fast_file_edit as M

_UNSET = object()


def make_h(workdir, *, fs_ok=None, exec_result=_UNSET, exec_raises=None,
           perform_edit=True, os_proxy=None):
    calls = {"fs": [], "exec": [], "logs": []}
    root = os.path.abspath(str(workdir))

    def gate(path, create=False):
        calls["fs"].append((path, create))
        path = str(path)
        if fs_ok is not None:
            return fs_ok(path, create)
        if os.path.isabs(path):
            return path if path.startswith(root + os.sep) or path == root else None
        return os.path.join(root, path)

    def run(name, args):
        calls["exec"].append((name, args))
        if exec_raises is not None:
            raise exec_raises
        if exec_result is not _UNSET:
            return exec_result
        if perform_edit:
            with open(args["path"], "r", encoding="utf-8", errors="replace") as old:
                content = old.read()
            with open(args["path"], "w", encoding="utf-8") as f:
                f.write(content.replace(args["old"], args["new"]))
        return {"ok": True}

    h = types.SimpleNamespace(
        WORKDIR=root,
        _fs_ok=gate,
        _re=re,
        exec_tool=run,
        log=calls["logs"].append,
        os=os if os_proxy is None else os_proxy,
        calls=calls,
    )
    return h


def test_intent_regex_verbs_negative_and_unicode(tmp_path):
    for verb in ("zamijeni", "zameni", "promijeni", "replace"):
        p = tmp_path / (verb + ".txt")
        p.write_text("stari tekst č ć →\n", encoding="utf-8")
        h = make_h(tmp_path)
        result = M.try_fast_file_edit(
            h, 'u fajlu %s %s "tekst č ć →" sa "novi tekst ž"' % (p, verb))
        assert result["ok"] is True
        assert p.read_text(encoding="utf-8") == "stari tekst novi tekst ž\n"

    p = tmp_path / "negative.txt"
    p.write_text("old", encoding="utf-8")
    h = make_h(tmp_path)
    for text in (
        "edit file %s old to new" % p,
        "u fajlu %s dodaj old sa new" % p,
        "u fajlu %s promijeni old with new" % p,
        "u fajlu %s zamijeni old sa new" % (tmp_path / "missing.txt"),
    ):
        assert M.try_fast_file_edit(h, text) is None
    assert p.read_text(encoding="utf-8") == "old"
    assert h.calls["exec"] == []


@pytest.mark.parametrize("path_text", ["relative.txt", "'relative.txt'", '"relative.txt"'])
def test_relative_and_quoted_paths_are_joined_to_workdir(tmp_path, path_text):
    (tmp_path / "relative.txt").write_text("before", encoding="utf-8")
    h = make_h(tmp_path)
    result = M.try_fast_file_edit(h, "u fajlu %s zamijeni before sa after" % path_text)
    assert result["ok"] is True
    assert (tmp_path / "relative.txt").read_text(encoding="utf-8") == "after"
    assert h.calls["fs"] == [(path_text.strip("`\"'"), False)]
    assert h.calls["exec"][0][1]["path"] == str(tmp_path / "relative.txt")


def test_absolute_and_quoted_absolute_path_extraction(tmp_path):
    p = tmp_path / "absolute.txt"
    p.write_text("one", encoding="utf-8")
    h = make_h(tmp_path)
    result = M.try_fast_file_edit(h, 'u fajlu "%s" zamijeni one sa two' % p)
    assert result["ok"] is True
    assert p.read_text(encoding="utf-8") == "two"
    assert h.calls["fs"] == [(str(p), False)]

    spaced = tmp_path / "name with spaces.txt"
    spaced.write_text("one", encoding="utf-8")
    # The path token is \S+, so a quoted path containing whitespace is not accepted.
    assert M.try_fast_file_edit(
        make_h(tmp_path), 'u fajlu "%s" zamijeni one sa two' % spaced) is None


def test_prefix_cleanup_and_replacement_count(tmp_path):
    p = tmp_path / "prefix.txt"
    p.write_text("alpha beta alpha", encoding="utf-8")
    h = make_h(tmp_path)
    result = M.try_fast_file_edit(h, "u fajlu %s zamijeni tekst: alpha sa omega" % p)
    assert result["ok"] is True and result["verified"] is True
    assert result["trajectory"] == [{
        "tool": "fs_edit",
        "args": {"path": str(p), "old": "alpha", "new": "omega"},
        "ok": True,
    }]
    assert "Zamijenjeno:** 2" in result["say"]
    assert "alpha" in result["say"] and "omega" in result["say"]
    assert "Nova veličina:** 16 B" in result["say"]
    assert h.calls["logs"] == ["FILE_EDIT_FAST_V1 %s zamjena=2 ok=True" % p]


@pytest.mark.parametrize("gate_result", [False, None, ""])
def test_fs_ok_gate_rejects_without_exec(tmp_path, gate_result):
    p = tmp_path / "blocked.txt"
    p.write_text("old", encoding="utf-8")
    h = make_h(tmp_path, fs_ok=lambda path, create=False: gate_result)
    assert M.try_fast_file_edit(h, "u fajlu %s zamijeni old sa new" % p) is None
    assert p.read_text(encoding="utf-8") == "old"
    assert h.calls["exec"] == []


def test_fs_ok_exception_is_logged_and_returns_none(tmp_path):
    p = tmp_path / "fs-error.txt"
    p.write_text("old", encoding="utf-8")

    def boom(path, create=False):
        raise RuntimeError("fs gate exploded")

    h = make_h(tmp_path, fs_ok=boom)
    assert M.try_fast_file_edit(h, "u fajlu %s zamijeni old sa new" % p) is None
    assert h.calls["logs"] == ["FILE_EDIT_FAST_V1 greska: fs gate exploded"]


@pytest.mark.parametrize("tool_result", [
    {"ok": False, "err": "denied"},
    {"ok": 0, "err": "zero"},
    None,
])
def test_exec_tool_failure_dict_and_none_shapes(tmp_path, tool_result):
    p = tmp_path / "result.txt"
    p.write_text("old", encoding="utf-8")
    h = make_h(tmp_path, exec_result=tool_result)
    result = M.try_fast_file_edit(h, "u fajlu %s zamijeni old sa new" % p)
    error_text = tool_result.get("err") or tool_result if isinstance(tool_result, dict) else tool_result
    assert result == {
        "ok": False, "engine": "file_io", "fastpath": "file_edit", "steps": 1,
        "say": "Izmjena je odbijena: %s" % error_text,
        "trajectory": [{"tool": "fs_edit", "args": {"path": str(p)}, "ok": False}],
    }
    assert p.read_text(encoding="utf-8") == "old"


def test_exec_tool_non_dict_truthy_shape_is_outer_none(tmp_path):
    p = tmp_path / "bad-shape.txt"
    p.write_text("old", encoding="utf-8")
    h = make_h(tmp_path, exec_result="bad-shape")
    assert M.try_fast_file_edit(h, "u fajlu %s zamijeni old sa new" % p) is None
    assert h.calls["logs"] == ["FILE_EDIT_FAST_V1 greska: 'str' object has no attribute 'get'"]


def test_exec_tool_exception_is_converted_to_failure_result(tmp_path):
    p = tmp_path / "tool-error.txt"
    p.write_text("old", encoding="utf-8")
    h = make_h(tmp_path, exec_raises=RuntimeError("tool exploded"))
    result = M.try_fast_file_edit(h, "u fajlu %s zamijeni old sa new" % p)
    assert result["ok"] is False
    assert result["say"] == "Izmjena je odbijena: tool exploded"
    assert result["trajectory"] == [{"tool": "fs_edit", "args": {"path": str(p)}, "ok": False}]


def test_missing_old_text_returns_none_and_logs(tmp_path):
    p = tmp_path / "missing-old.txt"
    p.write_text("present", encoding="utf-8")
    h = make_h(tmp_path)
    assert M.try_fast_file_edit(h, "u fajlu %s zamijeni absent sa new" % p) is None
    assert h.calls["exec"] == []
    assert h.calls["logs"] == ["FILE_EDIT_FILLER_V1: 'absent' nije nadjeno u %s -> agent loop" % p]


def test_oversize_file_and_short_or_long_intent_return_none(tmp_path):
    p = tmp_path / "large.txt"
    p.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    h = make_h(tmp_path)
    assert M.try_fast_file_edit(h, "u fajlu %s zamijeni x sa y" % p) is None
    assert M.try_fast_file_edit(h, "kratko") is None
    assert M.try_fast_file_edit(h, "u fajlu %s zamijeni x sa y" % p + "!" * 300) is None
    assert h.calls["exec"] == []


def test_outer_os_proxy_error_is_logged(tmp_path):
    p = tmp_path / "proxy-error.txt"
    p.write_text("old", encoding="utf-8")
    path_proxy = types.SimpleNamespace(isfile=os.path.isfile, getsize=lambda path: 1 / 0)
    h = make_h(tmp_path, os_proxy=types.SimpleNamespace(path=path_proxy))
    assert M.try_fast_file_edit(h, "u fajlu %s zamijeni old sa new" % p) is None
    assert h.calls["logs"] == ["FILE_EDIT_FAST_V1 greska: division by zero"]


def test_harness_wrapper_forwards(monkeypatch):
    import gama_harness as harness

    if (harness.__name__ != "gama_harness" or
            harness.try_fast_file_edit.__module__ != "gama_harness" or
            "try_fast_file_edit_core" not in inspect.getsource(harness.try_fast_file_edit)):
        pytest.skip("external-profile fastpath overrides the harness wrapper")
    seen = []

    def fake(core_harness, text):
        seen.append((core_harness, text))
        return {"ok": "forwarded"}

    monkeypatch.setattr(harness, "try_fast_file_edit_core", fake)
    text = "u fajlu /tmp/x.txt zamijeni a sa b"
    assert harness.try_fast_file_edit(text) == {"ok": "forwarded"}
    assert seen == [(harness, text)]
