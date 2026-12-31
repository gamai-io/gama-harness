"""Offline characterization tests for gama_web_search.web_search and harness wrapper g.web_search."""
import os
import types

import pytest

import gama_web_search as gws
import gama_harness as g

PROVIDERS = ("_bing_html", "_brave", "_ddg_html", "_firecrawl", "_mojeek_html", "_searxng",
             "_serpapi", "_serper", "_tavily", "_wikipedia", "_yacy")
NAMES = {"_bing_html": "bing", "_brave": "brave", "_ddg_html": "ddg", "_firecrawl": "firecrawl",
         "_mojeek_html": "mojeek", "_searxng": "searxng", "_serpapi": "serpapi", "_serper": "serper",
         "_tavily": "tavily", "_wikipedia": "wikipedia", "_yacy": "yacy"}


def hit(url, title="", snippet="", **kw):
    d = {"url": url, "title": title, "snippet": snippet}
    d.update(kw)
    return d


class Harness(types.SimpleNamespace):
    pass


def make_harness(results=None, env=None, dead=(), requests=object(), **over):
    """Fake harness namespace. results: provider-name -> list | Exception."""
    results = results or {}
    calls = []
    envd = env or {}

    def mk(attr):
        name = NAMES[attr]

        def fn(q, n, **kw):
            calls.append((name, q, n, kw))
            r = results.get(name, [])
            if isinstance(r, Exception):
                raise r
            return r
        return fn

    ns = {a: mk(a) for a in PROVIDERS}
    ns.update(
        _dead=lambda name: name in dead,
        _env_key=lambda k: envd.get(k, ""),
        _query_terms=lambda q: [t for t in q.lower().split() if t],
        _score_hit=lambda it, terms: sum(
            t in (str(it.get("title", "")) + " " + str(it.get("url", "")) + " " + str(it.get("snippet", ""))).lower()
            for t in terms),
        _relevant=lambda it, terms: any(
            t in (str(it.get("title", "")) + str(it.get("snippet", ""))).lower() for t in terms),
        os=os,
        requests=requests,
    )
    ns.update(over)
    h = Harness(**ns)
    h.calls = calls
    return h


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("GAMA_SEARXNG_PUBLIC", raising=False)


def called(h):
    return [c[0] for c in h.calls]


def test_requests_missing():
    h = make_harness(requests=None)
    assert gws.web_search(h, "x") == {"ok": False, "err": "requests is not installed", "tried": {}}
    assert h.calls == []


@pytest.mark.parametrize("q", ["", "   ", None])
def test_empty_query(q):
    h = make_harness()
    assert gws.web_search(h, q) == {"ok": False, "err": "empty query", "tried": {}}
    assert h.calls == []


@pytest.mark.parametrize("n,exp", [(None, 6), (0, 6), (3, 3), (99, 10), (-3, 1), ("4", 4), ("abc", 6)])
def test_n_clamped_and_forwarded(n, exp):
    h = make_harness()
    gws.web_search(h, "python", n=n)
    assert h.calls and all(c[2] == exp for c in h.calls)
    assert all(c[1] == "python" for c in h.calls)


def test_query_stripped():
    h = make_harness()
    gws.web_search(h, "  hello world  ")
    assert all(c[1] == "hello world" for c in h.calls)


def test_no_results_shape_and_tried():
    h = make_harness()
    r = gws.web_search(h, "python")
    assert r["ok"] is False and r["err"] == "no results"
    assert r["tried"] == {"searxng": 0, "wikipedia": 0, "ddg": 0, "bing": 0, "mojeek": 0, "yacy": 0}
    # empty results are recorded as 0 per provider
    assert set(called(h)) == {"searxng", "ddg", "bing", "mojeek", "wikipedia", "yacy"}


def test_tried_counts_zero_for_empty():
    h = make_harness({"searxng": [hit("https://a.com/x", "python")]})
    r = gws.web_search(h, "python", n=1)
    assert r["tried"] == {"searxng": 1}


