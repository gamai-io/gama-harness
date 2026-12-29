"""web_fetch PDF/UTF-8/readability + web_search loose fallback."""
import pytest

import gama_harness as g


class FakeResp:
    def __init__(self, status_code=200, headers=None, chunks=None, encoding="ISO-8859-1", text=""):
        self.status_code = status_code
        self.headers = headers or {}
        self._chunks = list(chunks or [])
        self.encoding = encoding
        self.text = text
        self.closed = False
        self.ok = 200 <= status_code < 400

    def iter_content(self, n=65536):
        for ch in self._chunks:
            yield ch

    def close(self):
        self.closed = True


def test_decode_body_charsets_and_bom():
    s = "čćžšđ ĆČŽŠĐ"
    assert g._decode_body(s.encode("utf-8"), "text/html; charset=utf-8") == s
    # no header charset + no meta -> UTF-8 must win (not requests ISO-8859-1 default)
    assert g._decode_body(s.encode("utf-8"), "text/html") == s
    meta_html = ('<html><head><meta charset="utf-8"></head><body>' + s + "</body></html>").encode("utf-8")
    assert s in g._decode_body(meta_html, "text/html")
    assert g._decode_body(s.encode("cp1250"), "text/html; charset=windows-1250") == s
    assert g._decode_body(s.encode("utf-8-sig"), "text/plain") == "\ufeff" + s or g._decode_body(s.encode("utf-8-sig"), "text/plain").endswith(s)
    # bogus charset falls back safely
    out = g._decode_body(s.encode("utf-8"), "text/html; charset=no-such-charset")
    assert out == s
    assert g._decode_body(b"", "text/html") == ""


def test_html_to_text_readability_and_entities():
    html = ("<html><head><title>Naslov &amp; Test</title><script>bad()</script></head><body>"
            "<nav>MENI</nav><header>HEAD</header><main><article><h1>Vijest</h1>"
            "<p>Tekst &amp; &quot;citat&quot; &#269; i još malo teksta da bude dovoljno dugačko.</p>"
            "<p>Drugi pasus sa <b>bold</b> tekstom.</p></article></main>"
            "<footer>FOOT</footer><form>FORMA</form></body></html>")
    txt = g._html_to_text(html)
    assert "Naslov & Test" in txt
    assert "Vijest" in txt
    assert 'Tekst & "citat" č' in txt
    assert "bold" in txt
    assert "MENI" not in txt and "HEAD" not in txt and "FOOT" not in txt and "FORMA" not in txt
    # short/article-less page whose content lives in a form falls back to full text
    long_form = "Ovo je stvarni sadrzaj stranice koji je u formi i mora ostati vidljiv korisniku. " * 2
    txt2 = g._html_to_text("<html><body><form><p>%s</p></form></body></html>" % long_form)
    assert "stvarni sadrzaj stranice" in txt2


def test_read_limited_text_is_utf8_aware():
    r = FakeResp(chunks=["čćžš".encode("utf-8")], encoding="ISO-8859-1")
    assert g._read_limited_text(r, 1024) == "čćžš"


def test_fetch_page_text_ex_pdf_and_truncation(monkeypatch):
    seen = []

    def fake_pin(url, ips, **kw):
        seen.append(url)
        return FakeResp(headers={"content-type": "application/pdf"}, chunks=[b"%PDF-1.4 fake"])

    monkeypatch.setattr(g, "_ssrf_check", lambda u: (True, "", ["93.184.216.34"]))
    monkeypatch.setattr(g, "_ssrf_pinned_get", fake_pin)
    monkeypatch.setattr(g, "_pdf_bytes_to_text",
                        lambda b, limit=6000, min_chars=40: "PDF TEKST " * 30 if b.startswith(b"%PDF") else "")
    txt, err = g._fetch_page_text_ex("https://example.test/doc.pdf", limit=500)
    assert err == "" and "PDF TEKST" in txt and len(txt) <= 500
    # magic %PDF with wrong content-type is still detected as PDF
    monkeypatch.setattr(g, "_ssrf_pinned_get",
                        lambda url, ips, **kw: FakeResp(headers={"content-type": "text/html"},
                                                        chunks=[b"%PDF-1.7 hidden"]))
    txt2, err2 = g._fetch_page_text_ex("https://example.test/download", limit=500)
    assert err2 == "" and "PDF TEKST" in txt2

    monkeypatch.setenv("GAMA_WEB_PDF_MAX_BYTES", "8")
    monkeypatch.setattr(g, "_ssrf_pinned_get",
                        lambda url, ips, **kw: FakeResp(headers={"content-type": "application/pdf"},
                                                        chunks=[b"%PDF-1.4 " + b"x" * 100]))
    txt3, err3 = g._fetch_page_text_ex("https://example.test/big.pdf", limit=500)
    assert txt3 == "" and err3.startswith("PDF truncated")


