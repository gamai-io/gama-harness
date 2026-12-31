"""Offline characterization tests for gama_cc_py_files.cc_py_files and harness wrapper g._cc_py_files."""
import os
import re
import time
import types

import gama_cc_py_files as m
import gama_harness as g

WT = ("fs_write", "fs_edit", "write_file", "file_put", "multi_file_edit", "apply_patch", "write", "edit")


def _ns(**kw):
    return types.SimpleNamespace(
        _CC_WRITE_TOOLS=kw.pop("wt", WT),
        _artifacts_for=kw.pop("artifacts", lambda sid: []),
        _ct_list=kw.pop("ct", lambda limit=100: {"changes": []}),
        _last_file_for=kw.pop("last", lambda sid: None),
        _re=re,
        os=os,
    )


def _mk(p, content="x", mtime=None):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    if mtime is not None:
        os.utime(p, (mtime, mtime))
    return str(p)


def _rp(*paths):
    return [os.path.realpath(str(x)) for x in paths]


def test_empty_and_non_dict_trajectory():
    assert m.cc_py_files(_ns(), "s", {}) == []
    assert m.cc_py_files(_ns(), "s", {"trajectory": None}) == []
    assert m.cc_py_files(_ns(), "s", {"trajectory": ["x", 3, None, ["write"]]}) == []


def test_non_write_tool_ignored(tmp_path):
    f = _mk(tmp_path / "a.py")
    out = {"trajectory": [{"tool": "read", "file": f, "path": f}]}
    assert m.cc_py_files(_ns(), "s", out) == []


def test_write_tool_field_extraction_and_py_filter(tmp_path):
    a = _mk(tmp_path / "a.py", mtime=1000)
    b = _mk(tmp_path / "b.PY", mtime=1001)
    c = _mk(tmp_path / "c.txt")
    d = _mk(tmp_path / "d.py", mtime=1002)
    e = _mk(tmp_path / "e.py", mtime=1003)
    f = _mk(tmp_path / "f.py", mtime=1004)
    h = _mk(tmp_path / "h.py", mtime=1005)
    out = {"trajectory": [
        {"tool": "fs_write", "file": a, "path": c, "result": {"file": b, "path": d, "local": e},
         "args": {"path": f, "file": h}},
    ]}
    assert m.cc_py_files(_ns(), "s", out) == _rp(a, b, d, e, f, h)


def test_args_files_list(tmp_path):
    a = _mk(tmp_path / "a.py", mtime=10)
    b = _mk(tmp_path / "b.py", mtime=20)
    out = {"trajectory": [{"tool": "multi_file_edit", "args": {"files": [
        {"path": b}, {"path": str(tmp_path / "n.txt")}, "junk", {"path": 5}, {"path": a}]}}]}
    assert m.cc_py_files(_ns(), "s", out) == _rp(a, b)


def test_bad_args_result_shapes_tolerated(tmp_path):
    a = _mk(tmp_path / "a.py")
    out = {"trajectory": [
        {"tool": "write", "args": "str", "result": "str", "file": a},
        {"tool": "write", "args": {"files": None}, "result": None},
        {"tool": None},
    ]}
    assert m.cc_py_files(_ns(), "s", out) == _rp(a)


def test_nonexistent_dropped_and_dedupe_realpath(tmp_path):
    a = _mk(tmp_path / "a.py")
    link = tmp_path / "link.py"
    link.symlink_to(a)
    out = {"trajectory": [
        {"tool": "write", "file": a}, {"tool": "edit", "path": str(link)},
        {"tool": "write", "file": str(tmp_path / "missing.py")},
    ]}
    assert m.cc_py_files(_ns(), "s", out) == _rp(a)


def test_sorted_by_mtime(tmp_path):
    a = _mk(tmp_path / "a.py", mtime=3000)
    b = _mk(tmp_path / "b.py", mtime=1000)
    out = {"trajectory": [{"tool": "write", "file": a}, {"tool": "write", "file": b}]}
    assert m.cc_py_files(_ns(), "s", out) == _rp(b, a)


def test_shell_redirect_hard(tmp_path):
    r = _mk(tmp_path / "rel.py", mtime=5)
    o = _mk(tmp_path / "other.py", mtime=6)
    _mk(tmp_path / "ignored.py")
    out = {"cwd": str(tmp_path), "trajectory": [
        {"tool": "bash", "args": {"cmd": "echo hi > rel.py"}, "result": {}},
        {"tool": "run", "args": {"command": "cat x | tee -a /nonexistent_dir/abs.py"}},
        {"tool": "shell", "args": {"cmd": "echo a >> other.py", "cwd": str(tmp_path)}},
        {"tool": "read", "args": {"cmd": "echo > ignored.py", "cwd": str(tmp_path)}},
    ]}
    assert m.cc_py_files(_ns(), "s", out) == _rp(r, o)


