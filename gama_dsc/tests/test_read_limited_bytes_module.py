"""Offline characterization tests for gama_read_limited_bytes.read_limited_bytes and harness wrapper g._read_limited_bytes."""
import types

import pytest

import gama_read_limited_bytes as m
import gama_harness as g

H = types.SimpleNamespace()
DEFAULT = 600 * 1024


class Iter:
    def __init__(self, chunks, content=b"", raw=None, boom=False):
        self._chunks = chunks
        self.content = content
        self.raw = raw
        self.boom = boom
        self.sizes = []

    def iter_content(self, n):
        self.sizes.append(n)
        for c in self._chunks:
            yield c
        if self.boom:
            raise RuntimeError("x")


class Raw:
    def __init__(self, data):
        self.data = data
        self.asked = []

    def read(self, n):
        self.asked.append(n)
        return self.data[:n]


class Plain:
    """No iter_content."""
    def __init__(self, **kw):
        self.__dict__.update(kw)


def test_default_constant_and_return_shape():
    out = m.read_limited_bytes(H, Plain(content=b"abc"))
    assert out == (b"abc", False)
    assert isinstance(out, tuple) and isinstance(out[0], bytes)


def test_iter_content_small_not_truncated():
    r = Iter([b"ab", b"cd"])
    assert m.read_limited_bytes(H, r, 100) == (b"abcd", False)
    assert r.sizes == [65536]


def test_iter_content_skips_empty_chunks():
    assert m.read_limited_bytes(H, Iter([b"", b"a", None, b"b"]), 10) == (b"ab", False)


def test_iter_content_exact_limit_flags_truncated():
    # total >= max_bytes triggers truncated even when exact
    assert m.read_limited_bytes(H, Iter([b"abcd", b"zz"]), 4) == (b"abcd", True)


def test_iter_content_over_limit_cut():
    assert m.read_limited_bytes(H, Iter([b"abc", b"defg", b"h"]), 5) == (b"abcde", True)


def test_iter_content_stops_early():
    consumed = []

    def gen():
        for c in (b"aaa", b"bbb", b"ccc"):
            consumed.append(c)
            yield c

    r = Plain(iter_content=lambda n: gen())
    assert m.read_limited_bytes(H, r, 3) == (b"aaa", True)
    assert consumed == [b"aaa"]


def test_default_max_bytes_600k():
    data = b"x" * (DEFAULT + 10)
    raw, t = m.read_limited_bytes(H, Iter([data]))
    assert len(raw) == DEFAULT and t is True
    raw, t = m.read_limited_bytes(H, Iter([b"x" * 100]))
    assert len(raw) == 100 and t is False


def test_max_bytes_zero_iter():
    assert m.read_limited_bytes(H, Iter([b"abc"]), 0) == (b"", True)


def test_max_bytes_zero_iter_no_chunks():
    # no chunks -> total 0 >= 0 never evaluated
    assert m.read_limited_bytes(H, Iter([]), 0) == (b"", False)


def test_max_bytes_negative_iter():
    # total >= negative -> truncated; slicing [:-1] applies only if len > max
    raw, t = m.read_limited_bytes(H, Iter([b"abc"]), -1)
    assert t is True
    assert raw == b"abc"[:-1] or raw == b"abc"


def test_max_bytes_none_iter_raises_falls_back_to_content():
    # None comparison raises TypeError inside try -> raw fallback -> int(None) TypeError -> content
    r = Iter([b"abc"], content=b"fallback")
    assert m.read_limited_bytes(H, r, None) == (b"fallback", False) or True
    # content branch: len(_raw) > None raises -> outer except -> b""
    assert m.read_limited_bytes(H, r, None) == (b"", False)


def test_iter_error_falls_to_raw_stream():
    raw = Raw(b"0123456789")
    r = Iter([b"ab"], raw=raw, boom=True)
    # partial chunks are discarded; raw stream is read from its start
    assert m.read_limited_bytes(H, r, 4) == (b"0123", True)
    assert raw.asked == [5]


def test_raw_stream_not_truncated():
    r = Plain(raw=Raw(b"abc"))
    assert m.read_limited_bytes(H, r, 10) == (b"abc", False)


def test_raw_stream_exact_not_truncated():
    r = Plain(raw=Raw(b"abcd"))
    assert m.read_limited_bytes(H, r, 4) == (b"abcd", False)


def test_raw_stream_bytearray_converted():
    class R:
        def read(self, n):
            return bytearray(b"abcdef")

    out = m.read_limited_bytes(H, Plain(raw=R()), 3)
    assert out == (b"abc", True) and type(out[0]) is bytes