def test_keyless_default_order_and_no_keyed_without_env():
    h = make_harness()
    gws.web_search(h, "python")
    names = called(h)
    assert not {"firecrawl", "serper", "serpapi", "tavily", "brave"} & set(names)
    assert set(names) == {"searxng", "ddg", "bing", "mojeek", "wikipedia", "yacy"}


def test_keyed_providers_need_env_and_not_dead():
    env = {"SERPER_API_KEY": "k", "BRAVE_API_KEY": "k", "FIRECRAWL_API_KEY": "k"}
    h = make_harness(env=env, dead=("firecrawl", "ddg"))
    gws.web_search(h, "python")
    names = set(called(h))
    assert "serper" in names and "brave" in names
    assert "firecrawl" not in names and "ddg" not in names
    assert "tavily" not in names and "serpapi" not in names


def test_dead_providers_all_skipped():
    allnames = list(NAMES.values())
    h = make_harness(env={"TAVILY_API_KEY": "k"}, dead=allnames)
    r = gws.web_search(h, "python")
    assert h.calls == []
    assert r == {"ok": False, "err": "no results", "tried": {}}


def test_priority_sufficient_skips_fallback():
    h = make_harness({"searxng": [hit("https://a.com/1", "python"), hit("https://b.com/2", "python")]})
    r = gws.web_search(h, "python", n=2)
    assert r["ok"] and r["count"] == 2
    assert called(h) == ["searxng"]


def test_fallback_runs_when_priority_insufficient():
    h = make_harness({"ddg": [hit("https://a.com/1", "python")]})
    r = gws.web_search(h, "python", n=3)
    names = set(called(h))
    assert {"searxng", "ddg", "bing", "mojeek", "wikipedia", "yacy"} <= names
    assert r["ok"] and r["via"] == "ddg"


def test_provider_exception_isolated():
    h = make_harness({"searxng": RuntimeError("boom"), "ddg": [hit("https://a.com/1", "python")]})
    r = gws.web_search(h, "python", n=3)
    assert r["ok"]
    assert r["tried"]["searxng"] == 0
    assert r["tried"]["ddg"] == 1


def test_provider_returning_none():
    h = make_harness({"searxng": None, "ddg": [hit("https://a.com/1", "python")]})
    r = gws.web_search(h, "python", n=3)
    assert r["ok"] and r["tried"]["searxng"] == 0


def test_invalid_items_filtered():
    h = make_harness({"searxng": [
        "str", None, {"title": "no url"}, hit("ftp://a.com/x", "python"), hit("", "python"),
        hit("https://ok.com/a", "python")]})
    r = gws.web_search(h, "python", n=1)
    assert [x["url"] for x in r["results"]] == ["https://ok.com/a"]
    assert r["tried"]["searxng"] == 1


def test_result_shape_and_truncation():
    h = make_harness({"searxng": [hit("https://a.com/p", "  python " + "t" * 300, "python " + "s" * 900)]})
    r = gws.web_search(h, "python", n=1)
    assert r["ok"] is True and r["count"] == 1 and set(r) == {"ok", "count", "results", "via", "tried"}
    rec = r["results"][0]
    assert set(rec) == {"url", "title", "snippet", "src"}
    assert len(rec["title"]) == 200 and rec["title"].startswith("python")
    assert len(rec["snippet"]) == 600
    assert rec["src"] == "searxng"
    assert r["via"] == "searxng"


def test_src_from_item_overrides_provider_name():
    h = make_harness({"searxng": [hit("https://a.com/p", "python", src="google")]})
    r = gws.web_search(h, "python", n=1)
    assert r["results"][0]["src"] == "google"
    assert r["via"] == "google"


def test_url_dedup_normalization():
    h = make_harness({"searxng": [
        hit("https://www.A.com/page/", "python one"),
        hit("http://a.com/page", "python two"),
        hit("https://a.com/page?utm_source=x&utm_y=1", "python three"),
        hit("https://a.com/page?utm_source=x", "python four"),  # query "utm_source=x" distinct
    ]})
    r = gws.web_search(h, "python", n=10)
    urls = [x["url"] for x in r["results"]]
    # host cap of 2 per host also applies
    assert len(urls) == 2
    assert len(set(urls)) == 2