def test_shell_abs_path_and_args_cwd_priority(tmp_path):
    a = _mk(tmp_path / "abs.py", mtime=2)
    w = _mk(tmp_path / "w.py", mtime=1)
    out = {"cwd": "/other", "trajectory": [
        {"tool": "gamashell", "args": {"cmd": "echo x > " + a}},
        {"tool": "exec", "args": {"cmd": "echo x > w.py", "cwd": str(tmp_path)}},
    ]}
    assert m.cc_py_files(_ns(), "s", out) == _rp(w, a)


def test_hard_wins_over_soft(tmp_path):
    h = _mk(tmp_path / "hard.py")
    s = _mk(tmp_path / "soft.py")
    ns = _ns(last=lambda sid: s, artifacts=lambda sid: [{"path": s}])
    assert m.cc_py_files(ns, "s", {"trajectory": [{"tool": "write", "file": h}]}) == _rp(h)


def test_soft_sources_ct_artifacts_last(tmp_path):
    a = _mk(tmp_path / "a.py", mtime=100)
    b = _mk(tmp_path / "b.py", mtime=200)
    c = _mk(tmp_path / "c.py", mtime=300)
    d = _mk(tmp_path / "d.txt")
    calls = []

    def ct(limit=100):
        calls.append(limit)
        return {"changes": [{"sid": "s", "files": [a, d]}, {"sid": "other", "files": [c]}]}

    ns = _ns(ct=ct, artifacts=lambda sid: [{"path": b}, {"path": d}, {"nopath": 1}], last=lambda sid: c)
    assert m.cc_py_files(ns, "s", {}) == _rp(a, b, c)
    assert calls == [100]


def test_ct_sid_none_matches_empty(tmp_path):
    a = _mk(tmp_path / "a.py")
    ns = _ns(ct=lambda limit=100: {"changes": [{"files": [a]}]})
    assert m.cc_py_files(ns, None, {}) == _rp(a)


def test_since_filter_soft_only(tmp_path):
    now = time.time()
    old = _mk(tmp_path / "old.py", mtime=now - 100)
    edge = _mk(tmp_path / "edge.py", mtime=now - 1)
    new = _mk(tmp_path / "new.py", mtime=now)
    ns = _ns(artifacts=lambda sid: [{"path": p} for p in (old, edge, new)])
    assert m.cc_py_files(ns, "s", {}, since=now) == _rp(edge, new)
    assert m.cc_py_files(ns, "s", {}, since=None) == _rp(old, edge, new)
    out = {"trajectory": [{"tool": "write", "file": old}]}
    assert m.cc_py_files(ns, "s", out, since=now) == _rp(old)


def test_since_invalid_is_ignored(tmp_path):
    a = _mk(tmp_path / "a.py", mtime=1)
    ns = _ns(last=lambda sid: a)
    assert m.cc_py_files(ns, "s", {}, since="bad") == _rp(a)


def test_errors_in_sources_swallowed(tmp_path):
    a = _mk(tmp_path / "a.py")

    def boom(*args, **kw):
        raise RuntimeError("x")

    ns = _ns(ct=boom, artifacts=boom, last=lambda sid: a)
    assert m.cc_py_files(ns, "s", {}) == _rp(a)
    assert m.cc_py_files(_ns(ct=lambda limit=100: {"changes": None}, last=lambda sid: 5), "s", {}) == []


def test_last_file_non_py_or_non_str(tmp_path):
    t = _mk(tmp_path / "a.txt")
    assert m.cc_py_files(_ns(last=lambda sid: t), "s", {}) == []
    assert m.cc_py_files(_ns(last=lambda sid: None), "s", {}) == []


def test_custom_write_tools(tmp_path):
    a = _mk(tmp_path / "a.py")
    out = {"trajectory": [{"tool": "mytool", "file": a}]}
    assert m.cc_py_files(_ns(), "s", out) == []
    assert m.cc_py_files(_ns(wt=("mytool",)), "s", out) == _rp(a)


def test_wrapper_default_and_keyword_since(monkeypatch):
    calls = []

    def fake(harness, sid, out, since=None):
        calls.append((harness, sid, out, since))
        return ["r"]

    monkeypatch.setattr(g, "_cc_py_files_core", fake)
    assert g._cc_py_files("s", {"a": 1}) == ["r"]
    assert g._cc_py_files("s2", {}, 5.0) == ["r"]
    assert g._cc_py_files("s3", {}, since=7) == ["r"]
    assert calls[0][0] is g and calls[0][1:] == ("s", {"a": 1}, None)
    assert calls[1][1:] == ("s2", {}, 5.0)
    assert calls[2][3] == 7


def test_wrapper_live_harness(tmp_path, monkeypatch):
    a = _mk(tmp_path / "live.py")
    monkeypatch.setattr(g, "_last_file_for", lambda sid: None)
    monkeypatch.setattr(g, "_artifacts_for", lambda sid: [])
    monkeypatch.setattr(g, "_ct_list", lambda limit=100: {"changes": []})
    out = {"trajectory": [{"tool": "fs_write", "args": {"path": a}}]}
    assert g._cc_py_files("s", out) == _rp(a)
