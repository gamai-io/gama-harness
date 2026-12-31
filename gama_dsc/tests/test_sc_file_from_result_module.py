"""Offline characterization tests for gama_sc_file_from_result and its wrapper."""
import base64
import os as real_os
import types

import pytest

import gama_sc_file_from_result as m
import gama_harness as g


class _Time:
    def __init__(self, stamp="20240102_030405"):
        self.stamp = stamp
        self.fmts = []

    def strftime(self, fmt):
        self.fmts.append(fmt)
        return self.stamp


class _Path:
    """os.path proxy; isfile may be overridden."""

    def __init__(self, isfile=None):
        self._isfile = isfile

    def isfile(self, p):
        if self._isfile is not None:
            return self._isfile(p)
        return real_os.path.isfile(p)

    def join(self, *a):
        return real_os.path.join(*a)


class _OS:
    """Fake os: redirects '/tmp' into a sandbox dir; records makedirs."""

    def __init__(self, root, isfile=None, makedirs_error=None):
        self.root = str(root)
        self.path = _Path(isfile)
        self.makedirs_calls = []
        self.makedirs_error = makedirs_error

    def makedirs(self, d, exist_ok=False):
        self.makedirs_calls.append((d, exist_ok))
        if self.makedirs_error:
            raise self.makedirs_error
        real_os.makedirs(self.root, exist_ok=True)


def _ns(tmp_path, isfile=None, makedirs_error=None, stamp="20240102_030405"):
    fos = _OS(tmp_path, isfile=isfile, makedirs_error=makedirs_error)
    # path.join must map /tmp -> sandbox so no real fs outside tmp_path.
    root = str(tmp_path)

    def join(*a):
        a = list(a)
        if a and a[0] == "/tmp":
            a[0] = root
        return real_os.path.join(*a)

    fos.path.join = join
    return types.SimpleNamespace(os=fos, time=_Time(stamp))


B64 = base64.b64encode(b"IMGDATA").decode()


# ---- non-dict shapes ----
@pytest.mark.parametrize("res", [None, [], ["file"], "path", 5, ("a",), [{"file": "x"}]])
def test_non_dict_returns_empty(tmp_path, res):
    assert m.sc_file_from_result(_ns(tmp_path), res) == ""


def test_empty_dict_returns_empty(tmp_path):
    assert m.sc_file_from_result(_ns(tmp_path), {}) == ""


# ---- existing file candidates ----
@pytest.mark.parametrize("key", ["file", "path", "out_file", "filename"])
def test_top_level_keys(tmp_path, key):
    f = tmp_path / "a.png"
    f.write_bytes(b"x")
    assert m.sc_file_from_result(_ns(tmp_path), {key: str(f)}) == str(f)


@pytest.mark.parametrize("key", ["file", "path", "filename"])
def test_nested_out_keys(tmp_path, key):
    f = tmp_path / "n.png"
    f.write_bytes(b"x")
    assert m.sc_file_from_result(_ns(tmp_path), {"out": {key: str(f)}}) == str(f)


def test_nested_out_file_key_out_file_not_honored(tmp_path):
    f = tmp_path / "n.png"
    f.write_bytes(b"x")
    assert m.sc_file_from_result(_ns(tmp_path), {"out": {"out_file": str(f)}}) == ""


def test_out_not_dict_ignored(tmp_path):
    f = tmp_path / "n.png"
    f.write_bytes(b"x")
    for o in (str(f), [str(f)], None, 3):
        assert m.sc_file_from_result(_ns(tmp_path), {"out": o}) == ""