def test_fetch_page_text_ex_redirect_ssrf_block(monkeypatch):
    calls = []

    def fake_pin(url, ips, **kw):
        calls.append(url)
        return FakeResp(status_code=302, headers={"Location": "http://127.0.0.1/secret"})

    def fake_ssrf(u):
        if "127.0.0.1" in u:
            return False, "internal/local address", []
        return True, "", ["93.184.216.34"]

    monkeypatch.setattr(g, "_ssrf_check", fake_ssrf)
    monkeypatch.setattr(g, "_ssrf_pinned_get", fake_pin)
    txt, err = g._fetch_page_text_ex("https://example.test/start")
    assert txt == "" and err.startswith("SSRF_BLOCK")
    assert calls == ["https://example.test/start"]


def test_fetch_page_text_ex_html_uses_readability(monkeypatch):
    body = ("<html><head><title>Clanak</title></head><body><nav>NAV</nav>"
            "<main><article><p>Ovo je glavni članak sa UTF-8 znakovima čćžšđ i dovoljno dug tekst.</p>"
            "</article></main><footer>FOOT</footer></body></html>").encode("utf-8")
    monkeypatch.setattr(g, "_ssrf_check", lambda u: (True, "", ["93.184.216.34"]))
    monkeypatch.setattr(g, "_ssrf_pinned_get",
                        lambda url, ips, **kw: FakeResp(headers={"content-type": "text/html"},
                                                        chunks=[body], encoding="ISO-8859-1"))
    txt, err = g._fetch_page_text_ex("https://example.test/clanak")
    assert err == "" and "glavni članak" in txt and "čćžšđ" in txt
    assert "NAV" not in txt and "FOOT" not in txt


def test_fetch_pdf_text_bounded_redirect_and_non_pdf(monkeypatch):
    calls = []

    def fake_pin(url, ips, **kw):
        calls.append(url)
        if "redirect" in url:
            return FakeResp(status_code=302, headers={"Location": "https://example.test/final.pdf"})
        return FakeResp(headers={"content-type": "application/pdf"}, chunks=[b"%PDF-1.5 data"])

    monkeypatch.setattr(g, "_ssrf_check", lambda u: (True, "", ["93.184.216.34"]))
    monkeypatch.setattr(g, "_ssrf_pinned_get", fake_pin)
    monkeypatch.setattr(g, "_pdf_bytes_to_text",
                        lambda b, limit=6000, min_chars=40: "PDF OK" if b.startswith(b"%PDF") else "")
    assert g._fetch_pdf_text("https://example.test/redirect") == "PDF OK"
    assert calls == ["https://example.test/redirect", "https://example.test/final.pdf"]

    monkeypatch.setattr(g, "_ssrf_pinned_get",
                        lambda url, ips, **kw: FakeResp(headers={"content-type": "text/html"},
                                                        chunks=[b"<html>not pdf</html>"]))
    assert g._fetch_pdf_text("https://example.test/page") == ""


def test_web_fetch_pdf_error_skips_second_fetch(monkeypatch):
    called = {"pull": 0}
    monkeypatch.setattr(g, "_ssrf_ok", lambda u: True)
    monkeypatch.setattr(g, "_crawl4ai_on", lambda: False)
    monkeypatch.setattr(g, "_fetch_page_text_ex", lambda u, limit=3500: ("", "PDF text extraction failed"))
    monkeypatch.setattr(g, "_fetch_page_text", lambda u, limit=3500: called.__setitem__("pull", called["pull"] + 1) or "x")
    res = g.web_fetch("https://example.test/a.pdf", limit=500)
    assert res.get("ok") is False and "PDF" in str(res.get("err") or "")
    assert called["pull"] == 0


