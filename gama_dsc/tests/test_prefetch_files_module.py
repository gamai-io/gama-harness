"""Offline characterization tests for gama_prefetch_files.prefetch_files and harness wrapper g._prefetch_files."""
import os
import threading
import time
import types

import pytest

import gama_prefetch_files as m
import gama_harness as g

HEADER = "VEC PROCITANI FAJLOVI (ne citaj ponovo, koristi ovo):\n"


def make_harness(logs=None, **over):
    logs = logs if logs is not None else []
    ns = types.SimpleNamespace(log=lambda msg: logs.append(msg), os=os, time=time)
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


def write(p, text="hello\n"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return str(p)


# ---------- no paths ----------

@pytest.mark.parametrize("text", [None, "", "nothing here", "no ext file foo bar", 123])
def test_no_paths_returns_empty(text, tmp_path):
    logs = []
    assert m.prefetch_files(make_harness(logs), text, proj=str(tmp_path)) == ""
    assert logs == []


def test_named_path_missing_returns_empty(tmp_path):
    assert m.prefetch_files(make_harness(), "see missing.py", proj=str(tmp_path)) == ""


def test_unsupported_extension_ignored(tmp_path):
    write(tmp_path / "a.exe", "x")
    assert m.prefetch_files(make_harness(), "a.exe", proj=str(tmp_path)) == ""


def test_internal_exception_returns_empty():
    h = types.SimpleNamespace(log=lambda m_: None, os=None, time=None)
    # os.path.isdir not reached without proj; force failure through text str()
    class Bad:
        def __str__(self):
            raise RuntimeError("boom")
    assert m.prefetch_files(h, Bad()) == ""


# ---------- path kinds ----------

def test_absolute_path(tmp_path):
    f = write(tmp_path / "a.py", "print(1)\n")
    logs = []
    out = m.prefetch_files(make_harness(logs), "look at %s please" % f)
    assert out == HEADER + "### %s\nprint(1)\n" % f
    assert logs == ["PARALLEL_PREFETCH_V1: 1 fajla"]


def test_absolute_missing_not_fallback(tmp_path):
    assert m.prefetch_files(make_harness(), "/nonexistent_dir_xyz/a.py") == ""


def test_relative_path_with_proj(tmp_path):
    f = write(tmp_path / "pkg" / "b.py", "B\n")
    out = m.prefetch_files(make_harness(), "edit pkg/b.py now", proj=str(tmp_path))
    assert out == HEADER + "### %s\nB\n" % os.path.join(str(tmp_path), "pkg/b.py")
    assert f in out


def test_relative_path_cwd_fallback_no_proj(tmp_path, monkeypatch):
    write(tmp_path / "c.md", "C\n")
    monkeypatch.chdir(tmp_path)
    out = m.prefetch_files(make_harness(), "read c.md")
    assert out == HEADER + "### %s\nC\n" % os.path.join(str(tmp_path), "c.md")


def test_relative_abspath_fallback_when_not_in_proj(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    proj.mkdir()
    write(tmp_path / "d.txt", "D\n")
    monkeypatch.chdir(tmp_path)
    out = m.prefetch_files(make_harness(), "d.txt", proj=str(proj))
    assert out == HEADER + "### %s\nD\n" % os.path.abspath("d.txt")


def test_proj_preferred_over_cwd(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    write(proj / "e.py", "IN_PROJ\n")
    write(tmp_path / "e.py", "IN_CWD\n")
    monkeypatch.chdir(tmp_path)
    out = m.prefetch_files(make_harness(), "e.py", proj=str(proj))
    assert "IN_PROJ" in out and "IN_CWD" not in out


def test_trailing_punctuation_stripped(tmp_path):
    write(tmp_path / "f.py", "F\n")
    out = m.prefetch_files(make_harness(), "(see f.py).", proj=str(tmp_path))
    assert "F\n" in out


# ---------- duplicates ----------

def test_duplicate_paths_read_once(tmp_path):
    f = write(tmp_path / "a.py", "A\n")
    logs = []
    out = m.prefetch_files(make_harness(logs), "%s and %s and a.py" % (f, f), proj=str(tmp_path))
    assert out.count("### ") == 1
    assert logs == ["PARALLEL_PREFETCH_V1: 1 fajla"]


# ---------- extensions ----------

@pytest.mark.parametrize("ext", ["py", "js", "ts", "tsx", "jsx", "go", "rs", "java", "rb", "php",
                                 "cs", "c", "cpp", "h", "sql", "sh", "md", "txt", "json", "yml",
                                 "yaml", "toml"])
def test_supported_extensions(ext, tmp_path):
    f = write(tmp_path / ("x." + ext), "DATA\n")
    out = m.prefetch_files(make_harness(), f)
    assert "### %s\nDATA\n" % f in out


# ---------- limit ----------

def test_limit_caps_paths(tmp_path):
    names = ["a%d.py" % i for i in range(5)]
    for n in names:
        write(tmp_path / n, n + "\n")
    out = m.prefetch_files(make_harness(), " ".join(names), limit=2, proj=str(tmp_path))
    assert out.count("### ") == 2
    assert "a0.py" in out and "a1.py" in out and "a2.py" not in out


def test_default_limit_is_five(tmp_path):
    names = ["g%d.py" % i for i in range(8)]
    for n in names:
        write(tmp_path / n, "x\n")
    # proj not given -> no dir scan; absolute paths
    text = " ".join(str(tmp_path / n) for n in names)
    out = m.prefetch_files(make_harness(), text)
    assert out.count("### ") == 5


# ---------- per_chars / truncation ----------

def test_small_file_read_fully_regardless_of_per_chars(tmp_path):
    f = write(tmp_path / "s.py", "x" * 5000)
    out = m.prefetch_files(make_harness(), f, per_chars=10)
    assert "x" * 5000 in out and "TRUNCATED" not in out


def test_large_file_truncated_to_per_chars_floor_8000(tmp_path):
    f = write(tmp_path / "big.txt", "y" * 40000)
    out = m.prefetch_files(make_harness(), f, per_chars=100)
    body = out.split("### ", 1)[1].split("\n", 1)[1]
    assert body.split("\n", 1)[0].count("y") == 8000
    assert "TRUNCATED: fajl je 40000 B, procitano 8000 B; koristi fs_read za ostatak]" in body


def test_large_file_per_chars_above_floor(tmp_path):
    f = write(tmp_path / "big2.txt", "z" * 40000)
    out = m.prefetch_files(make_harness(), f, per_chars=12000)
    body = out.split("### ", 1)[1].split("\n", 1)[1]
    assert body.split("\n", 1)[0].count("z") == 12000
    assert "procitano 12000 B" in body


def test_boundary_32000_not_truncated(tmp_path):
    f = write(tmp_path / "edge.txt", "q" * 32000)
    out = m.prefetch_files(make_harness(), f, per_chars=1)
    assert out.count("q") == 32000 and "TRUNCATED" not in out


# ---------- read errors ----------

def test_empty_file_skipped(tmp_path):
    f = write(tmp_path / "empty.py", "")
    logs = []
    assert m.prefetch_files(make_harness(logs), f) == ""
    assert logs == []


def test_read_error_skipped_others_kept(tmp_path, monkeypatch):
    good = write(tmp_path / "good.py", "GOOD\n")
    bad = write(tmp_path / "bad.py", "BAD\n")
    real_open = open

    def fake_open(p, *a, **k):
        if str(p) == bad:
            raise PermissionError("nope")
        return real_open(p, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    logs = []
    out = m.prefetch_files(make_harness(logs), "%s %s" % (bad, good))
    assert out == HEADER + "### %s\nGOOD\n" % good
    assert logs == ["PARALLEL_PREFETCH_V1: 1 fajla"]


def test_all_read_errors_returns_empty(tmp_path, monkeypatch):
    f = write(tmp_path / "bad.py", "BAD\n")

    def fake_open(*a, **k):
        raise OSError("x")

    monkeypatch.setattr("builtins.open", fake_open)
    assert m.prefetch_files(make_harness(), f) == ""


def test_invalid_utf8_replaced(tmp_path):
    p = tmp_path / "b.txt"
    p.write_bytes(b"ok\xff\xfe\n")
    out = m.prefetch_files(make_harness(), str(p))
    assert "ok��" in out


# ---------- threads / order ----------

def test_order_preserved_across_threads(tmp_path):
    names = ["o%d.py" % i for i in range(5)]
    for n in names:
        write(tmp_path / n, "content-" + n + "\n")
    text = " ".join(reversed(names))
    out = m.prefetch_files(make_harness(), text, limit=5, proj=str(tmp_path))
    idx = [out.index("content-" + n) for n in reversed(names)]
    assert idx == sorted(idx)


def test_uses_thread_pool_max_4_workers(tmp_path, monkeypatch):
    import concurrent.futures as cf
    seen = {}
    real = cf.ThreadPoolExecutor

    class Spy(real):
        def __init__(self, max_workers=None, *a, **k):
            seen["mw"] = max_workers
            super().__init__(max_workers=max_workers, *a, **k)

    monkeypatch.setattr(cf, "ThreadPoolExecutor", Spy)
    names = ["t%d.py" % i for i in range(5)]
    for n in names:
        write(tmp_path / n, "x\n")
    m.prefetch_files(make_harness(), " ".join(str(tmp_path / n) for n in names))
    assert seen["mw"] == 4
    m.prefetch_files(make_harness(), str(tmp_path / names[0]))
    assert seen["mw"] == 1


def test_reads_run_off_main_thread(tmp_path, monkeypatch):
    f = write(tmp_path / "th.py", "x\n")
    tids = []
    real_open = open

    def fake_open(p, *a, **k):
        if str(p) == f:
            tids.append(threading.get_ident())
        return real_open(p, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    m.prefetch_files(make_harness(), f)
    assert tids and tids[0] != threading.get_ident()


# ---------- proj directory auto-scan ----------

def test_proj_scan_adds_small_code_files(tmp_path):
    a = write(tmp_path / "a.py", "A\n")
    b = write(tmp_path / "sub" / "b.go", "B\n")
    write(tmp_path / "note.md", "N\n")  # not a scan extension
    out = m.prefetch_files(make_harness(), "no named files", proj=str(tmp_path))
    assert out.startswith(HEADER)
    assert "### %s\nA\n" % a in out and "### %s\nB\n" % b in out
    assert "N\n" not in out


def test_proj_scan_skipped_when_more_than_12(tmp_path):
    for i in range(13):
        write(tmp_path / ("m%d.py" % i), "x\n")
    assert m.prefetch_files(make_harness(), "nothing", proj=str(tmp_path)) == ""


def test_proj_scan_skips_ignored_dirs(tmp_path):
    write(tmp_path / "node_modules" / "n.js", "N\n")
    write(tmp_path / ".git" / "g.py", "G\n")
    assert m.prefetch_files(make_harness(), "nothing", proj=str(tmp_path)) == ""


def test_proj_scan_skips_deep_dirs(tmp_path):
    write(tmp_path / "a" / "b" / "c" / "d" / "deep.py", "D\n")
    assert m.prefetch_files(make_harness(), "nothing", proj=str(tmp_path)) == ""


def test_proj_scan_skips_files_over_32000(tmp_path):
    write(tmp_path / "huge.py", "h" * 32001)
    small = write(tmp_path / "small.py", "S\n")
    out = m.prefetch_files(make_harness(), "nothing", proj=str(tmp_path))
    assert "### %s\nS\n" % small in out and "huge.py" not in out


def test_proj_scan_total_size_cap_80000(tmp_path):
    for i in range(3):
        write(tmp_path / ("p%d.py" % i), "k" * 30000)
    out = m.prefetch_files(make_harness(), "nothing", proj=str(tmp_path))
    assert out.count("### ") == 2


def test_proj_scan_no_duplicate_with_named(tmp_path):
    a = write(tmp_path / "a.py", "A\n")
    out = m.prefetch_files(make_harness(), "a.py", proj=str(tmp_path))
    assert out.count("### %s" % a) == 1


def test_proj_not_dir_no_scan(tmp_path):
    write(tmp_path / "a.py", "A\n")
    assert m.prefetch_files(make_harness(), "nothing", proj=str(tmp_path / "a.py")) == ""


def test_proj_scan_time_budget_stops(tmp_path):
    write(tmp_path / "a.py", "A\n")
    ticks = iter([0.0, 5.0, 5.0, 5.0, 5.0])
    fake = types.SimpleNamespace(time=lambda: next(ticks, 5.0))
    h = make_harness(time=fake)
    assert m.prefetch_files(h, "nothing", proj=str(tmp_path)) == ""


def test_scan_exception_swallowed(tmp_path):
    f = write(tmp_path / "a.py", "A\n")

    def boom(*a, **k):
        raise RuntimeError("walk")

    h = make_harness(os=types.SimpleNamespace(
        path=os.path, walk=boom, sep=os.sep, getsize=os.path.getsize))
    out = m.prefetch_files(h, f, proj=str(tmp_path))
    assert "### %s\nA\n" % f in out


# ---------- result shape ----------

def test_result_shape_multiple_files(tmp_path):
    a = write(tmp_path / "a.py", "A\n")
    b = write(tmp_path / "b.py", "B\n")
    logs = []
    out = m.prefetch_files(make_harness(logs), "%s %s" % (a, b))
    assert out == HEADER + "### %s\nA\n\n### %s\nB\n" % (a, b)
    assert logs == ["PARALLEL_PREFETCH_V1: 2 fajla"]


# ---------- wrapper ----------

def test_wrapper_defaults_forwarding(monkeypatch):
    calls = []

    def fake(h, text, **kw):
        calls.append((h, text, kw))
        return "R"

    monkeypatch.setattr(g, "_prefetch_files_core", fake)
    assert g._prefetch_files("t") == "R"
    h, text, kw = calls[0]
    assert h is __import__("sys").modules[g.__name__]
    assert text == "t"
    assert kw == {"limit": 5, "per_chars": 1500, "proj": None}


def test_wrapper_keyword_forwarding(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_prefetch_files_core", lambda h, t, **kw: calls.append(kw) or "X")
    assert g._prefetch_files("t", limit=2, per_chars=77, proj="/p") == "X"
    assert calls[0] == {"limit": 2, "per_chars": 77, "proj": "/p"}


def test_wrapper_positional_forwarding(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_prefetch_files_core", lambda h, t, **kw: calls.append(kw) or "")
    g._prefetch_files("t", 3, 99, "/q")
    assert calls[0] == {"limit": 3, "per_chars": 99, "proj": "/q"}


def test_wrapper_live_end_to_end(tmp_path):
    f = write(tmp_path / "live.py", "LIVE\n")
    out = g._prefetch_files("read %s" % f)
    assert out.startswith(HEADER) and "### %s\nLIVE\n" % f in out
