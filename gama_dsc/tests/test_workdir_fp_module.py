"""Offline characterization tests for gama_workdir_fp.workdir_fp and the
harness wrapper g._workdir_fp."""
import os as _real_os
import re
import types

import pytest

import gama_workdir_fp as wf
import gama_harness as g


def _ns(os_mod=_real_os):
    return types.SimpleNamespace(_re=re, os=os_mod)


class _OSProxy:
    """Delegates to real os with selected overrides."""

    def __init__(self, **over):
        self._over = over
        self.path = _real_os.path

    def __getattr__(self, k):
        if k in self._over:
            return self._over[k]
        return getattr(_real_os, k)


def _under_allowed(p):
    return str(p).startswith(("/tmp/", "/root/", "/opt/", "/home/", "/var/", "/srv/"))


@pytest.fixture
def base(tmp_path):
    if not _under_allowed(tmp_path):
        pytest.skip("tmp_path outside allowed prefixes")
    return tmp_path


def _recording_os(seen):
    class P:
        @staticmethod
        def isfile(p):
            seen.append(p)
            return False

        @staticmethod
        def isdir(p):
            return False

        dirname = staticmethod(_real_os.path.dirname)

    return types.SimpleNamespace(path=P)


def test_empty_and_no_paths():
    assert wf.workdir_fp(_ns(), "") == ""
    assert wf.workdir_fp(_ns(), None) == ""
    assert wf.workdir_fp(_ns(), "nothing relative/path here") == ""
    assert wf.workdir_fp(_ns(), "tmp/foo etc/passwd") == ""


def test_file_fingerprint_shape(base):
    f = base / "a.txt"
    f.write_text("hello")
    st = _real_os.stat(f)
    out = wf.workdir_fp(_ns(), "see %s now" % f)
    assert out == "f:%s:%d:%d" % (f, st.st_mtime_ns, 5)


def test_file_changes_with_size(base):
    f = base / "a.txt"
    f.write_text("x")
    a = wf.workdir_fp(_ns(), str(f))
    f.write_text("xyz")
    assert wf.workdir_fp(_ns(), str(f)) != a


def test_dir_fingerprint_shape(base):
    d = base / "dd"
    d.mkdir()
    (d / "a").write_text("1")
    (d / "b").write_text("2")
    mx = max(_real_os.stat(d / n).st_mtime_ns for n in "ab")
    out = wf.workdir_fp(_ns(), str(d))
    assert out == "d:%s:%d:2:%d" % (d, _real_os.stat(d).st_mtime_ns, mx)


def test_empty_dir(base):
    d = base / "e"
    d.mkdir()
    out = wf.workdir_fp(_ns(), str(d))
    assert out == "d:%s:%d:0:0" % (d, _real_os.stat(d).st_mtime_ns)


def test_trailing_punct_stripped(base):
    f = base / "a.txt"
    f.write_text("hi")
    for suffix in (".", ",", ";", ")", "`", "'", '"'):
        out = wf.workdir_fp(_ns(), "%s%s" % (f, suffix))
        assert out.startswith("f:%s:" % f)
    d = base / "sub"
    d.mkdir()
    assert wf.workdir_fp(_ns(), str(d) + "/").startswith("d:%s:" % d)


def test_missing_file_falls_back_to_parent_dir(base):
    (base / "x").write_text("1")
    out = wf.workdir_fp(_ns(), str(base / "missing.txt"))
    assert out.startswith("d:%s:" % base)
    assert out.split(":")[-2] == "1"


def test_missing_walks_up_limited(base):
    out = wf.workdir_fp(_ns(), str(base / "a" / "b" / "c" / "d"))
    assert out.startswith("d:%s:" % base)
    deep = base
    for i in range(8):
        deep = deep / ("n%d" % i)
    # 6 iterations cannot climb 8 missing levels to reach the existing base
    assert wf.workdir_fp(_ns(), str(deep)) == ""


def test_relative_path_ignored():
    assert wf.workdir_fp(_ns(), "./relative/foo ../other/x") == ""


def test_prefix_restriction():
    assert wf.workdir_fp(_ns(), "/etc/passwd /usr/bin /proc/self") == ""


@pytest.mark.parametrize("pfx", ["tmp", "root", "opt", "home", "var", "srv"])
def test_each_prefix_regex_matches(pfx):
    seen = []
    assert wf.workdir_fp(_ns(_recording_os(seen)), "/%s/zz/file.txt" % pfx) == ""
    assert seen == ["/%s/zz/file.txt" % pfx]


def test_prefix_requires_slash_after():
    seen = []
    wf.workdir_fp(_ns(_recording_os(seen)), "/tmpx/a /rootfs/b /tmp")
    assert seen == []


