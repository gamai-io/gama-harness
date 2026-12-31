"""Offline characterization tests for gama_code_search and its wrapper."""
import os
import types

import gama_code_search as m
import gama_harness as g


def _ns(idx, calls=None):
    def build(proj, force=False):
        if calls is not None:
            calls.append((proj, force))
        if isinstance(idx, BaseException):
            raise idx
        return idx
    return types.SimpleNamespace(_code_index_build=build, os=os)


def _idx(symbols=None, files=None):
    return {"ok": True, "root": "/r", "counts": {"n": 1},
            "symbols": symbols or [], "files": files or []}


def test_no_query_variants():
    h = _ns(_idx())
    for a in (None, {}, {"query": "  "}, {"query": None}):
        assert m.code_search(h, a) == {"ok": False, "err": "no query"}


def test_string_args_error():
    # str has no .get -> caught by outer handler
    r = m.code_search(_ns(_idx()), "foo")
    assert r["ok"] is False and r["err"].startswith("code_search:")


def test_project_default_cwd_and_rebuild():
    calls = []
    m.code_search(_ns(_idx(), calls), {"query": "x"})
    m.code_search(_ns(_idx(), calls), {"query": "x", "project": " /p ", "rebuild": 1})
    assert calls == [(os.getcwd(), False), ("/p", True)]


def test_index_failure_returned_as_is():
    bad = {"ok": False, "err": "boom"}
    assert m.code_search(_ns(bad), {"query": "x"}) is bad
    assert m.code_search(_ns({}), {"query": "x"}) == {}


def test_index_exception():
    r = m.code_search(_ns(RuntimeError("bad" * 100)), {"query": "x"})
    assert r["ok"] is False
    assert r["err"].startswith("code_search: bad")
    assert len(r["err"]) == len("code_search: ") + 200


def test_empty_index():
    r = m.code_search(_ns(_idx()), {"query": "x"})
    assert r == {"ok": True, "count": 0, "total_matches": 0, "root": "/r",
                 "counts": {"n": 1}, "results": []}


def test_none_symbols_and_files():
    h = _ns({"ok": True, "symbols": None, "files": None})
    r = m.code_search(h, {"query": "x"})
    assert r["count"] == 0 and r["root"] is None and r["counts"] is None


def test_ranking_exact_prefix_substring():
    syms = [
        {"name": "my_foo", "file": "a.py", "line": 1},
        {"name": "foobar", "file": "a.py", "line": 2},
        {"name": "FOO", "file": "a.py", "line": 3},
        {"name": "zzz", "file": "a.py", "line": 4},
        {"name": None, "file": "a.py", "line": 5},
    ]
    r = m.code_search(_ns(_idx(syms)), {"query": "Foo"})
    assert [(x["name"], x["score"]) for x in r["results"]] == [
        ("FOO", 100), ("foobar", 80), ("my_foo", 60)]
    assert r["total_matches"] == 3
    assert "score" not in syms[0]  # input not mutated


def test_tiebreak_by_file_then_line():
    syms = [
        {"name": "f", "file": "b.py", "line": 1},
        {"name": "f", "file": "a.py", "line": 9},
        {"name": "f", "file": "a.py", "line": 2},
        {"name": "f", "file": "a.py"},
    ]
    r = m.code_search(_ns(_idx(syms)), {"query": "f"})
    assert [(x["file"], x.get("line")) for x in r["results"]] == [
        ("a.py", None), ("a.py", 2), ("a.py", 9), ("b.py", 1)]


def test_file_matches_shape_and_rank():
    files = [{"path": "src/Foo/util.py"}, {"path": "other.py"}, {"path": None}]
    syms = [{"name": "foo", "file": "x.py", "line": 1}]
    r = m.code_search(_ns(_idx(syms, files)), {"query": "FOO"})
    assert r["results"][0]["score"] == 100
    assert r["results"][1] == {"name": "util.py", "file": "src/Foo/util.py",
                               "line": 1, "kind": "file", "score": 40}
    assert r["count"] == 2


def test_files_skipped_when_symbols_fill_limit():
    syms = [{"name": "foo%d" % i, "file": "a.py", "line": i} for i in range(3)]
    files = [{"path": "foo.py"}]
    r = m.code_search(_ns(_idx(syms, files)), {"query": "foo", "limit": 3})
    assert r["total_matches"] == 3
    assert all(x.get("kind") != "file" for x in r["results"])


def test_limit_variants_and_truncation():
    syms = [{"name": "a%d" % i, "file": "f", "line": i} for i in range(60)]
    h = _ns(_idx(syms))
    assert m.code_search(h, {"query": "a"})["count"] == 12
    assert m.code_search(h, {"query": "a", "limit": 0})["count"] == 12
    assert m.code_search(h, {"query": "a", "limit": "x"})["count"] == 12
    assert m.code_search(h, {"query": "a", "limit": -5})["count"] == 1
    assert m.code_search(h, {"query": "a", "limit": 500})["count"] == 50
    r = m.code_search(h, {"query": "a", "limit": "5"})
    assert r["count"] == 5 and r["total_matches"] == 60


def test_no_dedup_of_duplicates():
    syms = [{"name": "f", "file": "a", "line": 1}] * 2
    r = m.code_search(_ns(_idx(syms)), {"query": "f"})
    assert r["count"] == 2


def test_wrapper_forwarding(monkeypatch):
    seen = []

    def fake(harness, args):
        seen.append((harness, args))
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "_code_search_core", fake)
    a = {"query": "q"}
    assert g._code_search(a) == {"ok": True, "sentinel": 1}
    assert seen[0][0] is g and seen[0][1] is a
