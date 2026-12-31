"""Offline characterization tests for gama_decode_body.decode_body and harness wrapper g._decode_body."""
import re
import types

import pytest

import gama_decode_body as mod
import gama_harness as g


def _ns(re_mod=re):
    return types.SimpleNamespace(_re=re_mod)


def dec(raw, ct="", truncated=False, ns=None):
    return mod.decode_body(ns or _ns(), raw, content_type=ct, truncated=truncated)


# ---- input types ----
def test_str_returned_as_is():
    assert dec("héllo") == "héllo"


def test_bytes_utf8():
    assert dec("čšž".encode("utf-8")) == "čšž"


def test_bytearray():
    r = dec(bytearray("abc".encode()))
    assert r == "abc" and type(r) is str


def test_none_and_empty():
    assert dec(None) == ""
    assert dec(b"") == ""
    assert dec(bytearray()) == ""
    assert dec("") == ""


# ---- charset from content type ----
def test_header_charset_used():
    raw = "žluťoučký".encode("cp1250")
    assert dec(raw, "text/html; charset=windows-1250") == "žluťoučký"


def test_header_charset_quoted_and_case():
    raw = "ž".encode("iso-8859-2")
    assert dec(raw, 'text/html; CHARSET="ISO-8859-2"') == "ž"


def test_header_charset_overrides_utf8_attempt():
    raw = "é".encode("latin-1")
    assert dec(raw, "text/html; charset=latin-1") == "é"


def test_non_str_content_type_tolerated():
    assert dec(b"abc", None) == "abc"
    assert dec(b"abc", 123) == "abc"


# ---- meta sniffing ----
def test_meta_charset():
    raw = b'<html><head><meta charset="windows-1250"></head>' + "ž".encode("cp1250")
    assert dec(raw).endswith("ž")


def test_meta_http_equiv_charset():
    raw = b'<meta http-equiv="Content-Type" content="text/html; charset=iso-8859-2">' + "ž".encode("iso-8859-2")
    assert dec(raw).endswith("ž")


def test_xml_encoding_declaration():
    raw = b'<?xml version="1.0" encoding="iso-8859-2"?><a>' + "ž".encode("iso-8859-2") + b"</a>"
    assert "ž" in dec(raw)


def test_header_charset_precedes_meta():
    raw = b'<meta charset="utf-8">' + "ž".encode("cp1250")
    # header says cp1250 -> tried first
    assert dec(raw, "text/html; charset=cp1250").endswith("ž")


def test_meta_beyond_4096_ignored():
    raw = b"a" * 5000 + b'<meta charset="latin-1">' + "é".encode("latin-1")
    # meta ignored; utf-8 fails; cp1250 decodes é as 'é'? cp1250 0xE9 == 'é'
    assert dec(raw).endswith("é")


# ---- BOM / fallbacks ----
def test_utf8_bom_stripped():
    assert dec(b"\xef\xbb\xbfhi") == "hi"


def test_utf16_le_bom():
    assert dec(b"\xff\xfe" + "hi".encode("utf-16-le")) == "hi"


def test_utf16_be_bom():
    assert dec(b"\xfe\xff" + "hi".encode("utf-16-be")) == "hi"


def test_cp1250_fallback_when_not_utf8():
    assert dec("ž".encode("cp1250")) == "ž"


def test_invalid_bytes_fallback_never_raises():
    # 0x81 undefined in cp1250 -> falls to iso-8859-2
    r = dec(b"\x81\x8d\x8f\x90\x9d")
    assert isinstance(r, str) and len(r) == 5


# ---- truncated ----
def test_truncated_trims_partial_multibyte():
    raw = "ač".encode("utf-8")[:-1]  # cut mid-char
    assert dec(raw, truncated=True) == "a"


def test_truncated_trim_two_bytes():
    raw = "a€".encode("utf-8")[:-1]
    assert dec(raw, truncated=True) == "a"


def test_not_truncated_falls_to_cp1250():
    raw = "ač".encode("utf-8")[:-1]
    r = dec(raw, truncated=False)
    assert r == raw.decode("cp1250")


def test_truncated_single_byte_not_trimmed_to_empty():
    # len(raw) > cut required; 1 byte invalid -> falls back
    r = dec(b"\xc4", truncated=True)
    assert isinstance(r, str)


# ---- invalid charset / regex errors ----
def test_invalid_charset_name_skipped():
    assert dec("ž".encode("utf-8"), "text/html; charset=bogus-xyz") == "ž"


def test_meta_invalid_charset_skipped():
    assert dec(b'<meta charset="nope-9">abc') == '<meta charset="nope-9">abc'


class _BadRe:
    I = re.I

    def search(self, *a, **k):
        raise RuntimeError("boom")


def test_regex_errors_swallowed():
    ns = _ns(_BadRe())
    assert dec("ž".encode("utf-8"), "charset=utf-8", ns=ns) == "ž"
    assert dec("ž".encode("cp1250"), ns=ns) == "ž"


def test_missing_re_attribute_raises_before_try():
    ns = types.SimpleNamespace()  # missing _re -> eager binding raises
    with pytest.raises(AttributeError):
        dec(b"ab\xff", ns=ns)


def test_outer_failure_unconvertible_raw():
    assert dec(object(), ns=_ns()) == ""


def test_output_always_str():
    for raw in (b"\x00\xff\xfe", b"abc", bytearray(b"\xff"), None, "x"):
        assert type(dec(raw)) is str


# ---- wrapper ----
def test_wrapper_defaults():
    assert g._decode_body(b"abc") == "abc"
    assert g._decode_body(None) == ""


def test_wrapper_forwards_content_type_and_truncated(monkeypatch):
    seen = {}

    def fake(h, raw, content_type="", truncated=False):
        seen.update(h=h, raw=raw, ct=content_type, tr=truncated)
        return "X"

    monkeypatch.setattr(g, "_decode_body_core", fake)
    assert g._decode_body(b"r", content_type="text/x", truncated=True) == "X"
    assert seen["h"] is g and seen["raw"] == b"r"
    assert seen["ct"] == "text/x" and seen["tr"] is True
    assert g._decode_body(b"r", "ct2") == "X"
    assert seen["ct"] == "ct2" and seen["tr"] is False


def test_wrapper_real_behavior():
    assert g._decode_body("ž".encode("cp1250"), "text/html; charset=cp1250") == "ž"
    assert g._decode_body("ač".encode()[:-1], truncated=True) == "a"
