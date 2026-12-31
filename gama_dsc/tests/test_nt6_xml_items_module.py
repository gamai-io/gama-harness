"""Offline characterization tests for gama_nt6_xml_items.nt6_xml_items
and the harness wrapper g._nt6_xml_items."""
import types

import pytest

import gama_nt6_xml_items as mod
import gama_harness as g


def _harness(epub=None):
    calls = []

    def default(s):
        calls.append(s)
        return ("dt", s)

    ns = types.SimpleNamespace(_nt6_epub=epub or default)
    ns.calls = calls
    return ns


RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel><title>Chan</title>
<item><title> Hello </title><link>http://a/1</link><pubDate>Mon, 01 Jan 2024</pubDate></item>
<item><title>Two</title><guid>g-2</guid></item>
</channel></rss>"""

ATOM = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>F</title>
<entry><title>E1</title><link href=" http://e/1 "/><updated>2024-01-02T00:00:00Z</updated></entry>
<entry><title>E2</title><id>urn:e2</id><published>2024-02-02</published></entry>
</feed>"""


def test_rss_basic():
    h = _harness()
    out = mod.nt6_xml_items(h, RSS, "src")
    assert [o["title"] for o in out] == ["Hello", "Two"]
    assert out[0]["link"] == "http://a/1"
    assert out[0]["published"] == "Mon, 01 Jan 2024"
    assert out[0]["source"] == "src"
    assert out[0]["_dt"] == ("dt", "Mon, 01 Jan 2024")
    assert out[1]["link"] == "g-2"
    assert out[1]["published"] == ""
    assert h.calls == ["Mon, 01 Jan 2024", ""]


def test_atom_namespace_and_href():
    out = mod.nt6_xml_items(_harness(), ATOM, "a")
    assert len(out) == 2
    assert out[0]["link"] == "http://e/1"
    assert out[0]["published"] == "2024-01-02T00:00:00Z"
    assert out[1]["link"] == "urn:e2"
    assert out[1]["published"] == "2024-02-02"


def test_bytes_input_and_unicode():
    raw = '<rss><channel><item><title>Zażółć 日本</title><link>x</link></item></channel></rss>'.encode("utf-8")
    out = mod.nt6_xml_items(_harness(), raw, None)
    assert out[0]["title"] == "Zażółć 日本"
    assert out[0]["source"] is None


@pytest.mark.parametrize("raw", [None, "", b"", "   ", "<rss><item>", "not xml", 123, b"\xff\xfe\x00"])
def test_bad_input_returns_empty(raw):
    assert mod.nt6_xml_items(_harness(), raw, "s") == []


def test_item_without_title_or_link_skipped():
    raw = "<rss><item><description>d</description></item><item><title></title></item></rss>"
    assert mod.nt6_xml_items(_harness(), raw, "s") == []


def test_only_pub_date_skipped():
    raw = "<rss><item><pubDate>x</pubDate></item></rss>"
    assert mod.nt6_xml_items(_harness(), raw, "s") == []


def test_title_only_and_link_only():
    raw = "<rss><item><title>T</title></item><item><link>L</link></item></rss>"
    out = mod.nt6_xml_items(_harness(), raw, "s")
    assert [(o["title"], o["link"]) for o in out] == [("T", ""), ("", "L")]


def test_duplicate_fields_first_wins():
    raw = "<rss><item><title>A</title><title>B</title><link>1</link><link>2</link></item></rss>"
    out = mod.nt6_xml_items(_harness(), raw, "s")
    assert out[0]["title"] == "A" and out[0]["link"] == "1"


def test_empty_first_duplicate_does_not_block_second():
    raw = "<rss><item><title></title><title>B</title></item></rss>"
    assert mod.nt6_xml_items(_harness(), raw, "s")[0]["title"] == "B"


def test_link_href_overrides_text_and_empty_href_falls_back():
    raw = ('<feed><entry><title>t</title><link href="H">txt</link></entry>'
           '<entry><title>u</title><link href="">txt2</link></entry></feed>')
    out = mod.nt6_xml_items(_harness(), raw, "s")
    assert out[0]["link"] == "H"
    assert out[1]["link"] == "txt2"


