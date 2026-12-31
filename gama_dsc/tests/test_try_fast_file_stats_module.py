"""Offline characterization tests for gama_try_fast_file_stats.try_fast_file_stats and the harness wrapper."""
import os
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_file_stats import try_fast_file_stats  # noqa: E402


class FakeTime:
    def __init__(self, now=1000.0):
        self.now = now

    def time(self):
        return self.now


def make_h(os_mod=os, cache=None, clock=None):
    logs = []
    h = types.SimpleNamespace(
        _FILE_STATS_CACHE={} if cache is None else cache,
        _re=re,
        log=lambda msg, level="info": logs.append((msg, level)),
        os=os_mod,
        time=clock or FakeTime(),
    )
    h.logs = logs
    return h


def mk(tmp_path, files):
    for rel, content in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content)


def q(word, base, ext=".py"):
    return "nadji %s fajl %s u %s" % (word, ext, base)


# ---------- early rejection ----------

def test_non_str_is_stringified_and_rejected():
    h = make_h()
    assert try_fast_file_stats(h, 12345) is None
    assert try_fast_file_stats(h, None) is None
    assert try_fast_file_stats(h, ["najveci"]) is None  # no file word / no dir


def test_long_text_rejected(tmp_path):
    h = make_h()
    t = q("najveci", tmp_path) + " " + "x" * 400
    assert len(t) > 400
    assert try_fast_file_stats(h, t) is None


def test_no_keyword_or_no_filetoken(tmp_path):
    h = make_h()
    assert try_fast_file_stats(h, "fajl .py u %s" % tmp_path) is None
    assert try_fast_file_stats(h, "najveci .py u %s" % tmp_path) is None


def test_no_dir_or_nonexistent_dir():
    h = make_h()
    assert try_fast_file_stats(h, "najveci fajl .py") is None
    assert try_fast_file_stats(h, "najveci fajl .py u /nonexistent_dir_xyz_123") is None


def test_root_rejected():
    h = make_h()
    assert try_fast_file_stats(h, "najveci fajl u /") is None
    assert h._FILE_STATS_CACHE == {}


@pytest.mark.parametrize("kw", ["najveci", "najveći", "najveca", "najveća", "najvecih"])
def test_max_keywords(tmp_path, kw):
    mk(tmp_path, {"a.py": b"1\n", "b.py": b"1\n2\n3\n"})
    r = try_fast_file_stats(make_h(), q(kw, tmp_path))
    assert r["best"]["path"] == str(tmp_path / "b.py")
    assert "Najveci .py fajl" in r["say"]


@pytest.mark.parametrize("kw", ["najmanji", "najmanja", "najmanjih"])
def test_min_keywords(tmp_path, kw):
    mk(tmp_path, {"a.py": b"1\n", "b.py": b"1\n2\n3\n"})
    r = try_fast_file_stats(make_h(), q(kw, tmp_path))
    assert r["best"]["path"] == str(tmp_path / "a.py")
    assert "Najmanji .py fajl" in r["say"]


@pytest.mark.parametrize("tok", ["file", "datoteka", "skripta", "fajlove"])
def test_file_tokens(tmp_path, tok):
    mk(tmp_path, {"a.py": b"x\n"})
    r = try_fast_file_stats(make_h(), "najveci %s .py u %s" % (tok, tmp_path))
    assert r and r["ok"] is True


# ---------- scanning ----------

def test_result_shape_and_formatting(tmp_path):
    mk(tmp_path, {"a.py": b"x\n" * 1, "b.py": b"y\n" * 10, "c.py": b"z\n" * 5, "d.py": b"w\n" * 2,
                  "e.txt": b"q\n" * 100})
    clock = FakeTime(500.0)
    h = make_h(clock=clock)
    r = try_fast_file_stats(h, q("najveci", tmp_path))
    assert r["ok"] is True and r["steps"] == 1 and r["engine"] == "fast"
    assert r["fastpath"] == "file_stats" and r["verified"] is True
    assert r["verify"] == {"verdict": "confirmed", "reason": "file_stats_local"}
    assert r["files_scanned"] == 4  # txt excluded
    assert r["best"] == {"path": str(tmp_path / "b.py"), "bytes": 20, "lines": 10}
    assert r["ms"] == 0
    assert r["evidence_sources"] == [{"tool": "run", "ok": True,
                                      "note": "os.walk+stat+line count on %s" % tmp_path}]
    assert r["trajectory"] == [{"tool": "run", "args": {"cmd": "find+stat %s .py" % tmp_path}, "ok": True}]
    lines = r["say"].split("\n")
    assert lines[0] == "Naj%s .py fajl u %s (skenirano 4 fajlova):" % ("veci", tmp_path)
    assert lines[1] == "- b.py — 0.0 KB, 10 linija"
    assert lines[3] == "Top 3 po velicini:"
    assert lines[4:] == ["- b.py — 0.0 KB, 10 linija", "- c.py — 0.0 KB, 5 linija", "- d.py — 0.0 KB, 2 linija"]


