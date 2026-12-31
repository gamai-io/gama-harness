"""Offline characterization tests for gama_rules_load and its harness wrapper."""
import builtins
import os
import time
import types

import pytest

import gama_rules_load as m
import gama_harness as g


def _ns(sources, safe=False, max_chars=1000, cache=None):
    calls = {"src": 0}

    def srcs():
        calls["src"] += 1
        if isinstance(sources, Exception):
            raise sources
        return list(sources)

    ns = types.SimpleNamespace(
        RULES_MAX_CHARS=max_chars,
        _RULES_CACHE={} if cache is None else cache,
        _rules_sources=srcs,
        _safe_mode_on=lambda: safe,
        os=os,
        time=time,
    )
    ns.calls = calls
    return ns


def _w(tmp_path, name, content):
    p = tmp_path / name
    if isinstance(content, bytes):
        p.write_bytes(content)
    else:
        p.write_text(content, encoding="utf-8")
    return str(p)


def test_safe_mode_returns_empty_without_touching_sources_or_cache():
    ns = _ns([("user", "/nonexistent")], safe=True)
    assert m.rules_load(ns) == {"items": [], "text": ""}
    assert ns.calls["src"] == 0
    assert ns._RULES_CACHE == {}


def test_no_sources():
    ns = _ns([])
    assert m.rules_load(ns) == {"items": [], "text": ""}
    assert ns._RULES_CACHE["sig"] == ()
    assert "ts" in ns._RULES_CACHE


def test_sources_error_propagates():
    ns = _ns(RuntimeError("boom"))
    with pytest.raises(RuntimeError):
        m.rules_load(ns)


def test_basic_shape_and_head(tmp_path):
    content = "---\n\n  Title line  \nbody\n"
    p = _w(tmp_path, "a.md", content)
    r = m.rules_load(_ns([("user", p)]))
    stripped = content.strip()
    assert r["items"] == [
        {"source": "user", "path": p, "chars": len(stripped), "head": "Title line"}
    ]
    assert r["text"] == "### RULES [user] a.md\n" + stripped
    assert isinstance(r["items"], list) and isinstance(r["text"], str)


def test_head_truncated_to_120(tmp_path):
    p = _w(tmp_path, "a.md", "x" * 300)
    r = m.rules_load(_ns([("user", p)], max_chars=10000))
    assert r["items"][0]["head"] == "x" * 120
    assert r["items"][0]["chars"] == 300


def test_multiple_sources_order_and_join(tmp_path):
    a = _w(tmp_path, "a.md", "AAA")
    b = _w(tmp_path, "b.md", "BBB")
    r = m.rules_load(_ns([("user", a), ("project", b)]))
    assert [i["source"] for i in r["items"]] == ["user", "project"]
    assert r["text"] == "### RULES [user] a.md\nAAA\n\n### RULES [project] b.md\nBBB"


def test_truncation_across_sources(tmp_path):
    a = _w(tmp_path, "a.md", "A" * 8)
    b = _w(tmp_path, "b.md", "B" * 8)
    ns = _ns([("user", a), ("project", b)], max_chars=10)
    r = m.rules_load(ns)
    assert [i["chars"] for i in r["items"]] == [8, 8]
    assert len(r["text"]) == 10


def test_budget_exhausted_source_listed_but_skipped(tmp_path):
    a = _w(tmp_path, "a.md", "A" * 20)
    b = _w(tmp_path, "b.md", "BBBB")
    r = m.rules_load(_ns([("user", a), ("team", b)], max_chars=5))
    assert len(r["items"]) == 2
    assert "BBBB" not in r["text"]
    assert len(r["text"]) == 5


def test_text_capped_to_max_chars(tmp_path):
    a = _w(tmp_path, "a.md", "A" * 500)
    r = m.rules_load(_ns([("user", a)], max_chars=50))
    assert len(r["text"]) == 50


def test_empty_and_whitespace_file(tmp_path):
    a = _w(tmp_path, "a.md", "  \n\n ")
    r = m.rules_load(_ns([("user", a)]))
    assert r["items"] == [{"source": "user", "path": a, "chars": 0, "head": ""}]
    assert r["text"] == ""


def test_missing_file_error_item(tmp_path):
    p = str(tmp_path / "missing.md")
    ns = _ns([("user", p)])
    r = m.rules_load(ns)
    it = r["items"][0]
    assert it["source"] == "user" and it["path"] == p and it["chars"] == 0
    assert "error" in it and "head" not in it and len(it["error"]) <= 120
    assert r["text"] == ""
    assert ns._RULES_CACHE["sig"] == (("user", p, 0, 0),)


def test_unreadable_path_directory(tmp_path):
    d = tmp_path / "dir"
    d.mkdir()
    r = m.rules_load(_ns([("user", str(d))]))
    assert "error" in r["items"][0]
    assert r["text"] == ""


def test_error_message_truncated(tmp_path, monkeypatch):
    p = _w(tmp_path, "a.md", "x")
    real = builtins.open

    def bad(path, *a, **k):
        if path == p:
            raise OSError("e" * 500)
        return real(path, *a, **k)

    monkeypatch.setattr(builtins, "open", bad)
    r = m.rules_load(_ns([("user", p)]))
    assert r["items"][0]["error"] == "e" * 120