def test_pub_priority_order():
    raw = ("<rss><item><title>t</title><date>d</date><updated>u</updated>"
           "<published>p</published><pubDate>pd</pubDate></item></rss>")
    assert mod.nt6_xml_items(_harness(), raw, "s")[0]["published"] == "pd"
    raw2 = "<rss><item><title>t</title><date>d</date><updated>u</updated></item></rss>"
    assert mod.nt6_xml_items(_harness(), raw2, "s")[0]["published"] == "u"
    raw3 = "<rss><item><title>t</title><date>d</date></item></rss>"
    assert mod.nt6_xml_items(_harness(), raw3, "s")[0]["published"] == "d"


def test_link_priority_link_id_guid():
    raw = "<rss><item><title>t</title><guid>g</guid><id>i</id></item></rss>"
    assert mod.nt6_xml_items(_harness(), raw, "s")[0]["link"] == "i"


def test_truncation():
    raw = ("<rss><item><title>%s</title><link>%s</link><pubDate>%s</pubDate></item></rss>"
           % ("t" * 500, "l" * 900, "p" * 200))
    o = mod.nt6_xml_items(_harness(), raw, "s")[0]
    assert (len(o["title"]), len(o["link"]), len(o["published"])) == (300, 600, 80)


def test_epub_receives_truncated_pub():
    h = _harness()
    raw = "<rss><item><title>t</title><pubDate>%s</pubDate></item></rss>" % ("p" * 200)
    mod.nt6_xml_items(h, raw, "s")
    assert h.calls == ["p" * 200]  # full raw <pubDate> passed to _nt6_epub; output is truncated later


@pytest.mark.parametrize("ret", [None, [1, 2], {"a": 1}, 0, ""])
def test_epub_result_shapes_passed_through(ret):
    out = mod.nt6_xml_items(_harness(lambda s: ret), RSS, "s")
    assert all(o["_dt"] is ret for o in out)


def test_epub_exception_propagates():
    def boom(s):
        raise ValueError("bad")
    with pytest.raises(ValueError):
        mod.nt6_xml_items(_harness(boom), RSS, "s")


def test_epub_not_called_when_no_items():
    h = _harness()
    mod.nt6_xml_items(h, "<rss></rss>", "s")
    assert h.calls == []


def test_missing_epub_attribute_raises():
    with pytest.raises(AttributeError):
        mod.nt6_xml_items(types.SimpleNamespace(), RSS, "s")


def test_missing_epub_checked_before_parse():
    with pytest.raises(AttributeError):
        mod.nt6_xml_items(types.SimpleNamespace(), "garbage", "s")


def test_nested_items_and_case_insensitive_tags():
    raw = "<root><ITEM><Title>T</Title><LINK>L</LINK></ITEM><x><Entry><title>N</title></Entry></x></root>"
    out = mod.nt6_xml_items(_harness(), raw, "s")
    assert [o["title"] for o in out] == ["T", "N"]


def test_root_itself_is_item():
    out = mod.nt6_xml_items(_harness(), "<item><title>R</title></item>", "s")
    assert out[0]["title"] == "R"


def test_namespaced_children_stripped():
    raw = ('<rss xmlns:dc="http://purl.org/dc/elements/1.1/"><item><title>t</title>'
           '<dc:date>2020</dc:date></item></rss>')
    assert mod.nt6_xml_items(_harness(), raw, "s")[0]["published"] == "2020"


def test_comment_child_does_not_crash():
    raw = "<rss><item><!-- c --><title>t</title></item></rss>"
    assert mod.nt6_xml_items(_harness(), raw, "s")[0]["title"] == "t"


def test_source_variants_passthrough():
    for src in ["", "feed", None, 5, {"k": 1}]:
        out = mod.nt6_xml_items(_harness(), RSS, src)
        assert all(o["source"] is src for o in out)


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(harness, raw, source):
        seen["a"] = (harness, raw, source)
        return ["sentinel"]

    monkeypatch.setattr(g, "_nt6_xml_items_core", fake)
    assert g._nt6_xml_items("r", "s") == ["sentinel"]
    assert seen["a"][0] is g and seen["a"][1:] == ("r", "s")


def test_wrapper_live_harness(monkeypatch):
    monkeypatch.setattr(g, "_nt6_epub", lambda s: "E:" + s)
    out = g._nt6_xml_items(RSS, "live")
    assert out[0]["_dt"] == "E:Mon, 01 Jan 2024"
    assert out[0]["source"] == "live"