def test_limit_six_paths():
    seen = []
    text = " ".join("/tmp/p%d" % i for i in range(9))
    wf.workdir_fp(_ns(_recording_os(seen)), text)
    assert seen == ["/tmp/p%d" % i for i in range(6)]


def test_limit_six_paths_output(base):
    files = []
    for i in range(9):
        f = base / ("f%d" % i)
        f.write_text("a")
        files.append(f)
    out = wf.workdir_fp(_ns(), " ".join(str(f) for f in files))
    parts = out.split("|")
    assert len(parts) == 6
    for p, f in zip(parts, files):
        assert p.startswith("f:%s:" % f)


def test_multiple_mixed_joined_with_pipe(base):
    f = base / "a"
    f.write_text("1")
    d = base / "dir"
    d.mkdir()
    parts = wf.workdir_fp(_ns(), "%s and %s" % (f, d)).split("|")
    assert parts[0].startswith("f:") and parts[1].startswith("d:")


def test_duplicate_paths_not_deduped(base):
    f = base / "a"
    f.write_text("1")
    assert len(wf.workdir_fp(_ns(), "%s %s" % (f, f)).split("|")) == 2


def test_unicode_path(base):
    f = base / "файл_é_日本.txt"
    f.write_text("é")
    out = wf.workdir_fp(_ns(), "arquivo %s ok" % f)
    assert out == "f:%s:%d:%d" % (f, _real_os.stat(f).st_mtime_ns, 2)


def test_path_delimiters_stop_match(base):
    f = base / "a"
    f.write_text("1")
    for s in ("(%s)", "'%s'", '"%s"', "`%s`", "%s,x", "%s;x", "%s:x"):
        assert wf.workdir_fp(_ns(), s % f).startswith("f:%s:" % f)


def test_file_stat_error_skipped(base):
    f = base / "a"
    f.write_text("1")

    def boom(p):
        raise OSError("nope")

    assert wf.workdir_fp(_ns(_OSProxy(stat=boom)), str(f)) == ""


def test_dir_stat_error_skipped(base):
    d = base / "d"
    d.mkdir()

    def boom(p):
        raise OSError("nope")

    assert wf.workdir_fp(_ns(_OSProxy(stat=boom)), str(d)) == ""


def test_scandir_error_skipped(base):
    d = base / "d"
    d.mkdir()

    def boom(p):
        raise PermissionError("denied")

    assert wf.workdir_fp(_ns(_OSProxy(scandir=boom)), str(d)) == ""


def test_entry_stat_error_counts_but_zero_mtime(base):
    d = base / "d"
    d.mkdir()

    class E:
        def stat(self):
            raise OSError("x")

    os_mod = _OSProxy(scandir=lambda p: iter([E(), E(), E()]))
    out = wf.workdir_fp(_ns(os_mod), str(d))
    assert out == "d:%s:%d:3:0" % (d, _real_os.stat(d).st_mtime_ns)


def test_scandir_cap_500(base):
    d = base / "d"
    d.mkdir()

    class E:
        def stat(self):
            return types.SimpleNamespace(st_mtime_ns=7)

    os_mod = _OSProxy(scandir=lambda p: iter([E() for _ in range(800)]))
    out = wf.workdir_fp(_ns(os_mod), str(d))
    assert out.endswith(":500:7")


def test_outer_exception_returns_empty():
    class Bad:
        @staticmethod
        def findall(*a, **k):
            raise RuntimeError("x")

    assert wf.workdir_fp(types.SimpleNamespace(_re=Bad, os=_real_os), "/tmp/x") == ""


def test_non_string_text_coerced(base):
    f = base / "a"
    f.write_text("1")
    assert wf.workdir_fp(_ns(), [str(f)]).startswith("f:%s:" % f)
    assert wf.workdir_fp(_ns(), 12345) == ""


# ---- wrapper ----

def test_wrapper_forwards_harness_and_text(monkeypatch):
    calls = []

    def fake(h, text):
        calls.append((h, text))
        return "SENTINEL"

    monkeypatch.setattr(g, "_workdir_fp_core", fake)
    assert g._workdir_fp("hello /tmp/x") == "SENTINEL"
    assert len(calls) == 1
    assert calls[0][0] is g.sys.modules[g.__name__]
    assert calls[0][1] == "hello /tmp/x"


def test_wrapper_live(base):
    f = base / "a"
    f.write_text("abc")
    out = g._workdir_fp("look at %s" % f)
    assert out == "f:%s:%d:3" % (f, _real_os.stat(f).st_mtime_ns)
    assert g._workdir_fp("") == ""
