"""Characterization tests for extracted gama_files_search.files_search + harness wrapper."""
import os
import re
import sys
import time
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_files_search import files_search  # noqa: E402


def _w(p, data="x", mtime=None):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data)
    if mtime is not None:
        os.utime(str(p), (mtime, mtime))
    return p


@pytest.fixture
def make(tmp_path):
    def _make(**kw):
        ns = dict(
            WORKDIR=str(tmp_path),
            _FILES_RUNTIME_RE=re.compile(r"\.(pyc|log)$|^\.DS_Store$"),
            _FILES_SEARCH_BUDGET_S=10.0,
            _FILES_SEARCH_IGNORE=frozenset((".git", "node_modules")),
            _FILES_SEARCH_MAX=200,
            _FILES_SEARCH_SCAN_MAX=10000,
            _files_workspace_root=lambda: str(tmp_path / "ws"),
            _product_desktop=lambda: False,
            os=os,
            time=time,
        )
        ns.update(kw)
        return types.SimpleNamespace(**ns)
    return _make


def _paths(r):
    return [f["path"] for f in r["files"]]


# ---- roots ----
def test_uses_workdir_when_not_desktop(make, tmp_path):
    _w(tmp_path / "a.txt")
    _w(tmp_path / "ws" / "b.txt")
    r = files_search(make())
    assert "a.txt" in _paths(r)


def test_uses_workspace_root_when_desktop(make, tmp_path):
    _w(tmp_path / "a.txt")
    _w(tmp_path / "ws" / "b.txt")
    r = files_search(make(_product_desktop=lambda: True))
    assert _paths(r) == ["b.txt"]


# ---- shapes / empty ----
def test_result_shape_and_item_keys(make, tmp_path):
    _w(tmp_path / "a.txt", "hello")
    r = files_search(make())
    assert set(r) == {"ok", "q", "count", "returned", "scanned", "files"}
    assert r["ok"] is True and r["q"] == "" and r["count"] == 1
    assert r["returned"] == 1 and r["scanned"] == 1
    assert set(r["files"][0]) == {"path", "size", "mtime"}
    assert r["files"][0]["size"] == 5


def test_empty_dir(make, tmp_path):
    r = files_search(make())
    assert r == {"ok": True, "q": "", "count": 0, "returned": 0, "scanned": 0, "files": []}


def test_missing_root(make, tmp_path):
    r = files_search(make(WORKDIR=str(tmp_path / "nope")))
    assert r["count"] == 0 and r["files"] == []


# ---- query ----
def test_query_case_insensitive_and_stripped(make, tmp_path):
    _w(tmp_path / "Report.TXT")
    _w(tmp_path / "other.md")
    r = files_search(make(), q="  REPORT ")
    assert r["q"] == "report" and _paths(r) == ["Report.TXT"]


def test_query_none_is_empty(make, tmp_path):
    _w(tmp_path / "a.txt")
    assert files_search(make(), q=None)["q"] == ""


def test_query_matches_relative_path(make, tmp_path):
    _w(tmp_path / "docs" / "x.txt")
    _w(tmp_path / "src" / "y.txt")
    r = files_search(make(), q="docs/")
    assert _paths(r) == ["docs/x.txt"]


def test_query_ranking_exact_prefix_contains_path(make, tmp_path):
    _w(tmp_path / "abc", mtime=1000)
    _w(tmp_path / "abcd.txt", mtime=2000)
    _w(tmp_path / "xabc.txt", mtime=3000)
    _w(tmp_path / "abc_dir" / "zzz.txt", mtime=4000)
    r = files_search(make(), q="abc")
    assert _paths(r) == ["abc", "abcd.txt", "xabc.txt", "abc_dir/zzz.txt"]


def test_same_score_sorted_by_mtime_desc_then_path(make, tmp_path):
    _w(tmp_path / "b.txt", mtime=500)
    _w(tmp_path / "a.txt", mtime=500)
    _w(tmp_path / "c.txt", mtime=900)
    r = files_search(make())
    assert _paths(r) == ["c.txt", "a.txt", "b.txt"]
    assert r["files"][0]["mtime"] == 900


def test_no_match(make, tmp_path):
    _w(tmp_path / "a.txt")
    r = files_search(make(), q="zzz")
    assert r["count"] == 0 and r["scanned"] == 1


# ---- limit ----
def test_limit_truncates_count_stays(make, tmp_path):
    for i in range(5):
        _w(tmp_path / ("f%d.txt" % i), mtime=100 + i)
    r = files_search(make(), limit=2)
    assert r["count"] == 5 and r["returned"] == 2 and len(r["files"]) == 2


