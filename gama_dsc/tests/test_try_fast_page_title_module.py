"""Offline characterization tests for gama_try_fast_page_title.try_fast_page_title and the harness wrapper."""
import re
import sys
import types
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_page_title import try_fast_page_title  # noqa: E402

URL = "https://example.com/a"
Q = "otvori " + URL + " i reci naslov"


class Resp:
    def __init__(self, html="", status=200, headers=None):
        self.html = html if isinstance(html, bytes) else html.encode("utf-8")
        self.status = status
        self.headers = headers or {}
        self.read_n = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        self.read_n = n
        return self.html


class Env:
    def __init__(self, script=None, ssrf=None):
        self.logs = []
        self.script = list(script or [])  # items: Resp or Exception
        self.opened = []  # (url, headers, timeout)
        self.ssrf_calls = []
        self.ssrf = ssrf or (lambda u: (True, "ok", []))
        self.handlers = []
        self.clock = [100.0]


def make_h(env):
    def tick():
        env.clock[0] += 0.25
        return env.clock[0]

    class Request:
        def __init__(self, url, headers=None):
            self.url = url
            self.headers = headers or {}

    class Opener:
        def open(self, req, timeout=None):
            env.opened.append((req.url, req.headers, timeout))
            item = env.script.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

    def build_opener(*handlers):
        env.handlers.extend(handlers)
        return Opener()

    request = types.SimpleNamespace(Request=Request, build_opener=build_opener,
                                    HTTPRedirectHandler=urllib.request.HTTPRedirectHandler)
    fake_urllib = types.SimpleNamespace(request=request, parse=urllib.parse, error=urllib.error)

    def ssrf(u):
        env.ssrf_calls.append(u)
        return env.ssrf(u)

    return types.SimpleNamespace(_re=re, _ssrf_check=ssrf, log=env.logs.append,
                                 time=types.SimpleNamespace(time=tick), urllib=fake_urllib)


def run(text, script=None, ssrf=None):
    env = Env(script, ssrf)
    return try_fast_page_title(make_h(env), text), env


def test_ok_basic_shape():
    r, env = run(Q, [Resp("<html><title>Hello</title><body>Body text</body></html>")])
    assert r["ok"] is True and r["engine"] == "web" and r["fastpath"] == "page_title"
    assert r["steps"] == 1 and r["verified"] is True
    assert r["trajectory"] == [dict(tool="web_fetch", args=dict(url=URL), ok=True)]
    assert "`%s` (HTTP 200)" % URL in r["say"]
    assert "- **Naslov:** **Hello**" in r["say"]
    assert "Body text" in r["say"]
    assert any(l.startswith("PAGE_TITLE_FAST_V1 %s status=200 ms=" % URL) for l in env.logs)


def test_request_headers_timeout_and_read_limit():
    resp = Resp("<title>x</title>")
    _, env = run(Q, [resp])
    url, headers, timeout = env.opened[0]
    assert url == URL
    assert headers == {"User-Agent": "Mozilla/5.0 (GAMA harness)"}
    assert timeout == 12
    assert resp.read_n == 300 * 1024
    assert env.handlers and env.handlers[0].__name__ == "_NoRedirect"


def test_noredirect_handler_returns_none():
    _, env = run(Q, [Resp("<title>x</title>")])
    assert env.handlers[0]().redirect_request(None, None, 302, "", {}, "http://x") is None


@pytest.mark.parametrize("text", [None, "", "short", "x" * 301 + " https://a.com naslov"])
def test_length_gate(text):
    r, env = run(text, [Resp("<title>x</title>")])
    assert r is None and env.opened == []


def test_length_boundaries():
    pad = "naslov https://a.co/" + "a" * (300 - len("naslov https://a.co/"))
    assert len(pad) == 300
    r, _ = run(pad, [Resp("<title>T</title>")])
    assert r is not None
    r, _ = run(pad + "a", [Resp("<title>T</title>")])
    assert r is None


def test_no_url_gate():
    r, env = run("otvori stranicu i reci naslov", [Resp("<title>x</title>")])
    assert r is None and env.ssrf_calls == []