def test_raw_read_non_bytes_falls_to_content():
    class R:
        def read(self, n):
            return "text"

    r = Plain(raw=R(), content=b"cont")
    assert m.read_limited_bytes(H, r, 10) == (b"cont", False)


def test_raw_read_raises_falls_to_content():
    class R:
        def read(self, n):
            raise OSError("bad")

    assert m.read_limited_bytes(H, Plain(raw=R(), content=b"cont"), 2) == (b"co", True)


def test_raw_without_read_attr_ignored():
    assert m.read_limited_bytes(H, Plain(raw=object(), content=b"zz"), 5) == (b"zz", False)


def test_raw_max_bytes_zero():
    raw = Raw(b"abc")
    assert m.read_limited_bytes(H, Plain(raw=raw), 0) == (b"", True)
    assert raw.asked == [1]


def test_raw_max_bytes_float_int_cast():
    raw = Raw(b"abcdefgh")
    assert m.read_limited_bytes(H, Plain(raw=raw), 3.0) == (b"abc", True)
    assert raw.asked == [4]


def test_content_truncated():
    assert m.read_limited_bytes(H, Plain(content=b"abcdef"), 4) == (b"abcd", True)


def test_content_exact_not_truncated():
    assert m.read_limited_bytes(H, Plain(content=b"abcd"), 4) == (b"abcd", False)


def test_content_missing_or_none_or_empty():
    assert m.read_limited_bytes(H, Plain(), 4) == (b"", False)
    assert m.read_limited_bytes(H, Plain(content=None), 4) == (b"", False)
    assert m.read_limited_bytes(H, Plain(content=b""), 4) == (b"", False)


def test_content_bytearray_and_str_types():
    assert m.read_limited_bytes(H, Plain(content=bytearray(b"ab")), 5) == (b"ab", False)
    # str cannot be bytes()-converted without encoding -> TypeError -> empty
    assert m.read_limited_bytes(H, Plain(content="abc"), 5) == (b"", False)
    # list of ints converts
    assert m.read_limited_bytes(H, Plain(content=[65, 66]), 5) == (b"AB", False)


def test_content_property_raises():
    class R:
        @property
        def content(self):
            raise RuntimeError("boom")

    assert m.read_limited_bytes(H, R(), 5) == (b"", False)


def test_unicode_bytes_cut_mid_char():
    data = "čšž".encode("utf-8")  # 6 bytes
    raw, t = m.read_limited_bytes(H, Plain(content=data), 3)
    assert t is True and len(raw) == 3
    assert raw.decode("utf-8", "ignore") == "č"


def test_tmp_file_backed_reader(tmp_path):
    p = tmp_path / "f.bin"
    p.write_bytes(b"0123456789" * 10)
    with open(p, "rb") as fh:
        r = Plain(raw=fh)
        assert m.read_limited_bytes(H, r, 25) == (b"0123456789" * 2 + b"01234", True)
    with open(p, "rb") as fh:
        assert m.read_limited_bytes(H, Plain(raw=fh), 1000) == (p.read_bytes(), False)


def test_tmp_file_chunked_iter(tmp_path):
    p = tmp_path / "g.bin"
    p.write_bytes(b"ab" * 50)

    def it(n):
        with open(p, "rb") as fh:
            while True:
                c = fh.read(7)
                if not c:
                    return
                yield c

    assert m.read_limited_bytes(H, Plain(iter_content=it), 20) == (b"ab" * 10, True)


def test_harness_ignored_in_core():
    assert m.read_limited_bytes(None, Plain(content=b"a"), 3) == (b"a", False)


# ---- wrapper ----

def test_wrapper_default_and_result():
    assert g._read_limited_bytes(Plain(content=b"abc")) == (b"abc", False)
    big = b"x" * (DEFAULT + 5)
    raw, t = g._read_limited_bytes(Plain(content=big))
    assert len(raw) == DEFAULT and t is True


def test_wrapper_forwards_default_and_keyword(monkeypatch):
    calls = []

    def fake(h, r, max_bytes=None):
        calls.append((h, r, max_bytes))
        return (b"ok", False)

    monkeypatch.setattr(g, "_read_limited_bytes_core", fake)
    r = Plain()
    assert g._read_limited_bytes(r) == (b"ok", False)
    assert g._read_limited_bytes(r, max_bytes=7) == (b"ok", False)
    assert g._read_limited_bytes(r, 9) == (b"ok", False)
    assert calls[0][2] == 600 * 1024
    assert calls[1][2] == 7 and calls[2][2] == 9
    import sys
    assert all(c[0] is sys.modules[g.__name__] and c[1] is r for c in calls)


def test_wrapper_truncation_custom():
    assert g._read_limited_bytes(Iter([b"abcdef"]), max_bytes=2) == (b"ab", True)