@pytest.mark.parametrize("lim,expected", [(0, 3), (None, 3), ("bad", 3), (-5, 1), ("2", 2), (999, 3)])
def test_limit_clamp_and_defaults(make, tmp_path, lim, expected):
    for i in range(3):
        _w(tmp_path / ("f%d.txt" % i))
    r = files_search(make(), limit=lim)
    assert r["returned"] == expected


def test_limit_clamped_to_max(make, tmp_path):
    for i in range(5):
        _w(tmp_path / ("f%d.txt" % i))
    r = files_search(make(_FILES_SEARCH_MAX=3), limit=100)
    assert r["returned"] == 3 and r["count"] == 5


def test_default_limit_50(make, tmp_path):
    for i in range(60):
        _w(tmp_path / ("f%02d.txt" % i))
    r = files_search(make())
    assert r["returned"] == 50 and r["count"] == 60


# ---- ignore / runtime ----
def test_ignored_dirs_skipped(make, tmp_path):
    _w(tmp_path / ".git" / "config")
    _w(tmp_path / "node_modules" / "m" / "i.js")
    _w(tmp_path / "keep" / "k.txt")
    r = files_search(make())
    assert _paths(r) == ["keep/k.txt"]


def test_ignore_matches_dir_name_only_not_files(make, tmp_path):
    _w(tmp_path / "node_modules")
    assert _paths(files_search(make())) == ["node_modules"]


def test_runtime_regex_filters_but_counts_scanned(make, tmp_path):
    _w(tmp_path / "a.pyc")
    _w(tmp_path / "b.log")
    _w(tmp_path / "c.txt")
    r = files_search(make())
    assert _paths(r) == ["c.txt"] and r["scanned"] == 3


# ---- scan max / budget ----
def test_scan_max_stops(make, tmp_path):
    for i in range(10):
        _w(tmp_path / ("f%d.txt" % i))
    r = files_search(make(_FILES_SEARCH_SCAN_MAX=4))
    assert r["scanned"] == 4 and r["count"] == 4


def test_budget_expired_scans_nothing(make, tmp_path):
    _w(tmp_path / "a.txt")
    r = files_search(make(_FILES_SEARCH_BUDGET_S=-1))
    assert r["scanned"] == 0 and r["files"] == []


def test_time_exhaustion_mid_scan(make, tmp_path):
    for i in range(6):
        _w(tmp_path / ("f%d.txt" % i))
    state = {"n": 0}

    class FakeTime:
        @staticmethod
        def monotonic():
            state["n"] += 1
            return 0.0 if state["n"] <= 4 else 1000.0

    r = files_search(make(time=FakeTime, _FILES_SEARCH_BUDGET_S=5))
    assert 0 < r["scanned"] < 6


# ---- deep dirs / errors ----
def test_deep_directories(make, tmp_path):
    _w(tmp_path / "a" / "b" / "c" / "d" / "deep.txt")
    r = files_search(make(), q="deep")
    assert _paths(r) == ["a/b/c/d/deep.txt"]


def test_scandir_error_skipped(make, tmp_path):
    _w(tmp_path / "ok" / "a.txt")
    _w(tmp_path / "bad" / "b.txt")
    real = os.scandir
    bad = str(tmp_path / "bad")

    def fake(d):
        if str(d) == bad:
            raise PermissionError("no")
        return real(d)

    fos = types.SimpleNamespace(**{k: getattr(os, k) for k in dir(os) if not k.startswith("__")})
    fos.scandir = fake
    r = files_search(make(os=fos))
    assert _paths(r) == ["ok/a.txt"]


def test_symlinks_not_followed(make, tmp_path):
    out = tmp_path / "outside"
    _w(out / "secret.txt")
    root = tmp_path / "r"
    root.mkdir()
    _w(root / "real.txt")
    os.symlink(str(out), str(root / "linkdir"))
    os.symlink(str(out / "secret.txt"), str(root / "linkfile"))
    r = files_search(make(WORKDIR=str(root)))
    assert _paths(r) == ["real.txt"]


# ---- wrapper ----
def test_wrapper_forwards(monkeypatch):
    try:
        import gama_harness as gh
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness not importable: %r" % (e,))
    calls = []

    def fake(h, q="", limit=50):
        calls.append((h, q, limit))
        return {"ok": True}

    monkeypatch.setattr(gh, "_files_search_core", fake)
    assert gh._files_search() == {"ok": True}
    assert gh._files_search("abc", 7) == {"ok": True}
    assert gh._files_search(q="z", limit=3) == {"ok": True}
    mod = sys.modules[gh.__name__]
    assert calls == [(mod, "", 50), (mod, "abc", 7), (mod, "z", 3)]