def test_min_order_and_top_fewer_than_three(tmp_path):
    mk(tmp_path, {"a.py": b"1\n", "b.py": b"1\n2\n3\n"})
    r = try_fast_file_stats(make_h(), q("najmanji", tmp_path))
    assert "Top 2 po velicini:" in r["say"]
    assert r["say"].index("- a.py") < r["say"].index("- b.py", r["say"].index("Top 2"))


def test_kb_formatting(tmp_path):
    mk(tmp_path, {"big.py": b"a\n" * 1024})
    r = try_fast_file_stats(make_h(), q("najveci", tmp_path))
    assert "big.py — 2.0 KB, 1024 linija" in r["say"]


def test_no_ext_scans_all_and_label(tmp_path):
    mk(tmp_path, {"a.py": b"1", "b.txt": b"123456"})
    r = try_fast_file_stats(make_h(), "najveci fajl u %s" % tmp_path)
    assert r["files_scanned"] == 2
    assert r["best"]["path"].endswith("b.txt")
    assert r["best"]["lines"] == 0
    assert r["trajectory"][0]["args"]["cmd"].endswith(" *")
    assert r["say"].startswith("Naj%s  fajl u" % "veci")


def test_ext_case_insensitive_and_sub_dirs(tmp_path):
    mk(tmp_path, {"sub/deep/X.PY": b"1\n2\n", "a.py": b"1"})
    r = try_fast_file_stats(make_h(), q("najveci", tmp_path))
    assert r["files_scanned"] == 2
    assert os.path.join("sub", "deep", "X.PY") in r["say"]


def test_excluded_dirs_skipped(tmp_path):
    for d in ("__pycache__", ".git", "node_modules", ".venv", "venv", "dist", "build"):
        mk(tmp_path, {d + "/huge.py": b"x" * 1000})
    mk(tmp_path, {"ok.py": b"x"})
    r = try_fast_file_stats(make_h(), q("najveci", tmp_path))
    assert r["files_scanned"] == 1
    assert r["best"]["path"] == str(tmp_path / "ok.py")


def test_empty_candidates_returns_none_and_no_cache(tmp_path):
    h = make_h()
    assert try_fast_file_stats(h, q("najveci", tmp_path)) is None
    assert h._FILE_STATS_CACHE == {}


def test_trailing_slash_and_dot_stripped(tmp_path):
    mk(tmp_path, {"a.py": b"1"})
    r = try_fast_file_stats(make_h(), "najveci fajl .py u %s/" % tmp_path)
    assert r["files_scanned"] == 1
    assert ("%s (skenirano" % tmp_path) in r["say"]


def test_line_count_unreadable_gives_question_mark(tmp_path):
    mk(tmp_path, {"a.py": b"1\n"})
    real_open = open

    def bad_open(fp, *a, **k):
        if str(fp).endswith("a.py"):
            raise OSError("denied")
        return real_open(fp, *a, **k)

    import builtins
    orig = builtins.open
    builtins.open = bad_open
    try:
        r = try_fast_file_stats(make_h(), q("najveci", tmp_path))
    finally:
        builtins.open = orig
    assert r["best"]["lines"] == -1
    assert "?" in r["say"] and "? linija" in r["say"]


def test_stat_errors_skipped(tmp_path):
    mk(tmp_path, {"a.py": b"1", "bad.py": b"123456"})

    class FOs:
        path = os.path
        walk = staticmethod(os.walk)

        @staticmethod
        def stat(fp):
            if fp.endswith("bad.py"):
                raise OSError("x")
            return os.stat(fp)

    h = make_h(os_mod=FOs)
    r = try_fast_file_stats(h, q("najveci", tmp_path))
    assert r["files_scanned"] == 1
    assert r["best"]["path"].endswith("a.py")


def test_scan_limit_200000(tmp_path):
    root = str(tmp_path)

    class FOs:
        path = os.path

        @staticmethod
        def walk(base):
            yield base, [], ["f%d.py" % i for i in range(150000)]
            yield base + "/s", [], ["g%d.py" % i for i in range(150000)]

        @staticmethod
        def stat(fp):
            return types.SimpleNamespace(st_size=len(fp))

    r = try_fast_file_stats(make_h(os_mod=FOs), q("najveci", root))
    assert r["files_scanned"] == 150000 or r["files_scanned"] == 200000
    # limit breaks after second dir is partially consumed
    assert r["files_scanned"] == 200000


