"""Offline characterization tests for gama_fetch_pdf_text and its harness wrapper."""
import os
import sys
import types
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_fetch_pdf_text import fetch_pdf_text  # noqa: E402

_MISSING = object()


class Response:
    def __init__(self, status_code=200, headers=None, close_error=None):
        self.status_code = status_code
        self.headers = headers if headers is not None else {}
        self.close_calls = 0
        self.close_error = close_error

    def close(self):
        self.close_calls += 1
        if self.close_error:
            raise self.close_error


def make_h(*, ssrf=None, get=None, read=None, convert=_MISSING, environ=None, requests=True):
    """Build the six names fetched from the harness at call time."""
    calls = {"ssrf": [], "get": [], "read": [], "convert": []}

    def check(url):
        calls["ssrf"].append(url)
        if isinstance(ssrf, Exception):
            raise ssrf
        return ssrf if ssrf is not None else (True, "", ["203.0.113.7"])

    def pinned_get(url, ips, **kwargs):
        calls["get"].append((url, ips, kwargs))
        if isinstance(get, Exception):
            raise get
        return get

    def limited(response, maximum):
        calls["read"].append((response, maximum))
        if isinstance(read, Exception):
            raise read
        return read if read is not None else (b"%PDF-1.7 fake", False)

    def to_text(raw, limit=None):
        calls["convert"].append((raw, limit))
        if isinstance(convert, Exception):
            raise convert
        return "extracted" if convert is _MISSING else convert

    h = types.SimpleNamespace(
        _pdf_bytes_to_text=to_text,
        _read_limited_bytes=limited,
        _ssrf_check=check,
        _ssrf_pinned_get=pinned_get,
        os=types.SimpleNamespace(environ=os.environ if environ is None else environ),
        requests=object() if requests else None,
    )
    h.calls = calls
    return h


def test_missing_requests_and_url_variants_return_empty_without_network():
    for url in (None, "", "   "):
        h = make_h(requests=False)
        assert fetch_pdf_text(h, url) == ""
        assert h.calls["ssrf"] == []
        assert h.calls["get"] == []


