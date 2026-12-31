"""Offline characterization tests for gama_models_rich.models_rich and harness wrapper g._models_rich."""
import sys
import types

import pytest

import gama_models_rich as gmr
import gama_harness as g


def make_harness(cache=None, env=None, now=1000.0, providers=None, denied=(), list_models_ret=None,
                 ctx=None, **over):
    calls = {"health": [], "ctx": [], "infer": [], "denied": [], "lm": 0}

    def _context_window(mid):
        calls["ctx"].append(mid)
        return (ctx or {}).get(mid, 4096)

    def _infer(mid):
        calls["infer"].append(mid)
        return ["low", "high"] if mid and "think" in str(mid) else []

    def _denied(mid):
        calls["denied"].append(mid)
        return mid in denied

    def _health(models):
        calls["health"].append(list(models))
        return [dict(m, health="ok") for m in models]

    def list_models():
        calls["lm"] += 1
        if isinstance(list_models_ret, Exception):
            raise list_models_ret
        return list_models_ret if list_models_ret is not None else {"models": []}

    ns = types.SimpleNamespace(
        PROVIDERS=providers if providers is not None else [],
        _MODELS_RICH_CACHE=cache if cache is not None else {},
        _context_window=_context_window, _infer_reasoning_levels=_infer,
        _model_denied=_denied, _models_with_health=_health, list_models=list_models,
        os=types.SimpleNamespace(environ=dict(env or {})),
        time=types.SimpleNamespace(time=lambda: now),
    )
    for k, v in over.items():
        setattr(ns, k, v)
    ns.calls = calls
    return ns


@pytest.fixture
def fake_gm(monkeypatch):
    def install(result=None, exc=None):
        seen = []
        mod = types.ModuleType("gama_models")

        def catalog(**kw):
            seen.append(kw)
            if exc:
                raise exc
            return result

        mod.catalog = catalog
        monkeypatch.setitem(sys.modules, "gama_models", mod)
        return seen
    return install


def ids(r):
    return [m["id"] for m in r["models"]]


# ---------- catalog path ----------

def test_catalog_basic_shape_and_fields(fake_gm):
    seen = fake_gm({"ok": True, "models": [
        {"id": "a/x", "provider": "a", "ctx": 8000, "reasoning": ["low"]},
        {"id": "b/think", "provider": "b", "context": "1234"},
        {"id": "c/y", "provider": "c", "context_window": 55.7},
    ]})
    h = make_harness()
    r = gmr.models_rich(h)
    assert seen == [{"cache_s": 3600}]
    assert set(r) == {"ok", "count", "models", "err"}
    assert r["ok"] is True and r["count"] == 3 and r["err"] is None
    m = {x["id"]: x for x in r["models"]}
    assert m["a/x"] == {"id": "a/x", "provider": "a", "context": 8000, "reasoning": ["low"], "health": "ok"}
    assert m["b/think"]["context"] == 1234 and m["b/think"]["reasoning"] == ["low", "high"]
    assert m["c/y"]["context"] == 55 and m["c/y"]["reasoning"] == []
    assert h.calls["infer"] == ["b/think", "c/y"]  # explicit reasoning is not inferred


def test_catalog_ctx_priority_and_garbage(fake_gm):
    fake_gm({"ok": True, "models": [
        {"id": "m1", "ctx": 1, "context": 2, "context_window": 3},
        {"id": "m2", "ctx": "abc"},
        {"id": "m3", "ctx": None},
        {"id": "m4"},
    ]})
    r = gmr.models_rich(make_harness())
    assert [m["context"] for m in r["models"]] == [1, 0, 0, 0]


def test_catalog_skips_non_dict_entries(fake_gm):
    fake_gm({"ok": True, "models": ["str", None, 5, {"id": "ok"}]})
    r = gmr.models_rich(make_harness())
    assert ids(r) == ["ok"] and r["count"] == 1


def test_catalog_models_none(fake_gm):
    fake_gm({"ok": True, "models": None})
    h = make_harness(list_models_ret={"models": [{"id": "p/z"}]})
    r = gmr.models_rich(h)
    assert ids(r) == ["p/z"]  # falls to list_models


# ---------- providers ----------