def test_no_intent_gate():
    r, env = run("hello " + URL + " ok", [Resp("<title>x</title>")])
    assert r is None and env.ssrf_calls == []


@pytest.mark.parametrize("kw", ["screenshot", "snimak", "slika", "klikni", "popuni", "prijavi",
                                "login", "forma", "preuzmi", "download"])
def test_negative_gate_ui(kw):
    r, env = run("otvori %s naslov %s" % (URL, kw), [Resp("<title>x</title>")])
    assert r is None and env.opened == []


@pytest.mark.parametrize("kw", ["napisi", "napiši", "napravi", "sacuvaj", "sačuvaj", "spremi", "kreiraj",
                                "upisi", "upiši", "a.py", "b.json", "c.txt", "fajl", "file", "skript", "program"])
def test_negative_gate_write(kw):
    r, env = run("otvori %s naslov %s" % (URL, kw), [Resp("<title>x</title>")])
    assert r is None and env.opened == []


@pytest.mark.parametrize("kw", ["naslov", "title", "šta piše", "sta pise", "sadržaj", "sadrzaj",
                                "procitaj", "pročitaj", "otvori", "TITLE"])
def test_intent_keywords(kw):
    r, _ = run("molim %s %s" % (kw, URL), [Resp("<title>x</title>")])
    assert r is not None


def test_url_trailing_punct_stripped():
    r, env = run("otvori (%s). naslov" % URL, [Resp("<title>x</title>")])
    assert env.opened[0][0] == URL
    assert r["trajectory"][0]["args"]["url"] == URL


def test_ssrf_reject_initial_logs_and_none():
    r, env = run(Q, [Resp("<title>x</title>")], ssrf=lambda u: (False, "private", []))
    assert r is None and env.opened == []
    assert env.logs == ["PAGE_TITLE_FAST_V1 ssrf_block %s (private)" % URL]


def test_ssrf_check_raises_returns_none():
    def boom(u):
        raise RuntimeError("x")
    r, env = run(Q, [Resp("<title>x</title>")], ssrf=boom)
    assert r is None and env.opened == [] and env.logs == []


def test_redirect_hop_blocked():
    def ssrf(u):
        return (False, "internal", []) if "evil" in u else (True, "ok", [])
    r, env = run(Q, [Resp("", 302, {"Location": "http://evil.local/x"}), Resp("<title>x</title>")], ssrf=ssrf)
    assert r is None
    assert [o[0] for o in env.opened] == [URL]
    assert "PAGE_TITLE_FAST_V1 redirect blocked http://evil.local/x (internal)" in env.logs


def test_redirect_status_follows_with_urljoin():
    r, env = run(Q, [Resp("", 301, {"Location": "/b"}), Resp("<title>Final</title>", 200)])
    assert [o[0] for o in env.opened] == [URL, "https://example.com/b"]
    assert env.ssrf_calls == [URL, URL, "https://example.com/b"]
    assert "**Final**" in r["say"]
    assert r["trajectory"][0]["args"]["url"] == URL


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
def test_redirect_via_httperror(code):
    he = urllib.error.HTTPError(URL, code, "m", {"Location": "https://example.org/z"}, None)
    r, env = run(Q, [he, Resp("<title>Z</title>")])
    assert [o[0] for o in env.opened] == [URL, "https://example.org/z"]
    assert r is not None and "**Z**" in r["say"]


def test_redirect_missing_location_status():
    r, _ = run(Q, [Resp("", 302, {})])
    assert r is None


def test_redirect_missing_location_httperror():
    r, _ = run(Q, [urllib.error.HTTPError(URL, 302, "m", {}, None)])
    assert r is None


def test_too_many_redirects_falls_through_empty_html():
    script = [Resp("", 302, {"Location": "/n%d" % i}) for i in range(4)]
    r, env = run(Q, script)
    assert len(env.opened) == 4
    assert r is None


@pytest.mark.parametrize("code", [404, 500, 403])
def test_httperror_other_returns_none(code):
    r, _ = run(Q, [urllib.error.HTTPError(URL, code, "m", {}, None)])
    assert r is None


