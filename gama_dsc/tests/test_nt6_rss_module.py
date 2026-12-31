"""Offline characterization tests for gama_nt6_rss.nt6_rss and harness wrapper g._nt6_rss."""
import types
from datetime import datetime, timedelta

import pytest

import gama_nt6_rss as mod
import gama_harness as g


def _ns(fetch=None, xml=None):
    calls = {"fetch": [], "xml": []}

    def _fetch(u, timeout=None):
        calls["fetch"].append((u, timeout))
        if fetch is None:
            return u, b"<rss/>"
        return fetch(u)

    def _xml(txt, src):
        calls["xml"].append((txt, src))
        if xml is None:
            return []
        return xml(txt, src)

    ns = types.SimpleNamespace(_nt6_fetch=_fetch, _nt6_xml_items=_xml)
    ns.calls = calls
    return ns


def _item(title, dt=None, link=None, pub=None):
    return {"title": title, "link": link or "http://x/" + title, "published": pub, "_dt": dt}


def test_args_empty_dict_requires_feed():
    r = mod.nt6_rss(_ns(), {})
    assert r == {"ok": False, "err": "feeds[] ili url je obavezan"}


def test_args_blank_feeds_and_url():
    assert mod.nt6_rss(_ns(), {"feeds": [], "url": ""})["ok"] is False


def test_args_non_list_feeds_nonstring_truthy():
    # truthy non-str non-list -> error
    assert mod.nt6_rss(_ns(), {"feeds": 5})["ok"] is False


def test_args_none_raises():
    with pytest.raises(AttributeError):
        mod.nt6_rss(_ns(), None)


def test_args_string_raises():
    with pytest.raises(AttributeError):
        mod.nt6_rss(_ns(), "http://a")


def test_whitespace_only_feeds_yield_empty_ok_false():
    r = mod.nt6_rss(_ns(), {"feeds": ["  ", ""]})
    assert r["ok"] is False and r["count"] == 0 and r["items"] == [] and r["errors"] == []
    assert r["limit"] == 10 and r["since_hours"] == 48


def test_feeds_string_wrapped_and_timeout_10():
    ns = _ns()
    mod.nt6_rss(ns, {"feeds": " http://a "})
    assert ns.calls["fetch"] == [("http://a", 10)]


def test_url_used_when_no_feeds():
    ns = _ns()
    mod.nt6_rss(ns, {"url": "http://u"})
    assert ns.calls["fetch"] == [("http://u", 10)]


def test_feeds_take_precedence_over_url_and_cap_three():
    ns = _ns()
    mod.nt6_rss(ns, {"feeds": ["a", "b", "c", "d"], "url": "z"})
    assert [c[0] for c in ns.calls["fetch"]] == ["a", "b", "c"]


def test_limit_variants():
    f = lambda a: mod.nt6_rss(_ns(), dict({"url": "u"}, **a))["limit"]
    assert f({}) == 10
    assert f({"limit": 0}) == 10
    assert f({"limit": -5}) == 1
    assert f({"limit": 100}) == 30
    assert f({"limit": "7"}) == 7
    assert f({"limit": "abc"}) == 10


def test_since_hours_variants():
    f = lambda a: mod.nt6_rss(_ns(), dict({"url": "u"}, **a))["since_hours"]
    assert f({}) == 48
    assert f({"since_hours": 0}) == 48
    assert f({"since_hours": -3}) == 1
    assert f({"since_hours": 10 ** 6}) == 720
    assert f({"since_hours": "x"}) == 48


def test_query_ignored():
    ns = _ns()
    r = mod.nt6_rss(ns, {"url": "u", "query": "foo"})
    assert ns.calls["fetch"] == [("u", 10)]
    assert r["ok"] is False


def test_fetch_exception_recorded_and_truncated():
    def boom(u):
        raise RuntimeError("x" * 500)
    r = mod.nt6_rss(_ns(fetch=boom), {"url": "u"})
    assert r["ok"] is False and r["items"] == []
    assert r["errors"] == [{"feed": "u", "err": "x" * 160}]


def test_fetch_failure_continues_to_next_feed():
    def f(u):
        if u == "bad":
            raise ValueError("nope")
        return u, b"data"
    ns = _ns(fetch=f, xml=lambda t, s: [_item("t")])
    r = mod.nt6_rss(ns, {"feeds": ["bad", "good"]})
    assert r["ok"] is True and r["count"] == 1
    assert r["errors"] == [{"feed": "bad", "err": "nope"}]
    assert r["items"][0]["source"] == "good"


def test_fetch_non_bytes_str_raises_attribute_error():
    # str has no .decode -> not caught (outside try around fetch)
    with pytest.raises(AttributeError):
        mod.nt6_rss(_ns(fetch=lambda u: (u, "text")), {"url": "u"})