def test_providers_inserted_front_not_duplicated(fake_gm):
    fake_gm({"ok": True, "models": [{"id": "dup", "provider": "cat"}, {"id": "other"}]})
    h = make_harness(providers=[{"name": "P1", "model": "pm"}, {"name": "P2", "model": "dup"},
                                {"model": "pm2"}, {"name": "empty", "model": ""}, None],
                     ctx={"pm": 777})
    r = gmr.models_rich(h)
    # each insert(0) -> later providers end up first
    assert ids(r) == ["pm2", "pm", "dup", "other"]
    m = {x["id"]: x for x in r["models"]}
    assert m["pm"] == {"id": "pm", "provider": "P1", "context": 777, "reasoning": [], "health": "ok"}
    assert m["pm2"]["provider"] == "provider"
    assert m["dup"]["provider"] == "cat"


def test_providers_duplicate_model_same_name_once(fake_gm):
    fake_gm({"ok": True, "models": []})
    h = make_harness(providers=[{"name": "A", "model": "same"}, {"name": "B", "model": "same"}])
    r = gmr.models_rich(h)
    assert ids(r) == ["same"] and r["models"][0]["provider"] == "A"


def test_providers_error_swallowed(fake_gm):
    fake_gm({"ok": True, "models": [{"id": "x"}]})
    h = make_harness(providers=[{"name": "A", "model": "m"}])
    h._context_window = lambda mid: (_ for _ in ()).throw(RuntimeError("boom"))
    r = gmr.models_rich(h)
    assert ids(r) == ["x"]


def test_providers_make_nonempty_skip_list_models(fake_gm):
    fake_gm({"ok": False, "err": "down"})
    h = make_harness(providers=[{"name": "A", "model": "m"}], list_models_ret={"models": [{"id": "z"}]})
    r = gmr.models_rich(h)
    assert ids(r) == ["m"] and h.calls["lm"] == 0
    assert r["err"] == "down" and r["ok"] is True


# ---------- errors / fallback ----------

def test_catalog_not_ok_err_truncated_and_fallback(fake_gm):
    fake_gm({"ok": False, "err": "e" * 500})
    h = make_harness(list_models_ret={"models": [{"id": "pr/mod", "provider": "pp"}, {"id": "nop/think"}, {"id": "bare"}]},
                     ctx={"pr/mod": 99})
    r = gmr.models_rich(h)
    assert r["err"] == "e" * 200
    assert h.calls["lm"] == 1
    m = {x["id"]: x for x in r["models"]}
    assert m["pr/mod"]["provider"] == "pp" and m["pr/mod"]["context"] == 99
    assert m["nop/think"]["provider"] == "nop" and m["nop/think"]["reasoning"] == ["low", "high"]
    assert m["bare"]["provider"] == "bare"
    assert r["ok"] is True and r["count"] == 3


def test_catalog_non_dict_result(fake_gm):
    fake_gm(None)
    r = gmr.models_rich(make_harness())
    assert r == {"ok": False, "count": 0, "models": [], "err": None}


def test_catalog_non_dict_str_result_err_empty(fake_gm):
    fake_gm("weird")
    h = make_harness()
    # str has no .get -> AttributeError caught -> err = message
    r = gmr.models_rich(h)
    assert r["ok"] is False and r["err"] and "get" in r["err"]


def test_catalog_exception_err(fake_gm):
    fake_gm(exc=RuntimeError("x" * 300))
    r = gmr.models_rich(make_harness())
    assert r["err"] == "x" * 200 and r["ok"] is False and r["models"] == []


