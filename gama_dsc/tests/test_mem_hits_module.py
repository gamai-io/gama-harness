"""Offline characterization tests for gama_mem_hits.mem_hits and harness wrapper g._mem_hits."""
import os
import sys
import types

import pytest

import gama_mem_hits as mh
import gama_harness as g


class _Clock:
    def __init__(self, step=0.0):
        self.t = 0.0
        self.step = step

    def time(self):
        self.t += self.step
        return self.t


def _ns(files=None, root="/root", clock=None):
    calls = []

    def _mem_files(r):
        calls.append(r)
        return list(files or [])

    return types.SimpleNamespace(
        _mem_files=_mem_files, _mem_root=lambda: root, os=os,
        time=clock or _Clock(), calls=calls)


def _w(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_empty_and_whitespace_query(tmp_path):
    f = _w(tmp_path, "a.md", "hello\n")
    ns = _ns([f])
    assert mh.mem_hits(ns, "") == []
    assert mh.mem_hits(ns, "   ") == []
    assert mh.mem_hits(ns, None) == []
    assert ns.calls == []


def test_no_files():
    ns = _ns([], root="/R")
    assert mh.mem_hits(ns, "x") == []
    assert ns.calls == ["/R"]


def test_index_excluded_case_insensitive(tmp_path):
    a = _w(tmp_path, "INDEX.md", "foo\n")
    b = _w(tmp_path, "index.MD", "foo\n")
    c = _w(tmp_path, "n.md", "foo\n")
    r = mh.mem_hits(_ns([a, b, c]), "foo")
    assert [h["file"] for h in r] == ["n.md"]


def test_case_insensitive_and_shape(tmp_path):
    f = _w(tmp_path, "n.md", "one\n  Hello World  \n\nHELLO\n")
    r = mh.mem_hits(_ns([f]), "  hElLo ")
    assert r == [
        {"file": "n.md", "path": f, "line": 2, "text": "Hello World"},
        {"file": "n.md", "path": f, "line": 4, "text": "HELLO"},
    ]
    assert list(r[0].keys()) == ["file", "path", "line", "text"]


def test_dedupe_same_file_same_text(tmp_path):
    f = _w(tmp_path, "n.md", "foo\n foo \nfoo\n")
    r = mh.mem_hits(_ns([f]), "foo")
    assert len(r) == 1 and r[0]["line"] == 1


def test_dedupe_is_per_file(tmp_path):
    a = _w(tmp_path, "a.md", "foo\n")
    b = _w(tmp_path, "b.md", "foo\n")
    r = mh.mem_hits(_ns([a, b]), "foo")
    assert [h["file"] for h in r] == ["a.md", "b.md"]


def test_limit_default_custom_nonint(tmp_path):
    f = _w(tmp_path, "n.md", "".join("foo %d\n" % i for i in range(20)))
    ns = _ns([f])
    assert len(mh.mem_hits(ns, "foo")) == 8
    assert len(mh.mem_hits(ns, "foo", limit=3)) == 3
    assert len(mh.mem_hits(ns, "foo", limit="4")) == 4
    assert len(mh.mem_hits(ns, "foo", limit="abc")) == 8
    assert len(mh.mem_hits(ns, "foo", limit=None)) == 8
    assert len(mh.mem_hits(ns, "foo", limit=0)) == 1
    assert len(mh.mem_hits(ns, "foo", limit=-5)) == 1


def test_limit_spans_files_in_order(tmp_path):
    a = _w(tmp_path, "a.md", "foo 1\nfoo 2\n")
    b = _w(tmp_path, "b.md", "foo 3\n")
    r = mh.mem_hits(_ns([a, b]), "foo", limit=3)
    assert [h["text"] for h in r] == ["foo 1", "foo 2", "foo 3"]
    r = mh.mem_hits(_ns([a, b]), "foo", limit=2)
    assert [h["file"] for h in r] == ["a.md", "a.md"]


def test_missing_file_skipped(tmp_path):
    f = _w(tmp_path, "n.md", "foo\n")
    r = mh.mem_hits(_ns([str(tmp_path / "gone.md"), f]), "foo")
    assert [h["file"] for h in r] == ["n.md"]


def test_undecodable_bytes_ignored(tmp_path):
    p = tmp_path / "b.md"
    p.write_bytes(b"foo \xff\xfe bar\n")
    r = mh.mem_hits(_ns([str(p)]), "foo")
    assert len(r) == 1 and r[0]["text"].startswith("foo")


def test_noise_markers_filtered(tmp_path):
    lines = ["foo iz nase memorije", "foo iz naše memorije", "foo Q: x",
             "foo GAMA_EVAL", "foo eval_full", "foo golden_set", "foo eval_recheck",
             "foo ok"]
    f = _w(tmp_path, "n.md", "\n".join(lines) + "\n")
    r = mh.mem_hits(_ns([f]), "foo")
    assert [h["text"] for h in r] == ["foo ok"]
    assert r[0]["line"] == 8


def test_no_truncation_of_long_lines(tmp_path):
    long = "foo " + "x" * 5000
    f = _w(tmp_path, "n.md", long + "\n")
    r = mh.mem_hits(_ns([f]), "foo")
    assert r[0]["text"] == long


def test_budget_stops_scan(tmp_path, monkeypatch):
    a = _w(tmp_path, "a.md", "foo a\n")
    b = _w(tmp_path, "b.md", "foo b\n")
    monkeypatch.setenv("GAMA_MEM_GREP_BUDGET", "0.5")
    # t0 -> 1.0; first loop check -> 2.0 (elapsed 1.0 > 0.5) -> break
    assert mh.mem_hits(_ns([a, b], clock=_Clock(1.0)), "foo") == []
    assert len(mh.mem_hits(_ns([a, b]), "foo")) == 2


def test_budget_invalid_env_defaults(tmp_path, monkeypatch):
    a = _w(tmp_path, "a.md", "foo a\n")
    b = _w(tmp_path, "b.md", "foo b\n")
    monkeypatch.setenv("GAMA_MEM_GREP_BUDGET", "bad")
    assert len(mh.mem_hits(_ns([a]), "foo")) == 1
    # default 0.4: t0=0.3; check1 0.6 (0.3 ok); check2 0.9 (0.6 > 0.4) breaks
    r = mh.mem_hits(_ns([a, b], clock=_Clock(0.3)), "foo")
    assert [h["file"] for h in r] == ["a.md"]


def test_mem_files_error_returns_empty():
    def boom(r):
        raise RuntimeError("x")

    ns = types.SimpleNamespace(_mem_files=boom, _mem_root=lambda: "/", os=os, time=_Clock())
    assert mh.mem_hits(ns, "foo") == []


def test_missing_harness_attr_raises():
    ns = types.SimpleNamespace(_mem_files=lambda r: [], os=os, time=_Clock())
    with pytest.raises(AttributeError):
        mh.mem_hits(ns, "foo")


def test_wrapper_forwarding(monkeypatch):
    seen = {}

    def fake(h, q, limit=8):
        seen.update(h=h, q=q, limit=limit)
        return ["R"]

    monkeypatch.setattr(g, "_mem_hits_core", fake)
    assert g._mem_hits("abc", 5) == ["R"]
    assert seen == {"h": sys.modules[g.__name__], "q": "abc", "limit": 5}
    assert g._mem_hits("z") == ["R"]
    assert seen["limit"] == 8