def test_candidate_order_top_level_before_nested_and_key_order(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    c = tmp_path / "c"
    for p in (a, b, c):
        p.write_bytes(b"x")
    res = {"path": str(b), "file": str(a), "out": {"file": str(c)}}
    assert m.sc_file_from_result(_ns(tmp_path), res) == str(a)
    res = {"path": str(b), "out": {"file": str(c)}}
    assert m.sc_file_from_result(_ns(tmp_path), res) == str(b)


def test_skips_nonexistent_and_picks_next(tmp_path):
    f = tmp_path / "real"
    f.write_bytes(b"x")
    res = {"file": str(tmp_path / "missing"), "path": str(f)}
    assert m.sc_file_from_result(_ns(tmp_path), res) == str(f)


def test_directory_is_not_file(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    assert m.sc_file_from_result(_ns(tmp_path), {"file": str(d)}) == ""


@pytest.mark.parametrize("val", ["", None, 5, ["x"], {"a": 1}, b"bytes"])
def test_non_str_or_empty_candidates_ignored(tmp_path, val):
    seen = []
    ns = _ns(tmp_path, isfile=lambda p: seen.append(p) or True)
    assert m.sc_file_from_result(ns, {"file": val, "path": val}) == ""
    assert seen == []


def test_isfile_exception_swallowed_and_continues(tmp_path):
    def isfile(p):
        if p == "bad":
            raise OSError("boom")
        return p == "good"

    ns = _ns(tmp_path, isfile=isfile)
    assert m.sc_file_from_result(ns, {"file": "bad", "path": "good"}) == "good"


def test_isfile_stub_returns_value_without_stat(tmp_path):
    ns = _ns(tmp_path, isfile=lambda p: True)
    assert m.sc_file_from_result(ns, {"file": "/virtual/x.png"}) == "/virtual/x.png"
    assert ns.os.makedirs_calls == []
    assert ns.time.fmts == []


def test_existing_file_wins_over_b64(tmp_path):
    f = tmp_path / "e.png"
    f.write_bytes(b"x")
    ns = _ns(tmp_path)
    assert m.sc_file_from_result(ns, {"file": str(f), "b64": B64}) == str(f)
    assert ns.os.makedirs_calls == []


def test_zero_size_file_still_returned(tmp_path):
    f = tmp_path / "z"
    f.write_bytes(b"")
    assert m.sc_file_from_result(_ns(tmp_path), {"file": str(f)}) == str(f)


# ---- base64 materialization ----
@pytest.mark.parametrize("key", ["jpg_b64", "png_b64", "b64", "image_b64"])
def test_b64_keys_top_level(tmp_path, key):
    ns = _ns(tmp_path)
    fp = m.sc_file_from_result(ns, {key: B64})
    assert fp == str(tmp_path / "file_20240102_030405.png")
    assert open(fp, "rb").read() == b"IMGDATA"
    assert ns.os.makedirs_calls == [("/tmp", True)]
    assert ns.time.fmts == ["%Y%m%d_%H%M%S"]


@pytest.mark.parametrize("key", ["jpg_b64", "png_b64", "b64", "image_b64"])
def test_b64_keys_nested_out(tmp_path, key):
    fp = m.sc_file_from_result(_ns(tmp_path), {"out": {key: B64}})
    assert open(fp, "rb").read() == b"IMGDATA"


def test_top_level_b64_preferred_over_nested(tmp_path):
    other = base64.b64encode(b"OTHER").decode()
    fp = m.sc_file_from_result(_ns(tmp_path), {"b64": B64, "out": {"b64": other}})
    assert open(fp, "rb").read() == b"IMGDATA"


def test_b64_key_order_within_source(tmp_path):
    other = base64.b64encode(b"OTHER").decode()
    fp = m.sc_file_from_result(_ns(tmp_path), {"image_b64": other, "jpg_b64": B64})
    assert open(fp, "rb").read() == b"IMGDATA"


def test_data_uri_prefix_stripped(tmp_path):
    fp = m.sc_file_from_result(_ns(tmp_path), {"b64": "data:image/png;base64," + B64})
    assert open(fp, "rb").read() == b"IMGDATA"


@pytest.mark.parametrize(
    "prefix,name",
    [
        ("file", "file_20240102_030405.png"),
        ("shot", "shot_20240102_030405.png"),
        ("img", "img_20240102_030405.png"),
        ("jpg", "jpg_20240102_030405.jpg"),
        ("MyJPG", "MyJPG_20240102_030405.jpg"),
        ("photo_jpg_x", "photo_jpg_x_20240102_030405.jpg"),
        ("", "_20240102_030405.png"),
        (None, "None_20240102_030405.png"),
        (123, "123_20240102_030405.png"),
    ],
)
def test_prefix_variants(tmp_path, prefix, name):
    fp = m.sc_file_from_result(_ns(tmp_path), {"b64": B64}, prefix=prefix)
    assert fp == str(tmp_path / name)
    assert real_os.path.isfile(fp)


def test_default_prefix_is_file(tmp_path):
    fp = m.sc_file_from_result(_ns(tmp_path), {"b64": B64})
    assert real_os.path.basename(fp).startswith("file_")


def test_prefix_positional(tmp_path):
    fp = m.sc_file_from_result(_ns(tmp_path), {"b64": B64}, "doc")
    assert real_os.path.basename(fp) == "doc_20240102_030405.png"


def test_prefix_irrelevant_for_existing_file(tmp_path):
    f = tmp_path / "e"
    f.write_bytes(b"x")
    assert m.sc_file_from_result(_ns(tmp_path), {"file": str(f)}, prefix=None) == str(f)


@pytest.mark.parametrize("val", ["", None, 5, ["x"], {"a": 1}])
def test_invalid_b64_values_ignored(tmp_path, val):
    ns = _ns(tmp_path)
    assert m.sc_file_from_result(ns, {"b64": val, "png_b64": val}) == ""
    assert ns.os.makedirs_calls == []


def test_empty_first_b64_key_falls_to_next_key(tmp_path):
    fp = m.sc_file_from_result(_ns(tmp_path), {"jpg_b64": "", "png_b64": B64})
    assert open(fp, "rb").read() == b"IMGDATA"


def test_nested_out_non_dict_b64_ignored(tmp_path):
    assert m.sc_file_from_result(_ns(tmp_path), {"out": B64}) == ""


def test_corrupt_b64_returns_empty(tmp_path):
    ns = _ns(tmp_path)
    assert m.sc_file_from_result(ns, {"b64": "!!!not-base64!!!"}) == ""


def test_corrupt_b64_leaves_no_partial_result(tmp_path):
    # decode happens inside the open() block: file may be created empty, but result is ""
    ns = _ns(tmp_path)
    assert m.sc_file_from_result(ns, {"b64": "A"}) == ""


def test_makedirs_error_returns_empty(tmp_path):
    ns = _ns(tmp_path, makedirs_error=OSError("ro"))
    assert m.sc_file_from_result(ns, {"b64": B64}) == ""
    assert list(tmp_path.iterdir()) == []


def test_strftime_error_returns_empty(tmp_path):
    ns = _ns(tmp_path)

    def bad(fmt):
        raise RuntimeError("clock")

    ns.time.strftime = bad
    assert m.sc_file_from_result(ns, {"b64": B64}) == ""


def test_write_error_returns_empty(tmp_path):
    ns = _ns(tmp_path)
    ns.os.path.join = lambda *a: str(tmp_path / "nodir" / "x.png")
    assert m.sc_file_from_result(ns, {"b64": B64}) == ""


def test_same_stamp_overwrites_same_path(tmp_path):
    ns = _ns(tmp_path)
    a = m.sc_file_from_result(ns, {"b64": B64})
    b = m.sc_file_from_result(ns, {"b64": base64.b64encode(b"NEW").decode()})
    assert a == b
    assert open(b, "rb").read() == b"NEW"


def test_missing_file_falls_back_to_b64(tmp_path):
    fp = m.sc_file_from_result(_ns(tmp_path), {"file": str(tmp_path / "gone"), "b64": B64})
    assert real_os.path.basename(fp) == "file_20240102_030405.png"


# ---- harness errors ----
def test_harness_missing_os_raises_attribute_error():
    # attribute resolution happens before the try block
    with pytest.raises(AttributeError):
        m.sc_file_from_result(types.SimpleNamespace(time=_Time()), {})


def test_harness_missing_time_raises_attribute_error():
    with pytest.raises(AttributeError):
        m.sc_file_from_result(types.SimpleNamespace(os=real_os), {})


def test_res_get_raising_is_swallowed(tmp_path):
    class Bad(dict):
        def get(self, k, d=None):
            raise RuntimeError("x")

    assert m.sc_file_from_result(_ns(tmp_path), Bad(file="a")) == ""


def test_dict_subclass_accepted(tmp_path):
    f = tmp_path / "s"
    f.write_bytes(b"x")

    class D(dict):
        pass

    assert m.sc_file_from_result(_ns(tmp_path), D(file=str(f))) == str(f)


# ---- wrapper ----
def test_wrapper_default_prefix_and_harness_module(monkeypatch):
    seen = []

    def fake_core(harness, res, prefix="file"):
        seen.append((harness, res, prefix))
        return "RET"

    monkeypatch.setattr(g, "_sc_file_from_result_core", fake_core)
    assert g._sc_file_from_result({"a": 1}) == "RET"
    assert seen == [(g, {"a": 1}, "file")]


def test_wrapper_positional_prefix_forwarded_as_keyword(monkeypatch):
    seen = []

    def fake_core(harness, res, **kw):
        seen.append((res, kw))
        return ""

    monkeypatch.setattr(g, "_sc_file_from_result_core", fake_core)
    g._sc_file_from_result(None, "img")
    g._sc_file_from_result(None, prefix="doc")
    assert seen == [(None, {"prefix": "img"}), (None, {"prefix": "doc"})]


def test_wrapper_propagates_core_result_none(monkeypatch):
    monkeypatch.setattr(g, "_sc_file_from_result_core", lambda *a, **k: None)
    assert g._sc_file_from_result({}) is None


def test_wrapper_live_with_existing_file(tmp_path):
    f = tmp_path / "live.png"
    f.write_bytes(b"x")
    assert g._sc_file_from_result({"file": str(f)}) == str(f)
    assert g._sc_file_from_result(None) == ""
    assert g._sc_file_from_result([]) == ""


def test_core_is_module_function():
    assert g._sc_file_from_result_core is m.sc_file_from_result