@pytest.mark.parametrize(
    "url, expected_url, limit",
    [
        ("example.test/a.pdf", "https://example.test/a.pdf", 6000),
        ("  https://example.test/δ  ", "https://example.test/δ", None),
        ("https://example.test/a.pdf", "https://example.test/a.pdf", -9),
    ],
)
def test_url_normalization_and_limit_forwarding(url, expected_url, limit):
    response = Response(headers={"content-type": "application/pdf"})
    h = make_h(get=response, convert={"text": "ok"})

    assert fetch_pdf_text(h, url, limit=limit) == {"text": "ok"}
    assert h.calls["ssrf"] == [expected_url]
    get_url, ips, kwargs = h.calls["get"][0]
    assert get_url == expected_url and ips == ["203.0.113.7"]
    assert kwargs == {
        "headers": {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        "timeout": 8.0,
        "allow_redirects": False,
        "stream": True,
    }
    assert h.calls["convert"] == [(b"%PDF-1.7 fake", limit)]


def test_ssrf_deny_returns_empty_and_does_not_fetch():
    h = make_h(ssrf=(False, "private address", ["127.0.0.1"]))
    assert fetch_pdf_text(h, "https://example.test/a.pdf") == ""
    assert h.calls["get"] == []


def test_ssrf_error_is_not_swallowed():
    h = make_h(ssrf=RuntimeError("dns checker failed"))
    with pytest.raises(RuntimeError, match="dns checker failed"):
        fetch_pdf_text(h, "https://example.test/a.pdf")


def test_pinned_get_error_returns_empty():
    h = make_h(get=TimeoutError("socket timed out"))
    assert fetch_pdf_text(h, "https://example.test/a.pdf") == ""
    assert h.calls["ssrf"] == ["https://example.test/a.pdf"]


@pytest.mark.parametrize("status", [300, 400, 404, 500])
def test_non_success_status_returns_empty_and_closes(status):
    response = Response(status_code=status)
    h = make_h(get=response)
    assert fetch_pdf_text(h, "https://example.test/a.pdf") == ""
    assert response.close_calls == 1
    assert h.calls["read"] == []


@pytest.mark.parametrize(
    "response, expected",
    [
        (Response(status_code=302, headers={}), ""),
        (Response(status_code=302, headers={"Location": ""}), ""),
    ],
)
def test_redirect_without_location_returns_empty(response, expected):
    h = make_h(get=response)
    assert fetch_pdf_text(h, "https://example.test/a.pdf") == expected
    assert response.close_calls == 1


def test_redirects_are_ssrf_checked_and_relative_location_is_joined():
    first = Response(status_code=302, headers={"Location": "/next"})
    second = Response(headers={"content-type": "application/pdf"})
    h = make_h(get=None)
    sequence = iter([first, second])
    h._ssrf_pinned_get = lambda url, ips, **kwargs: next(sequence)
    h.calls["get"] = []

    assert fetch_pdf_text(h, "https://example.test/start") == "extracted"
    assert first.close_calls == 1 and second.close_calls == 1
    assert h.calls["ssrf"] == ["https://example.test/start", "https://example.test/next"]


def test_more_than_six_redirect_hops_returns_empty():
    responses = [Response(status_code=302, headers={"Location": "/again"}) for _ in range(7)]
    h = make_h()
    sequence = iter(responses)
    h._ssrf_pinned_get = lambda url, ips, **kwargs: next(sequence)

    assert fetch_pdf_text(h, "https://example.test/start") == ""
    assert len(h.calls["ssrf"]) == 6
    assert all(r.close_calls == 1 for r in responses[:6])


def test_pdf_detection_accepts_pdf_content_type_or_pdf_suffix():
    for headers, url in (
        ({"content-type": "application/pdf; charset=binary"}, "https://example.test/file"),
        ({"content-type": "text/plain"}, "https://example.test/file.pdf?download=1"),
    ):
        response = Response(headers=headers)
        h = make_h(get=response)
        assert fetch_pdf_text(h, url) == "extracted"
        assert response.close_calls == 1


def test_non_pdf_payload_is_rejected_before_conversion():
    response = Response(headers={"content-type": "text/plain"})
    h = make_h(get=response, read=(b"not a pdf", False))
    assert fetch_pdf_text(h, "https://example.test/file") == ""
    assert h.calls["convert"] == []


@pytest.mark.parametrize("read_result", [(b"%PDF", True), (b"", False)])
def test_truncated_or_empty_bytes_return_empty(read_result):
    response = Response(headers={"content-type": "application/pdf"})
    h = make_h(get=response, read=read_result)
    assert fetch_pdf_text(h, "https://example.test/file") == ""
    assert h.calls["convert"] == []


def test_pdf_max_bytes_environment_value_is_used_and_invalid_value_falls_back(monkeypatch):
    response = Response(headers={"content-type": "application/pdf"})
    h = make_h(get=response, environ={"GAMA_WEB_PDF_MAX_BYTES": "1234"})
    assert fetch_pdf_text(h, "https://example.test/file") == "extracted"
    assert h.calls["read"][0][1] == 1234

    response = Response(headers={"content-type": "application/pdf"})
    h = make_h(get=response, environ={"GAMA_WEB_PDF_MAX_BYTES": "bad"})
    assert fetch_pdf_text(h, "https://example.test/file") == "extracted"
    assert h.calls["read"][0][1] == 8 * 1024 * 1024
    monkeypatch.setenv("GAMA_WEB_FETCH_TIMEOUT", "2.5")


def test_timeout_environment_is_float_and_close_errors_are_ignored(monkeypatch):
    monkeypatch.setenv("GAMA_WEB_FETCH_TIMEOUT", "2.5")
    response = Response(headers={"content-type": "application/pdf"}, close_error=RuntimeError("close"))
    h = make_h(get=response)
    assert fetch_pdf_text(h, "https://example.test/file") == "extracted"
    assert h.calls["get"][0][2]["timeout"] == 2.5


@pytest.mark.parametrize("failure", [ValueError("read"), ValueError("convert")])
def test_read_and_conversion_errors_propagate(failure):
    response = Response(headers={"content-type": "application/pdf"})
    if str(failure) == "read":
        h = make_h(get=response, read=failure)
    else:
        h = make_h(get=response, convert=failure)
    with pytest.raises(ValueError, match=str(failure)):
        fetch_pdf_text(h, "https://example.test/file")


@pytest.mark.parametrize("converted", [None, {"ok": True}, "text"])
def test_converter_result_shape_is_returned_unchanged(converted):
    response = Response(headers={"content-type": "application/pdf"})
    h = make_h(get=response, convert=converted)
    result = fetch_pdf_text(h, "https://example.test/file")
    if converted is None:
        assert result is None
    else:
        assert result == converted


def test_harness_wrapper_default_limit_and_keyword_forwarding(monkeypatch):
    import gama_harness

    seen = []

    def fake_core(harness, url, limit=6000):
        seen.append((harness, url, limit))
        return {"url": url, "limit": limit}

    monkeypatch.setattr(gama_harness, "_fetch_pdf_text_core", fake_core)
    assert gama_harness._fetch_pdf_text("https://example.test/a.pdf") == {
        "url": "https://example.test/a.pdf", "limit": 6000
    }
    assert gama_harness._fetch_pdf_text("https://example.test/b.pdf", limit=-4) == {
        "url": "https://example.test/b.pdf", "limit": -4
    }
    assert seen == [
        (gama_harness, "https://example.test/a.pdf", 6000),
        (gama_harness, "https://example.test/b.pdf", -4),
    ]