def test_catalog_import_failure(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_models", None)  # import raises ImportError
    h = make_harness(list_models_ret={"models": [{"id": "fb"}]})
    r = gmr.models_rich(h)
    assert r["err"] and ids(r) == ["fb"]


def test_list_models_exception_swallowed(fake_gm):
    fake_gm({"ok": False})
    r = gmr.models_rich(make_harness(list_models_ret=RuntimeError("no")))
    assert r == {"ok": False, "count": 0, "models": [], "err": None}


def test_list_models_empty(fake_gm):
    fake_gm({"ok": False, "err": None})
    r = gmr.models_rich(make_harness(list_models_ret={}))
    assert r["ok"] is False and r["count"] == 0 and r["err"] is None


def test_list_models_missing_id(fake_gm):
    fake_gm({"ok": False})
    r = gmr.models_rich(make_harness(list_models_ret={"models": [{"provider": "q"}]}))
    assert r["models"][0]["id"] == "" and r["models"][0]["provider"] == "q"


# ---------- denied ----------

def test_denied_filtered(fake_gm):
    fake_gm({"ok": True, "models": [{"id": "ok"}, {"id": "bad"}]})
    h = make_harness(denied={"bad"}, providers=[{"name": "P", "model": "bad2"}])
    h._model_denied = lambda mid: mid in ("bad", "bad2")
    r = gmr.models_rich(h)
    assert ids(r) == ["ok"] and r["count"] == 1


def test_denied_all_gives_not_ok_and_no_cache(fake_gm):
    fake_gm({"ok": True, "models": [{"id": "bad"}]})
    cache = {}
    h = make_harness(cache=cache, denied={"bad"})
    r = gmr.models_rich(h)
    assert r["ok"] is False and r["count"] == 0 and cache == {}


def test_denied_exception_keeps_all(fake_gm):
    fake_gm({"ok": True, "models": [{"id": "a"}, {"id": "b"}]})
    h = make_harness()
    h._model_denied = lambda mid: 1 / 0
    assert ids(gmr.models_rich(h)) == ["a", "b"]


# ---------- cache ----------

def test_cache_updated_with_raw_result_and_health_not_stored(fake_gm):
    fake_gm({"ok": True, "models": [{"id": "a", "provider": "p"}]})
    cache = {}
    h = make_harness(cache=cache, now=555.5)
    r = gmr.models_rich(h)
    assert cache["t"] == 555.5
    assert cache["data"] == {"ok": True, "count": 1,
                             "models": [{"id": "a", "provider": "p", "context": 0, "reasoning": []}],
                             "err": None}
    assert "health" not in cache["data"]["models"][0]
    assert "health" in r["models"][0]
    assert cache["data"]["models"] is not r["models"]


def test_cache_hit_within_ttl_no_catalog(fake_gm):
    seen = fake_gm({"ok": True, "models": [{"id": "new"}]})
    data = {"ok": True, "count": 1, "models": [{"id": "old"}], "err": "e"}
    cache = {"t": 900.0, "data": data}
    h = make_harness(cache=cache, now=1000.0)
    r = gmr.models_rich(h)
    assert seen == []
    assert r == {"ok": True, "count": 1, "models": [{"id": "old", "health": "ok"}], "err": "e"}
    assert h.calls["health"] == [[{"id": "old"}]]
    assert cache["t"] == 900.0  # unchanged


def test_cache_hit_models_none_and_missing_keys(fake_gm):
    fake_gm({"ok": True, "models": []})
    cache = {"t": 999.0, "data": {"models": None}}
    r = gmr.models_rich(make_harness(cache=cache))
    assert r == {"ok": None, "count": None, "models": [], "err": None}


def test_cache_expired_refetch(fake_gm):
    seen = fake_gm({"ok": True, "models": [{"id": "new"}]})
    cache = {"t": 100.0, "data": {"ok": True, "count": 1, "models": [{"id": "old"}], "err": None}}
    r = gmr.models_rich(make_harness(cache=cache, now=1000.0))
    assert len(seen) == 1 and ids(r) == ["new"]
    assert cache["t"] == 1000.0 and cache["data"]["models"][0]["id"] == "new"


def test_cache_boundary_exactly_ttl_expires(fake_gm):
    seen = fake_gm({"ok": True, "models": [{"id": "new"}]})
    cache = {"t": 400.0, "data": {"ok": True, "count": 1, "models": [{"id": "old"}], "err": None}}
    r = gmr.models_rich(make_harness(cache=cache, now=1000.0))  # age 600 == ttl -> not < ttl
    assert len(seen) == 1 and ids(r) == ["new"]


def test_cache_data_not_dict_ignored(fake_gm):
    seen = fake_gm({"ok": True, "models": [{"id": "n"}]})
    cache = {"t": 999.0, "data": ["x"]}
    r = gmr.models_rich(make_harness(cache=cache))
    assert len(seen) == 1 and ids(r) == ["n"]


def test_cache_missing_t_treated_as_zero(fake_gm):
    seen = fake_gm({"ok": True, "models": [{"id": "n"}]})
    cache = {"data": {"ok": True, "count": 1, "models": [], "err": None}}
    gmr.models_rich(make_harness(cache=cache, now=1000.0))
    assert len(seen) == 1


def test_cache_t_none_treated_as_zero_small_now(fake_gm):
    seen = fake_gm({"ok": True, "models": [{"id": "n"}]})
    cache = {"t": None, "data": {"ok": True, "count": 0, "models": [], "err": None}}
    r = gmr.models_rich(make_harness(cache=cache, now=10.0))  # 10-0 < 600 -> hit
    assert seen == [] and r["models"] == []


def test_cache_readonly_mapping_error_swallowed(fake_gm):
    class RO(dict):
        def __setitem__(self, k, v):
            raise RuntimeError("ro")
    fake_gm({"ok": True, "models": [{"id": "a"}]})
    r = gmr.models_rich(make_harness(cache=RO()))
    assert ids(r) == ["a"]


def test_second_call_uses_cache(fake_gm):
    seen = fake_gm({"ok": True, "models": [{"id": "a"}]})
    h = make_harness()
    r1 = gmr.models_rich(h)
    r2 = gmr.models_rich(h)
    assert len(seen) == 1 and r1 == r2


# ---------- TTL env ----------

@pytest.mark.parametrize("ttl", ["0", "-5", "0.0"])
def test_ttl_nonpositive_disables_cache(fake_gm, ttl):
    seen = fake_gm({"ok": True, "models": [{"id": "n"}]})
    cache = {"t": 999.0, "data": {"ok": True, "count": 1, "models": [{"id": "old"}], "err": None}}
    r = gmr.models_rich(make_harness(cache=cache, env={"GAMA_MODELS_RICH_TTL": ttl}))
    assert len(seen) == 1 and ids(r) == ["n"]


@pytest.mark.parametrize("ttl", ["garbage", "", "1e", None])
def test_ttl_garbage_defaults_600(fake_gm, ttl):
    seen = fake_gm({"ok": True, "models": [{"id": "n"}]})
    env = {} if ttl is None else {"GAMA_MODELS_RICH_TTL": ttl}
    cache = {"t": 500.0, "data": {"ok": True, "count": 1, "models": [{"id": "old"}], "err": None}}
    r = gmr.models_rich(make_harness(cache=cache, env=env, now=1000.0))  # age 500 < 600
    assert seen == [] and ids(r) == ["old"]


def test_ttl_custom_small_expires(fake_gm):
    seen = fake_gm({"ok": True, "models": [{"id": "n"}]})
    cache = {"t": 990.0, "data": {"ok": True, "count": 1, "models": [{"id": "old"}], "err": None}}
    r = gmr.models_rich(make_harness(cache=cache, env={"GAMA_MODELS_RICH_TTL": "5"}, now=1000.0))
    assert len(seen) == 1 and ids(r) == ["n"]


def test_ttl_custom_large_hits(fake_gm):
    seen = fake_gm({"ok": True, "models": [{"id": "n"}]})
    cache = {"t": 0.0, "data": {"ok": True, "count": 1, "models": [{"id": "old"}], "err": None}}
    r = gmr.models_rich(make_harness(cache=cache, env={"GAMA_MODELS_RICH_TTL": "5000"}, now=1000.0))
    assert seen == [] and ids(r) == ["old"]


def test_env_object_raising_defaults(fake_gm):
    seen = fake_gm({"ok": True, "models": [{"id": "n"}]})
    h = make_harness(cache={"t": 999.0, "data": {"ok": True, "count": 0, "models": [], "err": None}})
    h.os = types.SimpleNamespace(environ=types.SimpleNamespace(get=lambda *a: 1 / 0))
    r = gmr.models_rich(h)  # ttl -> 600 -> cache hit
    assert seen == [] and r["models"] == []


# ---------- wrapper ----------

def test_wrapper_forwards_live_module(monkeypatch):
    got = []
    monkeypatch.setattr(g, "_models_rich_core", lambda h: got.append(h) or {"sentinel": 1})
    assert g._models_rich() == {"sentinel": 1}
    assert got == [sys.modules[g.__name__]]


def test_wrapper_core_is_extracted_function():
    assert g._models_rich_core is gmr.models_rich


def test_wrapper_live_harness_has_nine_deps():
    for n in ("PROVIDERS", "_MODELS_RICH_CACHE", "_context_window", "_infer_reasoning_levels",
              "_model_denied", "_models_with_health", "list_models", "os", "time"):
        assert hasattr(g, n), n


def test_wrapper_end_to_end_with_live_cache(monkeypatch, fake_gm):
    fake_gm({"ok": True, "models": [{"id": "zz/m", "provider": "zz", "ctx": 10, "reasoning": ["low"]}]})
    monkeypatch.setattr(g, "_MODELS_RICH_CACHE", {})
    monkeypatch.setattr(g, "PROVIDERS", [])
    monkeypatch.setattr(g, "_model_denied", lambda mid: False)
    monkeypatch.setattr(g, "_models_with_health", lambda ms: list(ms))
    monkeypatch.setenv("GAMA_MODELS_RICH_TTL", "600")
    r = g._models_rich()
    assert r == {"ok": True, "count": 1, "err": None,
                 "models": [{"id": "zz/m", "provider": "zz", "context": 10, "reasoning": ["low"]}]}
    assert g._MODELS_RICH_CACHE["data"]["count"] == 1
    assert g._MODELS_RICH_CACHE["t"] > 0