@pytest.mark.parametrize("exc", [TimeoutError("t"), urllib.error.URLError("down"), OSError("x"), ValueError("v")])
def test_network_errors_return_none(exc):
    r, _ = run(Q, [exc])
    assert r is None


def test_status_missing_defaults_200():
    resp = Resp("<title>x</title>")
    del resp.status
    r, _ = run(Q, [resp])
    assert "(HTTP 200)" in r["say"]


def test_status_other_code_reported():
    r, _ = run(Q, [Resp("<title>x</title>", 203)])
    assert "(HTTP 203)" in r["say"]


def test_title_whitespace_collapsed_and_case():
    r, _ = run(Q, [Resp("<TITLE lang='x'>  A \n\t B   C </TITLE>")])
    assert "**A B C**" in r["say"]


def test_title_entities_not_decoded():
    r, _ = run(Q, [Resp("<title>Tom &amp; Jerry</title>")])
    assert "**Tom &amp; Jerry**" in r["say"]


def test_title_utf8_decoded_and_invalid_replaced():
    r, _ = run(Q, [Resp("<title>Čćž šđ</title>".encode("utf-8"))])
    assert "**Čćž šđ**" in r["say"]
    r, _ = run(Q, [Resp(b"<title>a\xffb</title>")])
    assert "a�b" in r["say"]


def test_no_title_uses_body_and_placeholder():
    r, _ = run(Q, [Resp("<html><body><p>Only body</p></body></html>")])
    assert "(nema title taga)" in r["say"]
    assert "Only body" in r["say"]


def test_empty_title_tag_with_body():
    r, _ = run(Q, [Resp("<title>  </title><p>txt</p>")])
    assert "(nema title taga)" in r["say"]


def test_title_only_body_contains_title_text():
    r, _ = run(Q, [Resp("<title>T</title>")])
    assert "**Tekst (početak):** T" in r["say"]


def test_script_style_stripped_from_body():
    html = "<title>T</title><script>var a=1;</script><style>.x{}</style><p>Visible</p>"
    r, _ = run(Q, [Resp(html)])
    assert "var a" not in r["say"] and ".x{}" not in r["say"]
    assert "Visible" in r["say"]


def test_body_truncated_to_280_in_say():
    r, _ = run(Q, [Resp("<title>T</title><p>" + "a" * 1000 + "</p>")])
    tail = r["say"].split("**Tekst (početak):** ")[1]
    assert tail == "T " + "a" * 278


def test_no_content_returns_none():
    r, env = run(Q, [Resp("")])
    assert r is None and env.logs == []
    r, _ = run(Q, [Resp("<html><script>x</script></html>")])
    assert r is None
    r, _ = run(Q, [Resp("<title></title>")])
    assert r is None


def test_outer_exception_logged_and_none():
    env = Env([Resp("<title>x</title>")])
    h = make_h(env)

    def bad():
        raise RuntimeError("clock")
    h.time = types.SimpleNamespace(time=bad)
    assert try_fast_page_title(h, Q) is None
    assert env.logs == ["PAGE_TITLE_FAST_V1 greska: clock"]


def test_error_log_truncated_to_120():
    env = Env([Resp("<title>x</title>")])
    h = make_h(env)

    def bad():
        raise RuntimeError("e" * 500)
    h.time = types.SimpleNamespace(time=bad)
    try_fast_page_title(h, Q)
    assert env.logs == ["PAGE_TITLE_FAST_V1 greska: " + "e" * 120]


def test_ms_in_log_computed():
    _, env = run(Q, [Resp("<title>x</title>")])
    assert env.logs[-1] == "PAGE_TITLE_FAST_V1 %s status=200 ms=250" % URL


def test_wrapper_forwarding_source():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert "from gama_try_fast_page_title import try_fast_page_title as try_fast_page_title_core" in src
    assert re.search(r"def try_fast_page_title\(text\):\n\s+return try_fast_page_title_core\(sys\.modules\[__name__\], text\)", src)