def test_dedup_across_providers():
    h = make_harness({
        "searxng": [hit("https://a.com/x", "python")],
        "ddg": [hit("https://www.a.com/x/", "python"), hit("https://b.com/y", "python")],
    })
    r = gws.web_search(h, "python", n=5)
    assert sorted(x["url"] for x in r["results"]) == ["https://a.com/x", "https://b.com/y"]


def test_host_cap_two_per_host():
    h = make_harness({"searxng": [hit("https://a.com/%d" % i, "python") for i in range(5)]})
    r = gws.web_search(h, "python", n=10)
    assert len(r["results"]) == 2


def test_www_strip_does_not_eat_w_letters():
    h = make_harness({"searxng": [hit("https://wwwx.com/a", "python"), hit("https://wwwx.com/b", "python"),
                                    hit("https://www.wwwx.com/c", "python")]})
    r = gws.web_search(h, "python", n=10)
    # www.wwwx.com and wwwx.com are the same host -> cap of 2
    assert len(r["results"]) == 2


@pytest.mark.parametrize("bad", ["https://www.bing.com/ck/a?x", "https://duckduckgo.com/l/?u=1",
                                  "https://go.microsoft.com/fwlink"])
def test_spam_hosts_dropped(bad):
    h = make_harness({"searxng": [hit(bad, "python", "python")]})
    r = gws.web_search(h, "python", n=3)
    assert r["ok"] is False


def test_limit_n():
    h = make_harness({"searxng": [hit("https://h%d.com/" % i, "python") for i in range(8)]})
    r = gws.web_search(h, "python", n=3)
    assert r["count"] == 3 == len(r["results"])


def test_n_max_10():
    h = make_harness({"searxng": [hit("https://h%d.com/" % i, "python") for i in range(15)]})
    r = gws.web_search(h, "python", n=50)
    assert r["count"] == 10


def test_ranking_within_provider_by_score():
    h = make_harness({"searxng": [
        hit("https://low.com/", "python"),
        hit("https://high.com/", "python rocks", "python rocks"),
    ]})
    r = gws.web_search(h, "python rocks", n=5)
    # terms < 3 -> everything strong, sorted by score desc within provider
    assert [x["url"] for x in r["results"]] == ["https://high.com/", "https://low.com/"]


def test_strong_before_weak_with_three_terms():
    h = make_harness({"searxng": [
        hit("https://weak.com/", "alpha"),
        hit("https://strong.com/", "alpha beta"),
    ]})
    r = gws.web_search(h, "alpha beta gamma", n=5)
    assert [x["url"] for x in r["results"]] == ["https://strong.com/", "https://weak.com/"]


def test_zero_score_dropped_when_irrelevant_and_no_snippet():
    h = make_harness({"searxng": [hit("https://nothing.com/", "zzz")]})
    r = gws.web_search(h, "python", n=3)
    assert r == {"ok": False, "err": "no results", "tried": r["tried"]}


def test_loose_fallback_used_with_snippet():
    h = make_harness({"searxng": [hit("https://a.com/x", "zzz", "some snippet")]})
    r = gws.web_search(h, "python", n=3)
    assert r["ok"] and r["count"] == 1
    assert r["results"][0]["loose"] is True
    assert r["via"] == "searxng+fallback"


def test_loose_appended_only_when_fewer_than_min_n_3():
    strong = [hit("https://s%d.com/" % i, "python") for i in range(3)]
    loose = [hit("https://l.com/1", "zzz", "snip")]
    h = make_harness({"searxng": strong + loose})
    r = gws.web_search(h, "python", n=5)
    assert r["count"] == 3
    assert all("loose" not in x for x in r["results"])
    assert r["via"] == "searxng"


