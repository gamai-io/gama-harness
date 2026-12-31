"""Offline characterization tests for gama_rf_check.rf_check (fake harness namespace, stubbed subprocess)."""
import os
import re
import subprocess
import threading
import types
from pathlib import Path

import pytest

import gama_rf_check
from gama_rf_check import rf_check


class _Proc:
    def __init__(self, stdout=""):
        self.stdout = stdout


def make_h(root, ruff_out=None, ruff_exc=None):
    calls = []

    def run(cmd, **kw):
        calls.append((cmd, kw))
        if ruff_exc:
            raise ruff_exc
        return _Proc(ruff_out)

    sp = types.SimpleNamespace(run=run)
    root = os.path.abspath(str(root))
    h = types.SimpleNamespace(
        _RF_CACHE={},
        _RF_CACHE_LOCK=threading.Lock(),
        _review_under_root=lambda p: os.path.abspath(p).startswith(root),
        os=os,
        subprocess=sp,
        calls=calls,
    )
    return h


@pytest.fixture(autouse=True)
def _ruff_present(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda name: "/fake/ruff")


def _py(tmp_path, src="x = 1\n", name="a.py"):
    p = tmp_path / name
    p.write_text(src, encoding="utf-8")
    return str(p)


def test_non_py_returns_none(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("x")
    assert rf_check(make_h(tmp_path), str(p)) is None


def test_missing_file_none(tmp_path):
    assert rf_check(make_h(tmp_path), str(tmp_path / "nope.py")) is None


def test_none_and_empty_path(tmp_path):
    h = make_h(tmp_path)
    assert rf_check(h, None) is None
    assert rf_check(h, "") is None


def test_not_under_root_none(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    p = _py(tmp_path)
    h = make_h(root)
    assert rf_check(h, p) is None
    assert h.calls == []


def test_uppercase_extension_accepted(tmp_path):
    p = _py(tmp_path, name="B.PY")
    h = make_h(tmp_path, ruff_out="")
    assert rf_check(h, p) == []


def test_big_file_skipped(tmp_path):
    p = _py(tmp_path, "#" * (400 * 1024 + 1))
    h = make_h(tmp_path)
    assert rf_check(h, p) is None
    assert h.calls == []
    assert h._RF_CACHE == {}


def test_clean_file_empty_list_and_cached(tmp_path):
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_out="")
    assert rf_check(h, p) == []
    st = os.stat(p)
    key = (os.path.abspath(p), int(st.st_mtime_ns), int(st.st_size))
    assert key in h._RF_CACHE and h._RF_CACHE[key] == []
    assert len(h.calls) == 1


def test_cache_hit_skips_ruff(tmp_path):
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_out="a.py:1:1: F401 unused")
    r1 = rf_check(h, p)
    r2 = rf_check(h, p)
    assert r1 == r2 == ["a.py:1:1: F401 unused"]
    assert len(h.calls) == 1


def test_cache_prepopulated_returned(tmp_path):
    p = _py(tmp_path)
    st = os.stat(p)
    h = make_h(tmp_path)
    h._RF_CACHE[(os.path.abspath(p), int(st.st_mtime_ns), int(st.st_size))] = ["cached"]
    assert rf_check(h, p) == ["cached"]
    assert h.calls == []


def test_cache_miss_after_modification(tmp_path):
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_out="")
    rf_check(h, p)
    Path(p).write_text("x = 1\ny = 22\n", encoding="utf-8")
    rf_check(h, p)
    assert len(h.calls) == 2
    assert len(h._RF_CACHE) == 2


def test_cache_expiry_on_mtime_change(tmp_path):
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_out="")
    rf_check(h, p)
    st = os.stat(p)
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    rf_check(h, p)
    assert len(h.calls) == 2


def test_cache_trim_over_400(tmp_path):
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_out="")
    for i in range(401):
        h._RF_CACHE[("k%d" % i, 0, 0)] = []
    rf_check(h, p)
    assert len(h._RF_CACHE) == 401 - 200 + 1
    assert ("k0", 0, 0) not in h._RF_CACHE
    assert ("k400", 0, 0) in h._RF_CACHE


def test_syntax_error_reported_and_ruff_skipped(tmp_path):
    p = _py(tmp_path, "x = (\n", name="bad.py")
    h = make_h(tmp_path, ruff_out="should not run")
    r = rf_check(h, p)
    assert len(r) == 1
    assert re.match(r"^bad\.py:\d+: SyntaxError: .+", r[0])
    assert h.calls == []


