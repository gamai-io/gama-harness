"""Offline characterization tests for gama_ddg_html.ddg_html and its wrapper."""
import re
import types

import pytest

import gama_ddg_html as mod
import gama_harness as g


class FakeResponse:
    def __init__(self, text="", status_code=200, ok=True):
        self.text = text
        self.status_code = status_code
        self.ok = ok


class FakeRequests:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def make_harness(requests, clean=None, mark=None, regex=re):
    clean = clean or (lambda href: href)
    dead = []

    def mark_dead(tag, ttl):
        dead.append((tag, ttl))
        if mark:
            return mark(tag, ttl)
        return None

    return types.SimpleNamespace(
        _clean_href=clean,
        _mark_dead=mark_dead,
        _re=regex,
        requests=requests,
        dead=dead,
    )


FULL_HTML = """
<a class="result__a" href="https://one.example/a">One &amp; <b>α</b></a>
<a class="result__a" href="https://one.example/a">Duplicate</a>
<a class="result__a" href="/relative">Relative</a>
<a class="result__a" href="https://duckduckgo.com/y.js?u=skip">Redirect</a>
<a class="result__a" href="https://two.example/b">Two &quot;quoted&quot;</a>
<a class="result__snippet">First &amp; <em>snippet</em> č</a>
<a class="result__snippet">Second &lt;snippet&gt;</a>
<a class="result__snippet">Third</a>
"""


def test_full_html_parsing_entities_unicode_cleaning_duplicates_and_limit():
    seen = []
    requests = FakeRequests(FakeResponse(FULL_HTML))
    h = make_harness(requests, clean=lambda href: seen.append(href) or href + "?cleaned=1")

    result = mod.ddg_html(h, "  č query  ", n=8)

    assert result == [
        {"url": "https://one.example/a?cleaned=1", "title": "One & α", "snippet": "First & snippet č", "src": "ddg"},
        {"url": "https://one.example/a?cleaned=1", "title": "Duplicate", "snippet": "Second <snippet>", "src": "ddg"},
        {"url": "https://two.example/b?cleaned=1", "title": 'Two "quoted"', "snippet": "Third", "src": "ddg"},
    ]
    assert seen == [
        "https://one.example/a",
        "https://one.example/a",
        "/relative",
        "https://duckduckgo.com/y.js?u=skip",
        "https://two.example/b",
    ]
    assert len(requests.calls) == 1
    assert requests.calls[0][1]["data"] == {"q": "  č query  "}
    assert requests.calls[0][1]["timeout"] == 10


def test_full_empty_results_fall_back_to_lite_and_parse_lite_shape():
    lite = (
        '<a class="result-link" href="https://lite.example/">Lite &amp; title</a>'
        '<td class="result-snippet">Lite <b>snippet</b> ž</td>'
    )
    requests = FakeRequests(FakeResponse(""), FakeResponse(lite))
    h = make_harness(requests)

    assert mod.ddg_html(h, "q", n=8) == [
        {"url": "https://lite.example/", "title": "Lite & title", "snippet": "Lite snippet ž", "src": "ddg-lite"}
    ]
    assert [call[0] for call in requests.calls] == [
        "https://html.duckduckgo.com/html/",
        "https://lite.duckduckgo.com/lite/",
    ]


@pytest.mark.parametrize("status,ok,marked", [(202, True, True), (503, False, True), (500, True, False)])
def test_full_non_success_marks_dead_then_lite_is_attempted(status, ok, marked):
    requests = FakeRequests(FakeResponse("", status_code=status, ok=ok), FakeResponse("", status_code=503, ok=False))
    h = make_harness(requests)

    assert mod.ddg_html(h, "q", n=1) == []
    assert h.dead == ([ ("ddg", 120)] if marked else [])
    assert len(requests.calls) == 2


@pytest.mark.parametrize("error", [RuntimeError("connection"), TimeoutError("slow")])
def test_request_errors_mark_dead_and_are_swallowed(error):
    requests = FakeRequests(error, error)
    h = make_harness(requests)

    assert mod.ddg_html(h, "q", n=1) == []
    assert h.dead == [("ddg", 120)]
    assert len(requests.calls) == 2


@pytest.mark.parametrize("q", [None, "", "č ć 日本語"])
def test_query_is_forwarded_unchanged(q):
    requests = FakeRequests(FakeResponse(""), FakeResponse(""))
    h = make_harness(requests)

    assert mod.ddg_html(h, q, n=1) == []
    assert requests.calls[0][1]["data"] == {"q": q}
    assert requests.calls[1][1]["data"] == {"q": q}


@pytest.mark.parametrize("n,expected", [(0, 1), (-2, 1), (1, 1), (2, 2)])
def test_n_limits_are_applied_as_written(n, expected):
    html = "".join(
        '<a class="result__a" href="https://example.test/%d">%d</a>' % (i, i)
        for i in range(4)
    )
    requests = FakeRequests(FakeResponse(html))
    h = make_harness(requests)

    assert len(mod.ddg_html(h, "q", n=n)) == expected


def test_none_limit_is_an_exception_swallowed_for_both_endpoints():
    requests = FakeRequests(FakeResponse('<a class="result__a" href="https://x.test">x</a>'), FakeResponse(""))
    h = make_harness(requests)

    assert mod.ddg_html(h, "q", n=None) == [
        {"url": "https://x.test", "title": "x", "snippet": "", "src": "ddg"}
    ]
    assert h.dead == [("ddg", 120)]
    assert len(requests.calls) == 1


def test_clean_href_error_triggers_fallback_and_mark_dead():
    requests = FakeRequests(FakeResponse('<a class="result__a" href="https://x.test">x</a>'), FakeResponse(""))
    h = make_harness(requests, clean=lambda href: (_ for _ in ()).throw(ValueError(href)))

    assert mod.ddg_html(h, "q", n=1) == []
    assert h.dead == [("ddg", 120)]


def test_mark_dead_error_escapes_from_the_exception_handler():
    lite = '<a class="result-link" href="https://lite.test">lite</a>'
    requests = FakeRequests(FakeResponse("", status_code=503, ok=False), FakeResponse(lite))
    h = make_harness(requests, mark=lambda tag, ttl: (_ for _ in ()).throw(RuntimeError("cache")))

    with pytest.raises(RuntimeError, match="cache"):
        mod.ddg_html(h, "q", n=1)
    assert h.dead == [("ddg", 120), ("ddg", 120)]


@pytest.mark.parametrize("value", [[], {}, None])
def test_clean_href_result_shapes_do_not_escape_as_non_string_urls(value):
    requests = FakeRequests(FakeResponse('<a class="result__a" href="https://x.test">x</a>'), FakeResponse(""))
    h = make_harness(requests, clean=lambda href: value)

    assert mod.ddg_html(h, "q", n=1) == []


def test_wrapper_default_and_keyword_forwarding_preserve_core_result_shapes(monkeypatch):
    seen = []
    outputs = [[{"url": "x"}], {"shape": "dict"}, None]

    def fake_core(harness, query, n=8):
        seen.append((harness, query, n))
        return outputs.pop(0)

    monkeypatch.setattr(g, "_ddg_html_core", fake_core)

    assert g._ddg_html("default") == [{"url": "x"}]
    assert g._ddg_html("kw", n=3) == {"shape": "dict"}
    assert g._ddg_html(q="none", n=None) is None
    assert [item[1:] for item in seen] == [("default", 8), ("kw", 3), ("none", None)]
    assert all(item[0] is g.__dict__.get("sys").modules["gama_harness"] for item in seen)