def test_loose_fills_up_to_n():
    h = make_harness({"searxng": [hit("https://s.com/", "python"),
                                    hit("https://l1.com/", "zzz", "snip"),
                                    hit("https://l2.com/", "zzz", "snip"),
                                    hit("https://l3.com/", "zzz", "snip")]})
    r = gws.web_search(h, "python", n=3)
    assert r["count"] == 3
    assert [bool(x.get("loose")) for x in r["results"]] == [False, True, True]
    assert r["via"].endswith("+fallback")


def test_loose_host_cap_and_dedup():
    h = make_harness({"searxng": [hit("https://l.com/%d" % i, "zzz", "snip") for i in range(4)]
                       + [hit("https://m.com/1", "zzz", "snip"), hit("https://m.com/1/", "zzz", "snip")]})
    r = gws.web_search(h, "python", n=10)
    urls = [x["url"] for x in r["results"]]
    assert len([u for u in urls if "l.com" in u]) == 2
    assert len([u for u in urls if "m.com" in u]) == 1


def test_via_sorted_union_of_srcs():
    h = make_harness({"ddg": [hit("https://a.com/", "python")], "bing": [hit("https://b.com/", "python")]})
    r = gws.web_search(h, "python", n=5)
    assert r["via"] == "bing+ddg"


def test_results_ordered_by_provider_priority():
    env = {"SERPER_API_KEY": "k"}
    h = make_harness({"serper": [hit("https://s.com/", "python")],
                      "searxng": [hit("https://x.com/", "python")]}, env=env)
    r = gws.web_search(h, "python", n=2)
    assert [x["src"] for x in r["results"]] == ["serper", "searxng"]


def test_searxng_pub_added_with_base_and_tag(monkeypatch):
    monkeypatch.setenv("GAMA_SEARXNG_PUBLIC", " https://pub1.example , https://pub2.example")
    h = make_harness({"searxng": [], "searxng_pub_dummy": []})
    gws.web_search(h, "python", n=3)
    pub_calls = [c for c in h.calls if c[0] == "searxng" and c[3]]
    assert len(pub_calls) == 1
    assert pub_calls[0][3] == {"base": "https://pub1.example", "tag": "searxng_pub"}
    # the plain searxng call has no kwargs
    assert any(c[0] == "searxng" and not c[3] for c in h.calls)


def test_searxng_pub_dead_skipped(monkeypatch):
    monkeypatch.setenv("GAMA_SEARXNG_PUBLIC", "https://pub.example")
    h = make_harness(dead=("searxng_pub",))
    gws.web_search(h, "python", n=3)
    assert not [c for c in h.calls if c[3]]


def test_searxng_pub_not_called_without_env():
    h = make_harness()
    gws.web_search(h, "python", n=3)
    assert not [c for c in h.calls if c[3]]


def test_non_priority_not_run_when_priority_satisfies_via_keyed():
    env = {"TAVILY_API_KEY": "k"}
    h = make_harness({"tavily": [hit("https://a.com/", "python")]}, env=env)
    r = gws.web_search(h, "python", n=1)
    assert r["count"] == 1
    assert "ddg" not in called(h) and "bing" not in called(h)


def test_wrapper_forwards_args(monkeypatch):
    seen = {}

    def fake(harness, q, n=6):
        seen.update(harness=harness, q=q, n=n)
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "web_search_core", fake)
    assert g.web_search("abc", n=4) == {"ok": True, "sentinel": 1}
    assert seen["q"] == "abc" and seen["n"] == 4
    assert seen["harness"] is g
    assert g.web_search("zzz") == {"ok": True, "sentinel": 1}
    assert seen["n"] == 6


def test_wrapper_empty_query_real_core(monkeypatch):
    monkeypatch.setattr(g, "requests", object())
    assert g.web_search("") == {"ok": False, "err": "empty query", "tried": {}}


def test_wrapper_requests_none(monkeypatch):
    monkeypatch.setattr(g, "requests", None)
    assert g.web_search("abc")["err"] == "requests is not installed"