def test_fetch_none_result_raises_type_error_caught():
    # unpacking None raises TypeError inside the try -> recorded as error
    r = mod.nt6_rss(_ns(fetch=lambda u: None), {"url": "u"})
    assert r["ok"] is False
    assert r["errors"][0]["feed"] == "u" and r["errors"][0]["err"]


def test_decode_utf8_and_latin1_fallback():
    seen = []
    ns = _ns(fetch=lambda u: (u, "čć".encode("utf-8")), xml=lambda t, s: seen.append(t) or [])
    mod.nt6_rss(ns, {"url": "u"})
    ns2 = _ns(fetch=lambda u: (u, b"\xff\xfe"), xml=lambda t, s: seen.append(t) or [])
    mod.nt6_rss(ns2, {"url": "u"})
    assert seen[0] == "čć"
    assert seen[1] == b"\xff\xfe".decode("latin-1")


def test_source_is_final_url_from_fetch():
    ns = _ns(fetch=lambda u: ("http://final", b"x"), xml=lambda t, s: [_item("a")])
    r = mod.nt6_rss(ns, {"url": "http://orig"})
    assert ns.calls["xml"][0][1] == "http://final"
    assert r["items"][0]["source"] == "http://final"


def test_xml_no_items_error():
    r = mod.nt6_rss(_ns(), {"url": "u"})
    assert r["errors"] == [{"feed": "u", "err": "no RSS/Atom items"}]


def test_xml_exception_propagates():
    def bad(t, s):
        raise RuntimeError("parse")
    with pytest.raises(RuntimeError):
        mod.nt6_rss(_ns(xml=bad), {"url": "u"})


def test_result_shape_and_item_keys():
    now = datetime.utcnow()
    ns = _ns(xml=lambda t, s: [_item("a", now, pub="P")])
    r = mod.nt6_rss(ns, {"url": "u"})
    assert set(r) == {"ok", "count", "items", "errors", "since_hours", "limit"}
    assert r["ok"] is True and r["count"] == 1 and isinstance(r["items"], list)
    assert r["items"][0] == {"title": "a", "link": "http://x/a", "published": "P", "source": "u"}


def test_filter_old_items_by_since_hours():
    now = datetime.utcnow()
    items = [_item("new", now - timedelta(hours=1)), _item("old", now - timedelta(hours=100)),
             _item("nodt")]
    r = mod.nt6_rss(_ns(xml=lambda t, s: [dict(i) for i in items]), {"url": "u"})
    assert sorted(i["title"] for i in r["items"]) == ["new", "nodt"]


def test_all_old_falls_back_to_all_items():
    now = datetime.utcnow()
    items = [_item("o1", now - timedelta(hours=500)), _item("o2", now - timedelta(hours=600))]
    r = mod.nt6_rss(_ns(xml=lambda t, s: [dict(i) for i in items]), {"url": "u"})
    assert [i["title"] for i in r["items"]] == ["o1", "o2"]


def test_sort_newest_first_dated_before_undated():
    now = datetime.utcnow()
    items = [_item("nodt"), _item("older", now - timedelta(hours=5)), _item("newer", now - timedelta(hours=1))]
    r = mod.nt6_rss(_ns(xml=lambda t, s: [dict(i) for i in items]), {"url": "u"})
    assert [i["title"] for i in r["items"]] == ["newer", "older", "nodt"]


def test_limit_truncates_and_merges_feeds():
    now = datetime.utcnow()

    def xml(t, s):
        return [_item("%s%d" % (s, k), now - timedelta(minutes=k)) for k in range(5)]
    r = mod.nt6_rss(_ns(xml=xml), {"feeds": ["a", "b"], "limit": 3})
    assert r["count"] == 3 and len(r["items"]) == 3
    assert [i["title"] for i in r["items"]][:2] in (["a0", "b0"], ["b0", "a0"])


def test_wrapper_forwards_module_and_args(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"], seen["a"] = harness, args
        return {"ok": "sentinel"}
    monkeypatch.setattr(g, "_nt6_rss_core", fake)
    a = {"url": "u"}
    assert g._nt6_rss(a) == {"ok": "sentinel"}
    assert seen["h"] is g and seen["a"] is a


def test_wrapper_uses_harness_deps(monkeypatch):
    monkeypatch.setattr(g, "_nt6_fetch", lambda u, timeout=None: (u, b"x"))
    monkeypatch.setattr(g, "_nt6_xml_items", lambda t, s: [_item("w")])
    r = g._nt6_rss({"url": "http://w"})
    assert r["ok"] is True and r["items"][0]["title"] == "w" and r["items"][0]["source"] == "http://w"
