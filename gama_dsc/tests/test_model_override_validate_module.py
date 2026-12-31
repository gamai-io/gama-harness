"""Offline characterization tests for gama_model_override_validate.model_override_validate
and the harness wrapper g._model_override_validate."""
import sys
import types

import pytest

import gama_model_override_validate as mov
import gama_harness as g


def make_h(providers=None, tier=None, free=None, canonical="", models_map=None,
           env=None, resolve=None):
    h = types.SimpleNamespace()
    h.PROVIDERS = providers if providers is not None else []
    h._TIER_MODEL = tier if tier is not None else {}
    h._free_model_id = free or (lambda m: None)
    h._model_canonical = (canonical if callable(canonical) else (lambda: canonical))
    h._models_map = models_map or (lambda: {})
    h.os = types.SimpleNamespace(environ=dict(env or {}))
    h.resolve_model = resolve or (lambda m: None)
    return h


def run(mid, **kw):
    return mov.model_override_validate(make_h(**kw), mid)


def _boom(*a, **k):
    raise RuntimeError("boom")


@pytest.mark.parametrize("v", [None, "", "   ", "auto", "AUTO", " Auto "])
def test_empty_and_auto_none(v):
    assert run(v) is None


def test_tier_model_returns_original_case():
    assert run("Fast", tier={"fast": "x"}) == "Fast"


@pytest.mark.parametrize("v", ["deepseek/deepseek-v4-pro", "DeepSeek/DeepSeek-Pro"])
def test_deepseek_prefixed_pro_canonicalized(v):
    assert run(v) == "deepseek/deepseek-v4-pro"


@pytest.mark.parametrize("v", ["pro", "deepseek-pro", "deepseek-v4-pro", "PRO"])
def test_pro_aliases(v):
    assert run(v, env={"GAMA_DEFAULT_MODEL": "z"}, resolve=lambda m: True) == "deepseek/deepseek-v4-pro"


def test_flash_alias_uses_env_default_if_resolves():
    assert run("flash", env={"GAMA_DEFAULT_MODEL": " custom "}, resolve=lambda m: m == "custom") == "custom"


def test_flash_alias_env_unresolved_falls_to_models_map():
    r = run("gama", env={"GAMA_DEFAULT_MODEL": "bad"}, resolve=lambda m: None,
            models_map=lambda: {"deepseek": {"base": "http://x"}})
    assert r == "deepseek/deepseek-flash"


def test_flash_alias_resolve_raises_is_swallowed():
    r = run("default", env={"GAMA_DEFAULT_MODEL": "a"}, resolve=_boom,
            models_map=lambda: {"deepseek": {"base": "b"}})
    assert r == "deepseek/deepseek-flash"


def test_flash_alias_models_map_error_uses_canonical():
    assert run("harness", models_map=_boom, canonical="canon/m") == "canon/m"


def test_flash_alias_no_base_uses_canonical_then_fallback():
    assert run("deepseek-flash", models_map=lambda: {"deepseek": {}}, canonical="c/x") == "c/x"
    assert run("deepseek-v4-flash", canonical="") == "deepseek/deepseek-flash"


def test_flash_alias_canonical_error_fallback():
    assert run("flash", canonical=_boom) == "deepseek/deepseek-flash"


def test_free_model_id():
    assert run("some:free", free=lambda m: "free/" + m) == "free/some:free"


def test_env_override_harness_model():
    assert run("MyModel", env={"HARNESS_MODEL": " mymodel "}) == "mymodel"


def test_env_override_default_model():
    assert run("abc", env={"GAMA_DEFAULT_MODEL": "ABC"}) == "ABC"


@pytest.mark.parametrize("m", ["a\\b", "a\nb"])
def test_env_override_rejects_special_chars(m):
    assert run(m, env={"HARNESS_MODEL": m}) is None


def test_env_override_slash_not_accepted_via_env_but_prefix_rules_apply():
    assert run("a/b", env={"HARNESS_MODEL": "a/b"}) is None


def test_env_override_length_limit():
    m = "x" * 121
    assert run(m, env={"HARNESS_MODEL": m}) is None
    m = "x" * 120
    assert run(m, env={"HARNESS_MODEL": m}) == m


def test_provider_model_match_returns_input():
    assert run("MyM", providers=[{"model": " mym "}]) == "MyM"


def test_no_slash_unknown_none():
    assert run("unknown", providers=[{"name": "p", "model": "q"}]) is None


@pytest.mark.parametrize("prov", ["deepseek", "openai", "anthropic", "google"])
def test_no_providers_allows_known_prefix(prov):
    assert run(prov + "/m") == prov + "/m"


def test_no_providers_unknown_prefix_none():
    assert run("foo/m") is None


def test_provider_name_prefix():
    assert run("p1/m", providers=[{"name": "p1"}]) == "p1/m"


def test_models_map_prefix():
    assert run("mp/m", providers=[{"name": "x"}], models_map=lambda: {"mp": {}}) == "mp/m"


def test_known_prefix_with_providers_not_in_names_none():
    assert run("openai/m", providers=[{"name": "x"}]) is None


def test_resolve_model_fallback():
    prov = [{"name": "x"}]
    assert run("q/m", providers=prov, resolve=lambda m: True) == "q/m"
    assert run("q/m", providers=prov, resolve=lambda m: None) is None
    assert run("q/m", providers=prov, resolve=_boom) is None


def test_models_map_error_in_prefix_check_propagates():
    with pytest.raises(RuntimeError):
        run("q/m", providers=[{"name": "x"}], models_map=_boom)


def test_non_string_input_stringified():
    assert run(123, providers=[{"model": "123"}]) == "123"


def test_wrapper_forwards_harness_module(monkeypatch):
    seen = {}

    def fake(h, mid):
        seen["h"] = h
        seen["mid"] = mid
        return "RES"

    monkeypatch.setattr(g, "_model_override_validate_core", fake)
    assert g._model_override_validate("zz") == "RES"
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["mid"] == "zz"


def test_wrapper_real_auto_none():
    assert g._model_override_validate("auto") is None
    assert g._model_override_validate("") is None
