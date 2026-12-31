"""Offline characterization tests for gama_fetch_page_text_ex.fetch_page_text_ex and harness wrapper."""
import os
import sys
import types

import gama_harness as g
import gama_fetch_page_text_ex as mod

LONG = "Lorem ipsum dolor sit amet, consectetur adipiscing elit sed do. " * 3


class _Resp:
    def __init__(self, status=200, headers=None, raw=b"", trunc=False):
        self.status_code = status
        self.headers = headers or {}
        self.raw, self.trunc = raw, trunc
        self.closed = 0

    def close(self):
        self.closed += 1


def _ns(responses=None, **kw):
    """responses: list of _Resp or Exception returned by successive pinned gets."""
    calls = dict(ssrf=[], get=[], read=[], pdf=[], decode=[], html=[])
    seq = list(responses or [])

    def ssrf_check(u):
        calls["ssrf"].append(u)
        return True, "ok", ["1.2.3.4"]

    def pinned_get(u, ips, **k):
        calls["get"].append((u, ips, k))
        r = seq.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def read_limited(r, mx):
        calls["read"].append(mx)
        return r.raw, r.trunc

    def pdf(raw, limit=None):
        calls["pdf"].append((raw, limit))
        return "PDFTEXT"

    def decode(raw, ct, truncated=False):
        calls["decode"].append((raw, ct, truncated))
        return raw.decode("utf-8", "replace")

    def html(b):
        calls["html"].append(b)
        return "HTML:" + b

    ns = types.SimpleNamespace(
        _decode_body=decode, _html_to_text=html, _pdf_bytes_to_text=pdf,
        _read_limited_bytes=read_limited, _ssrf_check=ssrf_check,
        _ssrf_pinned_get=pinned_get, os=os, requests=object(),
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    ns.calls = calls
    return ns


def test_requests_none():
    assert mod.fetch_page_text_ex(_ns(requests=None), "x.com") == ("", "requests is not installed")


def test_plain_text_and_scheme_prefix_and_headers(monkeypatch):
    monkeypatch.setenv("GAMA_WEB_FETCH_TIMEOUT", "7")
    ns = _ns([_Resp(headers={"content-type": "text/plain"}, raw=("  " + LONG + "  ").encode())])
    out = mod.fetch_page_text_ex(ns, " example.com/a ", limit=50)
    assert out == (LONG[:50], "")
    u, ips, k = ns.calls["get"][0]
    assert u == "https://example.com/a" and ips == ["1.2.3.4"]
    assert k["timeout"] == 7.0 and k["stream"] is True and k["allow_redirects"] is False
    assert "User-Agent" in k["headers"] and "Accept" in k["headers"]
    assert ns.calls["read"] == [600 * 1024]


def test_http_url_kept():
    ns = _ns([_Resp(headers={"content-type": "application/json"}, raw=LONG.encode())])
    mod.fetch_page_text_ex(ns, "http://a.b/")
    assert ns.calls["ssrf"] == ["http://a.b/"]


def test_empty_url_goes_to_ssrf():
    ns = _ns(_ssrf_check=lambda u: (False, "empty", []))
    assert mod.fetch_page_text_ex(ns, None) == ("", "SSRF_BLOCK: empty ()")


def test_ssrf_block_truncates_url():
    ns = _ns(_ssrf_check=lambda u: (False, "private", []))
    url = "https://h/" + "a" * 300
    out, err = mod.fetch_page_text_ex(ns, url)
    assert out == "" and err == "SSRF_BLOCK: private (%s)" % url[:120]


def test_html_by_content_type():
    ns = _ns([_Resp(headers={"content-type": "text/html; charset=utf-8"}, raw=LONG.encode())])
    out = mod.fetch_page_text_ex(ns, "https://a/")
    assert out == ("HTML:" + LONG, "")
    assert ns.calls["decode"][0][1] == "text/html; charset=utf-8"


def test_html_sniffed_tags():
    for tag in ("<html>", "<ARTICLE>", "<main>"):
        body = tag + LONG
        ns = _ns([_Resp(headers={"content-type": "application/octet-stream"}, raw=body.encode())])
        out, err = mod.fetch_page_text_ex(ns, "https://a/")
        assert out.startswith("HTML:") and err == ""


def test_too_short():
    ns = _ns([_Resp(headers={"content-type": "text/plain"}, raw=b"  short  ")])
    assert mod.fetch_page_text_ex(ns, "https://a/") == ("", "page text too short (5 chars)")


def test_truncated_text_passed_to_decode():
    ns = _ns([_Resp(headers={"content-type": "text/plain"}, raw=LONG.encode(), trunc=True)])
    out, err = mod.fetch_page_text_ex(ns, "https://a/")
    assert err == "" and ns.calls["decode"][0][2] is True


def test_redirect_chain_revalidates_each_hop():
    r1 = _Resp(302, {"Location": "/b"})
    r2 = _Resp(301, {"location": "https://other/c"})
    r3 = _Resp(headers={"content-type": "text/plain"}, raw=LONG.encode())
    ns = _ns([r1, r2, r3])
    out, err = mod.fetch_page_text_ex(ns, "https://a/x")
    assert err == "" and out == LONG.strip()
    assert ns.calls["ssrf"] == ["https://a/x", "https://a/b", "https://other/c"]
    assert r1.closed == 1 and r2.closed == 1 and r3.closed == 1


def test_redirect_to_blocked_host():
    def chk(u):
        return (("evil" not in u), "internal", ["1.1.1.1"])
    ns = _ns([_Resp(307, {"Location": "http://evil/"})], _ssrf_check=chk)
    assert mod.fetch_page_text_ex(ns, "https://a/") == ("", "SSRF_BLOCK: internal (http://evil/)")


def test_redirect_without_location():
    ns = _ns([_Resp(308, {})])
    assert mod.fetch_page_text_ex(ns, "https://a/") == ("", "HTTP 308 without Location")


def test_too_many_redirects():
    ns = _ns([_Resp(302, {"Location": "/n"}) for _ in range(6)])
    assert mod.fetch_page_text_ex(ns, "https://a/") == ("", "too many redirects")
    assert len(ns.calls["get"]) == 6


def test_http_error_status():
    r = _Resp(404)
    ns = _ns([r])
    assert mod.fetch_page_text_ex(ns, "https://a/") == ("", "HTTP 404")
    assert r.closed == 1


def test_close_exception_ignored():
    class Bad(_Resp):
        def close(self):
            raise RuntimeError("x")
    ns = _ns([Bad(500)])
    assert mod.fetch_page_text_ex(ns, "https://a/") == ("", "HTTP 500")


def test_pinned_fetch_exception():
    ns = _ns([TimeoutError("t" * 300)])
    out, err = mod.fetch_page_text_ex(ns, "https://a/")
    assert out == "" and err == "pinned fetch failed: " + "t" * 120


def test_pdf_by_content_type(monkeypatch):
    monkeypatch.setenv("GAMA_WEB_PDF_MAX_BYTES", "1000")
    ns = _ns([_Resp(headers={"content-type": "application/pdf"}, raw=b"%PDF-1.4 data")])
    assert mod.fetch_page_text_ex(ns, "https://a/f", limit=99) == ("PDFTEXT", "")
    assert ns.calls["pdf"] == [(b"%PDF-1.4 data", 99)]
    assert ns.calls["read"] == [1000]


def test_pdf_by_extension_with_query_default_max(monkeypatch):
    monkeypatch.delenv("GAMA_WEB_PDF_MAX_BYTES", raising=False)
    ns = _ns([_Resp(headers={"content-type": "application/octet-stream"}, raw=b"junk")])
    assert mod.fetch_page_text_ex(ns, "https://a/F.PDF?x=1")[0] == "PDFTEXT"
    assert ns.calls["read"] == [8 * 1024 * 1024]


def test_pdf_magic_without_hint():
    ns = _ns([_Resp(headers={"content-type": "text/plain"}, raw=b"%PDF-1.7")])
    assert mod.fetch_page_text_ex(ns, "https://a/x")[0] == "PDFTEXT"
    assert ns.calls["read"] == [600 * 1024]


def test_pdf_bad_env_falls_back(monkeypatch):
    monkeypatch.setenv("GAMA_WEB_PDF_MAX_BYTES", "abc")
    ns = _ns([_Resp(headers={"content-type": "application/pdf"}, raw=b"%PDF")])
    mod.fetch_page_text_ex(ns, "https://a/")
    assert ns.calls["read"] == [8 * 1024 * 1024]


def test_pdf_extraction_failed():
    ns = _ns([_Resp(headers={"content-type": "application/pdf"}, raw=b"%PDF")],
             _pdf_bytes_to_text=lambda raw, limit=None: "")
    assert mod.fetch_page_text_ex(ns, "https://a/") == ("", "PDF text extraction failed")


def test_pdf_truncated(monkeypatch):
    monkeypatch.setenv("GAMA_WEB_PDF_MAX_BYTES", "2048")
    ns = _ns([_Resp(headers={"content-type": "application/pdf"}, raw=b"%PDF", trunc=True)])
    assert mod.fetch_page_text_ex(ns, "https://a/") == ("", "PDF truncated (max 2048 bytes)")
    assert ns.calls["pdf"] == []


def test_default_limit_3500():
    big = ("word " * 2000).encode()
    ns = _ns([_Resp(headers={"content-type": "text/plain"}, raw=big)])
    out, err = mod.fetch_page_text_ex(ns, "https://a/")
    assert len(out) == 3500 and err == ""


def test_wrapper_forwards(monkeypatch):
    seen = []

    def fake(h, u, limit=3500):
        seen.append((h, u, limit))
        return ("t", "")

    monkeypatch.setattr(g, "_fetch_page_text_ex_core", fake)
    assert g._fetch_page_text_ex("u") == ("t", "")
    assert g._fetch_page_text_ex("v", limit=9) == ("t", "")
    assert g._fetch_page_text_ex("w", 5) == ("t", "")
    assert [(u, n) for _, u, n in seen] == [("u", 3500), ("v", 9), ("w", 5)]
    assert seen[0][0] is sys.modules[g.__name__]