def test_walk_exception_logs_and_returns_none(tmp_path):
    class FOs:
        path = os.path

        @staticmethod
        def walk(base):
            raise RuntimeError("walk boom " + "x" * 300)

    h = make_h(os_mod=FOs)
    assert try_fast_file_stats(h, q("najveci", tmp_path)) is None
    assert len(h.logs) == 1
    msg, lvl = h.logs[0]
    assert msg.startswith("FILE_STATS_FP_V1 greska: walk boom") and lvl == "warn"
    assert len(msg) <= len("FILE_STATS_FP_V1 greska: ") + 120


# ---------- cache ----------

def test_cache_miss_then_hit(tmp_path):
    mk(tmp_path, {"a.py": b"1"})
    clock = FakeTime(1000.0)
    h = make_h(clock=clock)
    r1 = try_fast_file_stats(h, q("najveci", tmp_path))
    assert (str(tmp_path), ".py", "max") in h._FILE_STATS_CACHE
    assert h._FILE_STATS_CACHE[(str(tmp_path), ".py", "max")] == (1000.0, r1)
    mk(tmp_path, {"b.py": b"123456"})
    clock.now = 1119.0
    r2 = try_fast_file_stats(h, q("najveci", tmp_path))
    assert r2 is r1


def test_cache_expiry(tmp_path):
    mk(tmp_path, {"a.py": b"1"})
    clock = FakeTime(1000.0)
    h = make_h(clock=clock)
    r1 = try_fast_file_stats(h, q("najveci", tmp_path))
    mk(tmp_path, {"b.py": b"123456"})
    clock.now = 1120.0  # exactly 120 -> expired
    r2 = try_fast_file_stats(h, q("najveci", tmp_path))
    assert r2 is not r1
    assert r2["best"]["path"].endswith("b.py")


def test_cache_key_separates_want_and_ext(tmp_path):
    mk(tmp_path, {"a.py": b"1", "b.py": b"123", "c.txt": b"12345"})
    h = make_h()
    try_fast_file_stats(h, q("najveci", tmp_path))
    try_fast_file_stats(h, q("najmanji", tmp_path))
    try_fast_file_stats(h, q("najveci", tmp_path, ".txt"))
    assert len(h._FILE_STATS_CACHE) == 3


def test_cache_cleared_when_over_200(tmp_path):
    mk(tmp_path, {"a.py": b"1"})
    cache = {("k%d" % i, "", "max"): (1000.0, {}) for i in range(200)}
    h = make_h(cache=cache)
    r = try_fast_file_stats(h, q("najveci", tmp_path))
    assert r["ok"] is True
    assert h._FILE_STATS_CACHE == {}


def test_cache_get_exception_ignored(tmp_path):
    mk(tmp_path, {"a.py": b"1"})

    class BadCache(dict):
        def get(self, *a):
            raise RuntimeError("x")

    h = make_h(cache=BadCache())
    r = try_fast_file_stats(h, q("najveci", tmp_path))
    assert r["ok"] is True


def test_cache_set_exception_ignored(tmp_path):
    mk(tmp_path, {"a.py": b"1"})

    class BadCache(dict):
        def __setitem__(self, k, v):
            raise RuntimeError("x")

    h = make_h(cache=BadCache())
    r = try_fast_file_stats(h, q("najveci", tmp_path))
    assert r["ok"] is True and h.logs == []


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_file_stats import try_fast_file_stats as try_fast_file_stats_core" in src
    assert ("def try_fast_file_stats(text):\n"
            "    return try_fast_file_stats_core(sys.modules[__name__], text)") in src


def test_wrapper_forwarding_behaviour(tmp_path):
    mk(tmp_path, {"a.py": b"1\n"})
    mod = types.ModuleType("fake_harness_fs")
    h = make_h()
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_file_stats_core = try_fast_file_stats
    exec("def try_fast_file_stats(text):\n    return try_fast_file_stats_core(sys.modules[__name__], text)\n",
         mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        r = mod.try_fast_file_stats(q("najveci", tmp_path))
        assert r["fastpath"] == "file_stats"
        assert (str(tmp_path), ".py", "max") in mod._FILE_STATS_CACHE
        assert mod.try_fast_file_stats("zdravo") is None
    finally:
        sys.modules.pop(mod.__name__, None)