def test_web_search_loose_fallback_and_strict_unchanged(monkeypatch):
    monkeypatch.setattr(g, "_env_key", lambda k: "")
    monkeypatch.setattr(g, "_dead", lambda n: False)
    monkeypatch.setattr(g, "_searxng", lambda q, n: [])
    monkeypatch.setattr(g, "_bing_html", lambda q, n: [])
    monkeypatch.setattr(g, "_mojeek_html", lambda q, n: [])
    monkeypatch.setattr(g, "_wikipedia", lambda q, n: [])
    monkeypatch.setattr(g, "_yacy", lambda q, n: [])
    monkeypatch.setattr(g, "_ddg_html", lambda q, n: [
        {"url": "https://example.com/other", "title": "Example", "snippet": "nesto korisno", "src": "ddg"}])
    res = g.web_search("kvantna fizika", 6)
    assert res.get("ok") is True
    assert res["count"] == 1
    assert res["results"][0].get("loose") is True
    assert res["via"].endswith("+fallback")

    # strict hits still win and are not marked loose
    monkeypatch.setattr(g, "_ddg_html", lambda q, n: [
        {"url": "https://example.com/kvantna-fizika", "title": "Kvantna fizika uvod",
         "snippet": "osnove kvantne fizike", "src": "ddg"}])
    res2 = g.web_search("kvantna fizika", 6)
    assert res2.get("ok") is True
    assert res2["results"][0].get("loose") is None
    assert not res2["via"].endswith("+fallback")

    monkeypatch.setattr(g, "_ddg_html", lambda q, n: [])
    res3 = g.web_search("kvantna fizika", 6)
    assert res3.get("ok") is False and res3.get("err") == "no results"


def test_decode_body_truncated_multibyte_does_not_mojibake():
    raw = "čćžš".encode("utf-8")
    # cut the final multi-byte character mid-sequence
    part = raw[:-1]
    out = g._decode_body(part, "text/html", truncated=True)
    assert out == "čćž", out
    r = FakeResp(chunks=[part], encoding="ISO-8859-1")
    r.headers = {"content-type": "text/html"}
    assert g._read_limited_text(r, len(part)) == "čćž"


def test_html_to_text_titled_form_wrapped_page_falls_back():
    long_form = "Ovo je stvarni sadrzaj stranice koji je u formi i mora ostati vidljiv korisniku. " * 2
    html = ("<html><head><title>Portal</title></head><body><form><div><p>%s</p></div></form></body></html>"
            % long_form)
    txt = g._html_to_text(html)
    assert "stvarni sadrzaj stranice" in txt
    assert "Portal" in txt


def test_web_search_loose_hits_do_not_consume_strong_host_slots(monkeypatch):
    monkeypatch.setattr(g, "_env_key", lambda k: "")
    monkeypatch.setattr(g, "_dead", lambda n: False)
    monkeypatch.setattr(g, "_searxng", lambda q, n: [
        {"url": "https://example.com/loose-1", "title": "Example one", "snippet": "nesto", "src": "searxng"},
        {"url": "https://example.com/loose-2", "title": "Example two", "snippet": "nesto drugo", "src": "searxng"},
    ])
    monkeypatch.setattr(g, "_ddg_html", lambda q, n: [
        {"url": "https://example.com/kvantna-fizika", "title": "Kvantna fizika uvod",
         "snippet": "osnove kvantne fizike", "src": "ddg"}])
    monkeypatch.setattr(g, "_bing_html", lambda q, n: [])
    monkeypatch.setattr(g, "_mojeek_html", lambda q, n: [])
    monkeypatch.setattr(g, "_wikipedia", lambda q, n: [])
    monkeypatch.setattr(g, "_yacy", lambda q, n: [])
    res = g.web_search("kvantna fizika", 6)
    assert res.get("ok") is True
    strict = [r for r in res["results"] if not r.get("loose")]
    assert strict and strict[0]["url"] == "https://example.com/kvantna-fizika"
    assert strict[0].get("loose") is None