def test_invalid_utf8_replaced(tmp_path):
    p = _w(tmp_path, "a.md", b"ok \xff\xfe end")
    r = m.rules_load(_ns([("user", p)]))
    assert "�" in r["text"]
    assert r["items"][0]["chars"] == len("ok �� end")


def test_utf8_content(tmp_path):
    p = _w(tmp_path, "a.md", "šđčćž pravilo")
    r = m.rules_load(_ns([("user", p)]))
    assert "šđčćž pravilo" in r["text"]


def test_cache_hit_returns_cached_without_reading(tmp_path, monkeypatch):
    p = _w(tmp_path, "a.md", "one")
    ns = _ns([("user", p)])
    r1 = m.rules_load(ns)

    def nope(*a, **k):
        raise AssertionError("should not open")

    monkeypatch.setattr(builtins, "open", nope)
    r2 = m.rules_load(ns)
    assert r2 == r1
    assert r2["items"] is ns._RULES_CACHE["items"]


def test_cache_miss_on_mtime_change(tmp_path):
    p = _w(tmp_path, "a.md", "one")
    ns = _ns([("user", p)])
    m.rules_load(ns)
    with open(p, "w", encoding="utf-8") as f:
        f.write("two")
    os.utime(p, (1, 1))
    assert "two" in m.rules_load(ns)["text"]


def test_cache_miss_on_size_change(tmp_path):
    p = _w(tmp_path, "a.md", "one")
    ns = _ns([("user", p)])
    m.rules_load(ns)
    st = os.stat(p)
    with open(p, "w", encoding="utf-8") as f:
        f.write("three")
    os.utime(p, (st.st_atime, st.st_mtime))
    assert "three" in m.rules_load(ns)["text"]


def test_cache_miss_on_sources_change(tmp_path):
    a = _w(tmp_path, "a.md", "AAA")
    b = _w(tmp_path, "b.md", "BBB")
    cache = {}
    m.rules_load(_ns([("user", a)], cache=cache))
    r = m.rules_load(_ns([("user", a), ("team", b)], cache=cache))
    assert len(r["items"]) == 2


def test_force_bypasses_cache(tmp_path):
    p = _w(tmp_path, "a.md", "one")
    ns = _ns([("user", p)])
    m.rules_load(ns)
    ns._RULES_CACHE["text"] = "STALE"
    assert m.rules_load(ns)["text"] == "STALE"
    r = m.rules_load(ns, force=True)
    assert "one" in r["text"] and r["text"] != "STALE"
    assert ns._RULES_CACHE["text"] == r["text"]


def test_no_time_expiry_and_ts_from_injected_time(tmp_path):
    p = _w(tmp_path, "a.md", "one")
    clock = types.SimpleNamespace(t=100.0)
    ns = _ns([("user", p)])
    ns.time = types.SimpleNamespace(time=lambda: clock.t)
    m.rules_load(ns)
    assert ns._RULES_CACHE["ts"] == 100.0
    clock.t = 10**9
    ns._RULES_CACHE["text"] = "CACHED"
    assert m.rules_load(ns)["text"] == "CACHED"
    assert ns._RULES_CACHE["ts"] == 100.0
    m.rules_load(ns, force=True)
    assert ns._RULES_CACHE["ts"] == 10**9


def test_cache_populated_keys(tmp_path):
    p = _w(tmp_path, "a.md", "one")
    ns = _ns([("user", p)])
    m.rules_load(ns)
    assert set(ns._RULES_CACHE) == {"sig", "items", "text", "ts"}
    st = os.stat(p)
    assert ns._RULES_CACHE["sig"] == (("user", p, st.st_mtime, st.st_size),)


def test_safe_mode_checked_before_cache(tmp_path):
    p = _w(tmp_path, "a.md", "one")
    ns = _ns([("user", p)])
    m.rules_load(ns)
    ns._safe_mode_on = lambda: True
    assert m.rules_load(ns) == {"items": [], "text": ""}


# ---- wrapper ----

def test_wrapper_default_force_false(monkeypatch):
    seen = {}

    def fake(h, force=False):
        seen["h"] = h
        seen["force"] = force
        return {"items": [], "text": "x"}

    monkeypatch.setattr(g, "_rules_load_core", fake)
    assert g._rules_load() == {"items": [], "text": "x"}
    assert seen["force"] is False
    assert seen["h"] is g


def test_wrapper_forwards_force(monkeypatch):
    seen = {}

    def fake(h, force=False):
        seen["force"] = force
        return {}

    monkeypatch.setattr(g, "_rules_load_core", fake)
    g._rules_load(force=True)
    assert seen["force"] is True
    seen.clear()
    g._rules_load(True)
    assert seen["force"] is True


def test_wrapper_live_with_stubs(tmp_path, monkeypatch):
    p = _w(tmp_path, "r.md", "live rule")
    monkeypatch.setattr(g, "_rules_sources", lambda: [("user", p)])
    monkeypatch.setattr(g, "_safe_mode_on", lambda: False)
    monkeypatch.setattr(g, "_RULES_CACHE", {})
    r = g._rules_load(force=True)
    assert "live rule" in r["text"]
    assert r["items"][0]["path"] == p
