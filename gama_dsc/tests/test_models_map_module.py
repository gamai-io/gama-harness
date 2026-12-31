"""Offline characterization tests for gama_models_map.models_map and harness wrapper g._models_map."""
import json as _json
import os
import types

import gama_models_map as mod
import gama_harness as g


def _strip(s):
    # trivial JSONC stripper: drop // line comments
    return "\n".join(l for l in s.splitlines() if not l.strip().startswith("//"))


def _ns(tmp_path, monkeypatch, **over):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(tmp_path)
    logs = []
    data = tmp_path / "data"
    data.mkdir(exist_ok=True)
    ns = types.SimpleNamespace(
        DATA_DIR=str(data),
        _MODELS=[None],
        _gamacode_keys_FILE=str(tmp_path / "keys.env"),
        _resolve_provider_key=lambda k: str(k or ""),
        _strip_jsonc=_strip,
        json=_json,
        log=lambda *a, **k: logs.append(a),
        os=os,
    )
    for k, v in over.items():
        setattr(ns, k, v)
    ns.logs = logs
    ns.home = home
    return ns


def _write_home_cfg(ns, obj):
    d = ns.home / ".config" / "opencode"
    d.mkdir(parents=True, exist_ok=True)
    (d / "opencode.jsonc").write_text(obj if isinstance(obj, str) else _json.dumps(obj), encoding="utf-8")


def _write_ws_cfg(obj):
    os.makedirs("workspace/config", exist_ok=True)
    with open("workspace/config/opencode.jsonc", "w", encoding="utf-8") as f:
        f.write(obj if isinstance(obj, str) else _json.dumps(obj))


