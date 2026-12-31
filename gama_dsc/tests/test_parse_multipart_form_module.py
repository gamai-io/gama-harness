"""Offline characterization tests for gama_parse_multipart_form and its wrapper."""
import io
import types

import gama_harness as g
import gama_parse_multipart_form as m

B = "XBOUND"
CT = "multipart/form-data; boundary=" + B


class _OS:
    def __init__(self, env=None):
        self.environ = dict(env or {})


def _ns(env=None):
    return types.SimpleNamespace(os=_OS(env))


def _body(parts):
    out = b""
    for disp, extra, payload in parts:
        out += ("--%s\r\nContent-Disposition: %s\r\n" % (B, disp)).encode()
        if extra:
            out += extra.encode() + b"\r\n"
        out += b"\r\n" + payload + b"\r\n"
    return out + ("--%s--\r\n" % B).encode()


def _call(body, ct=CT, clen="auto", max_bytes=None, env=None):
    headers = {"Content-Type": ct}
    if clen == "auto":
        clen = len(body)
    if clen is not None:
        headers["Content-Length"] = str(clen)
    return m.parse_multipart_form(_ns(env), headers, io.BytesIO(body), max_bytes=max_bytes)


def test_missing_boundary():
    assert _call(b"x", ct="multipart/form-data") == (None, "nema boundary")
    assert _call(b"x", ct="") == (None, "nema boundary")
    assert _call(b"x", ct="multipart/form-data; boundary=") == (None, "nema boundary")


def test_boundary_extracted_with_trailing_params_and_spaces():
    body = _body([('form-data; name="a"', None, b"1")])
    fields, err = _call(body, ct="multipart/form-data; boundary= %s ;charset=utf-8" % B)
    assert err is None
    assert fields == {"a": "1"}


def test_empty_body():
    assert _call(b"", clen=None) == (None, "prazan body")
    assert _call(b"abc", clen=0) == (None, "prazan body")
    assert _call(b"abc", clen=-5) == (None, "prazan body")


def test_bad_content_length_returns_error_string():
    fields, err = _call(b"abc", clen="notint")
    assert fields is None
    assert isinstance(err, str) and err


def test_fields_and_files():
    body = _body([
        ('form-data; name="title"', None, "čšž".encode("utf-8")),
        ('form-data; name="up"; filename="a.txt"', "Content-Type: text/plain", b"hello"),
        ('form-data; name="bin"; filename="b.bin"', "Content-Type: application/octet-stream", b"\x00\x01\x02"),
    ])
    fields, err = _call(body)
    assert err is None
    assert fields["title"] == "čšž"
    assert fields["up"] == {"filename": "a.txt", "data": b"hello", "content_type": "text/plain"}
    assert fields["bin"]["filename"] == "b.bin"
    assert fields["bin"]["data"] == b"\x00\x01\x02"
    assert fields["bin"]["content_type"] == "application/octet-stream"
    assert list(fields) == ["title", "up", "bin"]


def test_part_without_name_skipped_and_duplicate_last_wins():
    body = _body([
        ("form-data", None, b"anon"),
        ('form-data; name="k"', None, b"one"),
        ('form-data; name="k"', None, b"two"),
    ])
    fields, err = _call(body)
    assert err is None
    assert fields == {"k": "two"}


def test_file_default_content_type():
    body = _body([('form-data; name="f"; filename="x"', None, b"d")])
    fields, _ = _call(body)
    assert fields["f"]["content_type"] == "text/plain"


def test_not_multipart():
    fields, err = m.parse_multipart_form(
        _ns(), {"Content-Type": "text/plain; boundary=" + B, "Content-Length": "3"}, io.BytesIO(b"abc"))
    assert (fields, err) == (None, "nije multipart")


def test_max_bytes_custom_limit():
    body = _body([('form-data; name="a"', None, b"1")])
    n = len(body)
    assert _call(body, max_bytes=n - 1) == (None, "fajl prevelik (max %d B)" % (n - 1))
    fields, err = _call(body, max_bytes=n)
    assert err is None and fields == {"a": "1"}
    fields, err = _call(body, max_bytes=str(n))
    assert err is None


def test_max_bytes_zero_is_explicit_not_default():
    body = _body([('form-data; name="a"', None, b"1")])
    assert _call(body, max_bytes=0) == (None, "fajl prevelik (max 0 B)")


def test_max_bytes_none_uses_env_then_default():
    body = _body([('form-data; name="a"', None, b"1")])
    assert _call(body, env={"GAMA_UPLOAD_MAX_BYTES": "5"}) == (None, "fajl prevelik (max 5 B)")
    fields, err = _call(body, env={})
    assert err is None and fields == {"a": "1"}
    # explicit max_bytes overrides env
    fields, err = _call(body, max_bytes=10_000, env={"GAMA_UPLOAD_MAX_BYTES": "5"})
    assert err is None


def test_bad_max_bytes_error_string():
    fields, err = _call(b"abc", max_bytes="zzz")
    assert fields is None and isinstance(err, str)


def test_truncated_rfile_does_not_crash():
    body = _body([('form-data; name="a"', None, b"1")])
    fields, err = m.parse_multipart_form(
        _ns(), {"Content-Type": CT, "Content-Length": str(len(body) + 50)}, io.BytesIO(body))
    assert (fields is None) == (err is not None)
    assert fields is None or isinstance(fields, dict)


def test_reader_exception_returns_error():
    class Bad:
        def read(self, n):
            raise IOError("boom")

    assert m.parse_multipart_form(_ns(), {"Content-Type": CT, "Content-Length": "5"}, Bad()) == (None, "boom")


def test_reads_exactly_content_length():
    body = _body([('form-data; name="a"', None, b"1")])
    r = io.BytesIO(body + b"TRAILING")
    fields, err = m.parse_multipart_form(_ns(), {"Content-Type": CT, "Content-Length": str(len(body))}, r)
    assert err is None and fields == {"a": "1"}
    assert r.read() == b"TRAILING"


def test_result_shapes():
    ok = _call(_body([('form-data; name="a"', None, b"1")]))
    assert isinstance(ok, tuple) and len(ok) == 2 and isinstance(ok[0], dict) and ok[1] is None
    bad = _call(b"x", ct="")
    assert bad[0] is None and isinstance(bad[1], str)


def test_wrapper_default_max_bytes_none(monkeypatch):
    calls = []

    def fake(h, headers, rfile, max_bytes=None):
        calls.append((h, headers, rfile, max_bytes))
        return "r"

    monkeypatch.setattr(g, "_parse_multipart_form_core", fake)
    assert g._parse_multipart_form("H", "R") == "r"
    assert calls[0][0] is g.sys.modules[g.__name__]
    assert calls[0][1:] == ("H", "R", None)


def test_wrapper_forwards_keyword_and_positional(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_parse_multipart_form_core",
                        lambda h, hd, rf, max_bytes=None: calls.append(max_bytes) or "x")
    g._parse_multipart_form("H", "R", max_bytes=7)
    g._parse_multipart_form("H", "R", 9)
    assert calls == [7, 9]


def test_wrapper_end_to_end_limit():
    body = _body([('form-data; name="a"', None, b"1")])
    headers = {"Content-Type": CT, "Content-Length": str(len(body))}
    assert g._parse_multipart_form(headers, io.BytesIO(body), max_bytes=1) == (None, "fajl prevelik (max 1 B)")
    fields, err = g._parse_multipart_form(headers, io.BytesIO(body), max_bytes=len(body))
    assert err is None and fields == {"a": "1"}