def test_template_markers_skip_compile(tmp_path):
    p = _py(tmp_path, "x = {{ foo }}\n", name="t.py")
    h = make_h(tmp_path, ruff_out="")
    assert rf_check(h, p) == []
    assert len(h.calls) == 1


def test_ruff_command_shape(tmp_path):
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_out="")
    rf_check(h, p)
    cmd, kw = h.calls[0]
    assert cmd == ["/fake/ruff", "check", "--select", "E9,F", "--output-format", "concise",
                   "--no-cache", "--quiet", os.path.abspath(p)]
    assert kw == {"capture_output": True, "text": True, "timeout": 10}


def test_ruff_output_parsing(tmp_path):
    p = _py(tmp_path)
    out = "\n  a.py:1:1: F401 unused  \n\nFound 2 errors.\nfound 1\n" + "L" * 300 + "\n"
    h = make_h(tmp_path, ruff_out=out)
    r = rf_check(h, p)
    assert r[0] == "a.py:1:1: F401 unused"
    assert len(r) == 2 and len(r[1]) == 180


def test_ruff_output_capped_at_six(tmp_path):
    p = _py(tmp_path)
    out = "\n".join("a.py:%d:1: F401 e" % i for i in range(20))
    h = make_h(tmp_path, ruff_out=out)
    r = rf_check(h, p)
    assert len(r) == 6 and r[-1] == "a.py:5:1: F401 e"


def test_ruff_stdout_none(tmp_path):
    p = _py(tmp_path)
    assert rf_check(make_h(tmp_path, ruff_out=None), p) == []


def test_ruff_missing_no_subprocess(tmp_path, monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda name: None)
    real_exists = os.path.exists
    monkeypatch.setattr(os.path, "exists", lambda q: False if q == "/usr/local/bin/ruff" else real_exists(q))
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_out="x")
    assert rf_check(h, p) == []
    assert h.calls == []


def test_ruff_fallback_usr_local(tmp_path, monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda name: None)
    real_exists = os.path.exists
    monkeypatch.setattr(os.path, "exists", lambda q: True if q == "/usr/local/bin/ruff" else real_exists(q))
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_out="")
    rf_check(h, p)
    assert h.calls[0][0][0] == "/usr/local/bin/ruff"


@pytest.mark.parametrize("exc", [subprocess.TimeoutExpired("ruff", 10), OSError("boom"), RuntimeError("x")])
def test_ruff_errors_swallowed(tmp_path, exc):
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_exc=exc)
    assert rf_check(h, p) == []
    assert len(h._RF_CACHE) == 1


def test_outer_exception_returns_none(tmp_path):
    p = _py(tmp_path)
    h = make_h(tmp_path)

    def boom(_p):
        raise RuntimeError("x")

    h._review_under_root = boom
    assert rf_check(h, p) is None


def test_read_error_swallowed(tmp_path, monkeypatch):
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_out="")
    real_open = open

    def bad_open(f, *a, **k):
        if str(f) == os.path.abspath(p):
            raise PermissionError("no")
        return real_open(f, *a, **k)

    monkeypatch.setattr("builtins.open", bad_open)
    assert rf_check(h, p) == []


def test_cached_result_is_same_list_object(tmp_path):
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_out="")
    r = rf_check(h, p)
    assert r is rf_check(h, p)


def test_lock_released_after_call(tmp_path):
    p = _py(tmp_path)
    h = make_h(tmp_path, ruff_out="")
    rf_check(h, p)
    assert h._RF_CACHE_LOCK.acquire(False)
    h._RF_CACHE_LOCK.release()


def test_wrapper_forwarding_source():
    src = (Path(gama_rf_check.__file__).parent / "gama_harness.py").read_text(encoding="utf-8")
    assert "from gama_rf_check import rf_check as _rf_check_core" in src
    assert re.search(r"def _rf_check\(path\):\n    return _rf_check_core\(sys\.modules\[__name__\], path\)", src)


def test_wrapper_forwarding_semantics(tmp_path):
    """Mimic the harness wrapper: module namespace passed first, path second."""
    seen = []
    import gama_rf_check as m

    orig = m.rf_check
    try:
        m.rf_check = lambda harness, path: seen.append((harness, path)) or ["ok"]
        ns = types.SimpleNamespace()

        def _rf_check(path):
            return m.rf_check(ns, path)

        assert _rf_check("p.py") == ["ok"]
        assert seen == [(ns, "p.py")]
    finally:
        m.rf_check = orig