def test_cache_hit_returns_same_object(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    cached = {"x": {"base": "b", "key": "k"}}
    ns._MODELS[0] = cached
    assert mod.models_map(ns) is cached


def test_cache_miss_sets_cache_and_second_call_hits(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns, {"provider": {"p": {"options": {"baseURL": "http://a/", "apiKey": "K"}}}})
    r1 = mod.models_map(ns)
    assert ns._MODELS[0] is r1
    assert r1 == {"p": {"base": "http://a", "key": "K"}}
    os.remove(ns.home / ".config" / "opencode" / "opencode.jsonc")
    assert mod.models_map(ns) is r1


def test_empty_when_nothing_found(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    assert mod.models_map(ns) == {}
    assert ns._MODELS[0] == {}


def test_workspace_config_used_when_home_missing(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_ws_cfg({"provider": {"w": {"options": {"baseUrl": "http://w//", "apiKey": "WK"}}}})
    assert mod.models_map(ns) == {"w": {"base": "http://w", "key": "WK"}}


def test_home_config_wins_over_workspace(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns, {"provider": {"h": {"options": {"baseURL": "http://h", "apiKey": "1"}}}})
    _write_ws_cfg({"provider": {"w": {"options": {"baseURL": "http://w", "apiKey": "2"}}}})
    assert set(mod.models_map(ns)) == {"h"}


def test_malformed_home_falls_through_to_workspace(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns, "{not json")
    _write_ws_cfg({"provider": {"w": {"options": {"baseURL": "http://w", "apiKey": "2"}}}})
    assert set(mod.models_map(ns)) == {"w"}


def test_jsonc_comments_stripped(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns, '// c\n{"provider": {"p": {"options": {"baseURL": "http://p", "apiKey": "k"}}}}')
    assert mod.models_map(ns) == {"p": {"base": "http://p", "key": "k"}}


def test_strip_jsonc_error_is_swallowed(tmp_path, monkeypatch):
    def boom(s):
        raise ValueError("bad")
    ns = _ns(tmp_path, monkeypatch, _strip_jsonc=boom)
    _write_home_cfg(ns, "{}")
    assert mod.models_map(ns) == {}


def test_provider_without_base_skipped_and_baseurl_precedence(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns, {"provider": {
        "nob": {"options": {"apiKey": "k"}},
        "both": {"options": {"baseURL": "http://u/", "baseUrl": "http://l", "apiKey": 5}},
        "noopt": {},
    }})
    assert mod.models_map(ns) == {"both": {"base": "http://u", "key": "5"}}


def test_provider_null_and_non_dict_config(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns, {"provider": None})
    assert mod.models_map(ns) == {}
    ns2 = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns2, [1, 2])  # list -> .get raises -> logged error
    assert mod.models_map(ns2) == {}
    assert any(a[-1] == "error" and "models_map greska" in a[0] for a in ns2.logs)


def test_file_key_reference(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    kf = tmp_path / "secret.txt"
    kf.write_text("  SECRET\n", encoding="utf-8")
    _write_home_cfg(ns, {"provider": {"p": {"options": {"baseURL": "http://p", "apiKey": "{file:%s}" % kf}}}})
    assert mod.models_map(ns)["p"]["key"] == "SECRET"


def test_file_key_missing_logs_warn(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns, {"provider": {"p": {"options": {"baseURL": "http://p", "apiKey": "{file:/nonexistent/k}"}}}})
    assert mod.models_map(ns) == {"p": {"base": "http://p", "key": ""}}
    assert any(a[-1] == "warn" and "key fajl nedostupan" in a[0] and "/nonexistent/k" in a[0] for a in ns.logs)


def test_file_key_rootless_fallback_to_home(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    (ns.home / "keys").mkdir()
    (ns.home / "keys" / "k.txt").write_text("HOMEKEY\n", encoding="utf-8")
    _write_home_cfg(ns, {"provider": {"p": {"options": {"baseURL": "http://p", "apiKey": "{file:workspace/keys/k.txt}"}}}})
    assert mod.models_map(ns)["p"]["key"] == "HOMEKEY"
    assert not ns.logs


def test_file_key_rootless_fallback_missing_warns(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns, {"provider": {"p": {"options": {"baseURL": "http://p", "apiKey": "{file:workspace/none.txt}"}}}})
    assert mod.models_map(ns)["p"]["key"] == ""
    assert any(a[-1] == "warn" for a in ns.logs)


def _write_providers(ns, data, raw=False):
    with open(os.path.join(ns.DATA_DIR, "providers.json"), "w", encoding="utf-8") as f:
        f.write(data if raw else _json.dumps(data))


def test_providers_json_list_adds_new(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_providers(ns, [{"name": "a", "base": "http://a/", "key": "ak"},
                          {"name": "nokey", "base": "http://n"},
                          {"name": "nobase", "key": "k"},
                          {"base": "x", "key": "y"}, "junk"])
    assert mod.models_map(ns) == {"a": {"base": "http://a", "key": "ak"}}


def test_providers_json_dict_form_and_bom(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_providers(ns, "﻿" + _json.dumps({"providers": [{"name": "a", "base": "http://a", "key": "k"}]}), raw=True)
    assert mod.models_map(ns) == {"a": {"base": "http://a", "key": "k"}}


def test_providers_fill_missing_key_keeps_existing_base(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns, {"provider": {"p": {"options": {"baseURL": "http://cfg", "apiKey": ""}}}})
    _write_providers(ns, [{"name": "p", "base": "http://prov", "key": "PK"}])
    assert mod.models_map(ns) == {"p": {"base": "http://cfg", "key": "PK"}}


def test_providers_do_not_override_existing_key(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns, {"provider": {"p": {"options": {"baseURL": "http://cfg", "apiKey": "CK"}}}})
    _write_providers(ns, [{"name": "p", "base": "http://prov", "key": "PK"}])
    assert mod.models_map(ns) == {"p": {"base": "http://cfg", "key": "CK"}}


def test_resolver_used_for_provider_keys(tmp_path, monkeypatch):
    seen = []

    def res(k):
        seen.append(k)
        return "R:" + str(k) if k else ""
    ns = _ns(tmp_path, monkeypatch, _resolve_provider_key=res)
    _write_providers(ns, [{"name": "a", "base": "http://a", "key": "env:X"}])
    assert mod.models_map(ns) == {"a": {"base": "http://a", "key": "R:env:X"}}
    assert seen == ["env:X"]


def test_providers_malformed_logs_warn(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_providers(ns, "{bad", raw=True)
    assert mod.models_map(ns) == {}
    assert any(a[-1] == "warn" and "providers fallback greska" in a[0] for a in ns.logs)


def test_zen_key_from_keys_file(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    (tmp_path / "keys.env").write_text("FOO=1\nOPENCODE_ZEN_KEY= zenkey \n", encoding="utf-8")
    assert mod.models_map(ns) == {"opencode": {"base": "https://opencode.ai/zen/v1", "key": "zenkey"}}


def test_zen_go_key_and_home_fallback_file(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    (ns.home / ".gamacode_keys.env").write_text("OPENCODE_GO_KEY=gokey\n", encoding="utf-8")
    assert mod.models_map(ns)["opencode"]["key"] == "gokey"


def test_zen_does_not_override_configured_opencode(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    _write_home_cfg(ns, {"provider": {"opencode": {"options": {"baseURL": "http://own", "apiKey": "own"}}}})
    (tmp_path / "keys.env").write_text("OPENCODE_ZEN_KEY=zk\n", encoding="utf-8")
    assert mod.models_map(ns)["opencode"] == {"base": "http://own", "key": "own"}


def test_zen_empty_value_not_added(tmp_path, monkeypatch):
    ns = _ns(tmp_path, monkeypatch)
    (tmp_path / "keys.env").write_text("OPENCODE_ZEN_KEY=\n", encoding="utf-8")
    assert mod.models_map(ns) == {}


def test_wrapper_forwards_harness_module(monkeypatch):
    calls = []
    sentinel = {"s": 1}

    def fake(h):
        calls.append(h)
        return sentinel
    monkeypatch.setattr(g, "_models_map_core", fake)
    assert g._models_map() is sentinel
    assert calls == [g]


def test_wrapper_live_cache_list(monkeypatch):
    cached = {"c": {"base": "b", "key": "k"}}
    monkeypatch.setattr(g, "_MODELS", [cached])
    assert g._models_map() is cached
