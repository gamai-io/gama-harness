"""Offline characterization tests for gama_provider_settings.provider_settings_action and harness wrapper g._provider_settings_action."""
import json
import os
import re
import threading
import types
import urllib.parse

import pytest

import gama_provider_settings as gps
import gama_harness as g

LOCAL_KEY = "local-key-xyz"


def _ns(tmp_path, **kw):
    calls = {"write": [], "apply": [], "cool": [], "test": [], "detect": []}
    path = str(tmp_path / "providers.json")

    def _validate(base):
        base = str(base or "").strip()
        if not base.startswith(("http://", "https://")):
            return "", "Invalid base URL."
        return base.rstrip("/"), ""

    def _write(items):
        calls["write"].append(items)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(items, f)

    ns = types.SimpleNamespace(
        _PROVIDER_FILE_LOCK=threading.RLock(),
        _PROVIDER_LOCAL_KEY=LOCAL_KEY,
        _llm_key_ok=lambda k: len(str(k)) >= 8,
        _provider_apply_active=lambda items: calls["apply"].append(items),
        _provider_base_local=lambda b: "localhost" in str(b) or "127.0.0.1" in str(b),
        _provider_clear_cooldown=lambda **k: calls["cool"].append(k),
        _provider_detect_local=lambda b: (calls["detect"].append(b), {"ok": True, "found": True})[1],
        _provider_file_path=lambda: path,
        _provider_settings_state=lambda: {"state": "S"},
        _provider_test_connection=lambda b, k, m, api="openai": (
            calls["test"].append((b, k, m, api)), {"ok": True, "tested": True})[1],
        _provider_validate_url=_validate,
        _provider_write_file=_write,
        _resolve_provider_key=lambda k: "RESOLVED:" + str(k or ""),
        json=json, os=os, re=re, urllib=urllib,
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    ns.calls = calls
    ns.path = path
    return ns


def _seed(ns, items):
    with open(ns.path, "w", encoding="utf-8") as f:
        json.dump(items, f)


def _read(ns):
    with open(ns.path, encoding="utf-8") as f:
        return json.load(f)


OLD = {"name": "p1", "base": "https://api.x.com/v1", "key": "oldkey1234", "model": "m1", "api": "anthropic"}
OTHER = {"name": "p2", "base": "https://api.y.com", "key": "otherkey99", "model": "m2"}


# ---- payload validation / defaults ----
@pytest.mark.parametrize("payload", [None, "str", 5, [], ()])
def test_non_dict_payload_defaults_to_save_and_fails_model(tmp_path, payload):
    ns = _ns(tmp_path)
    assert gps.provider_settings_action(ns, payload) == {"ok": False, "err": "Model is required."}
    assert ns.calls["write"] == []


def test_action_case_insensitive_and_unknown_is_save(tmp_path):
    ns = _ns(tmp_path)
    r = gps.provider_settings_action(ns, {"action": "  BOGUS ", "base": "https://a.com", "model": "m", "key": "abcdefgh"})
    assert r["ok"] and r["saved"] == "a.com"


# ---- save ----
def test_save_new_provider(tmp_path):
    ns = _ns(tmp_path)
    r = gps.provider_settings_action(ns, {"name": "My Prov!", "base": "https://api.z.com/", "model": "gpt", "key": "abcdefgh12"})
    assert r == {"ok": True, "saved": "My-Prov", "active": "My-Prov", "state": "S"}
    e = _read(ns)[0]
    assert e == {"name": "My-Prov", "base": "https://api.z.com", "key": "abcdefgh12", "model": "gpt",
                 "tier": "main", "enabled": True}
    assert ns.calls["apply"] == [_read(ns)]
    assert ns.calls["cool"] == [{"name": "My-Prov", "base": "https://api.z.com"}]


def test_save_name_derived_from_host_and_sanitised(tmp_path):
    ns = _ns(tmp_path)
    r = gps.provider_settings_action(ns, {"base": "https://api.z.com/v1", "model": "m", "key": "abcdefgh"})
    assert r["saved"] == "api.z.com"
    r = gps.provider_settings_action(ns, {"name": "...", "base": "https://q.com", "model": "m", "key": "abcdefgh"})
    assert r["saved"] == "provider"
    r = gps.provider_settings_action(ns, {"name": "a" * 80, "base": "https://q.com", "model": "m", "key": "abcdefgh"})
    assert r["saved"] == "a" * 40


def test_save_model_truncated_and_tier(tmp_path):
    ns = _ns(tmp_path)
    gps.provider_settings_action(ns, {"name": "n", "base": "https://q.com", "model": "x" * 300, "key": "abcdefgh", "tier": "fast"})
    e = _read(ns)[0]
    assert len(e["model"]) == 200 and e["tier"] == "fast"


def test_save_errors(tmp_path):
    ns = _ns(tmp_path)
    assert gps.provider_settings_action(ns, {"base": "https://a.com", "key": "abcdefgh"})["err"] == "Model is required."
    assert gps.provider_settings_action(ns, {"base": "ftp://a", "model": "m", "key": "abcdefgh"})["err"] == "Invalid base URL."
    assert gps.provider_settings_action(ns, {"base": "https://a.com", "model": "m"})["err"] == "API key is required."
    r = gps.provider_settings_action(ns, {"base": "https://a.com", "model": "m", "key": "short"})
    assert r == {"ok": False, "err": "API key looks too short (minimum 8 characters)."}
    assert ns.calls["write"] == []


def test_save_local_gets_default_key_and_kind(tmp_path):
    ns = _ns(tmp_path)
    r = gps.provider_settings_action(ns, {"name": "loc", "base": "http://localhost:11434", "model": "llama"})
    assert r["ok"]
    e = _read(ns)[0]
    assert e["key"] == LOCAL_KEY and e["kind"] == "local"


def test_save_local_short_key_allowed(tmp_path):
    ns = _ns(tmp_path)
    r = gps.provider_settings_action(ns, {"name": "loc", "base": "http://127.0.0.1:1", "model": "m", "key": "k"})
    assert r["ok"] and _read(ns)[0]["key"] == "k"


def test_save_reuses_old_key_when_same_base_resolved(tmp_path):
    ns = _ns(tmp_path)
    _seed(ns, [OLD, OTHER])
    r = gps.provider_settings_action(ns, {"name": "p1", "base": "https://api.x.com/v1/", "model": "new"})
    assert r["ok"]
    new = _read(ns)
    assert [x["name"] for x in new] == ["p1", "p2"]
    assert new[0]["key"] == "RESOLVED:oldkey1234"
    assert new[0]["model"] == "new"
    assert new[0]["api"] == "anthropic"  # inherited from old


def test_save_changed_base_requires_key(tmp_path):
    ns = _ns(tmp_path)
    _seed(ns, [OLD])
    r = gps.provider_settings_action(ns, {"name": "p1", "base": "https://other.com", "model": "m"})
    assert r == {"ok": False, "err": "API key is required."}


def test_save_api_variants(tmp_path):
    ns = _ns(tmp_path)
    for given, want in [("claude", "anthropic"), ("Google", "gemini"), ("gemini", "gemini"), ("openai", "openai")]:
        gps.provider_settings_action(ns, {"name": "n", "base": "https://q.com", "model": "m", "key": "abcdefgh", "api": given})
        assert _read(ns)[0]["api"] == want
    gps.provider_settings_action(ns, {"name": "n", "base": "https://q.com", "model": "m", "key": "abcdefgh", "kind": "claude"})
    assert _read(ns)[0]["api"] == "anthropic"
    gps.provider_settings_action(ns, {"name": "n2", "base": "https://q.com", "model": "m", "key": "abcdefgh", "api": "weird"})
    assert "api" not in _read(ns)[0]


def test_save_upsert_replaces_same_name_and_filters_invalid_entries(tmp_path):
    ns = _ns(tmp_path)
    _seed(ns, [OLD, OTHER, {"name": "bad"}, "junk", {"base": "b", "model": "m", "name": "p1"}])
    gps.provider_settings_action(ns, {"name": "p1", "base": "https://api.x.com/v1", "model": "m", "key": "abcdefgh"})
    names = [x["name"] for x in _read(ns)]
    assert names == ["p1", "p2"]


def test_corrupt_or_nonlist_file_treated_empty(tmp_path):
    ns = _ns(tmp_path)
    with open(ns.path, "w") as f:
        f.write("{not json")
    r = gps.provider_settings_action(ns, {"name": "n", "base": "https://q.com", "model": "m", "key": "abcdefgh"})
    assert r["ok"] and len(_read(ns)) == 1
    _seed(ns, {"a": 1})
    gps.provider_settings_action(ns, {"name": "n", "base": "https://q.com", "model": "m", "key": "abcdefgh"})
    assert len(_read(ns)) == 1


def test_utf8_bom_file_read(tmp_path):
    ns = _ns(tmp_path)
    with open(ns.path, "w", encoding="utf-8-sig") as f:
        json.dump([OLD], f)
    gps.provider_settings_action(ns, {"name": "n", "base": "https://q.com", "model": "m", "key": "abcdefgh"})
    assert [x["name"] for x in _read(ns)] == ["n", "p1"]


# ---- delete ----
def test_delete(tmp_path):
    ns = _ns(tmp_path)
    _seed(ns, [OLD, OTHER])
    r = gps.provider_settings_action(ns, {"action": "delete", "name": "p1"})
    assert r == {"ok": True, "deleted": "p1", "state": "S"}
    assert [x["name"] for x in _read(ns)] == ["p2"]
    assert ns.calls["cool"] == [{"name": "p1"}]
    assert len(ns.calls["apply"]) == 1


def test_delete_errors(tmp_path):
    ns = _ns(tmp_path)
    _seed(ns, [OLD])
    assert gps.provider_settings_action(ns, {"action": "delete"}) == {"ok": False, "err": "Provider name is required."}
    assert gps.provider_settings_action(ns, {"action": "delete", "name": "zz"}) == {"ok": False, "err": "Provider not found."}
    assert ns.calls["write"] == []


# ---- activate ----
def test_activate_moves_first(tmp_path):
    ns = _ns(tmp_path)
    _seed(ns, [OLD, OTHER])
    r = gps.provider_settings_action(ns, {"action": "activate", "name": "p2"})
    assert r == {"ok": True, "active": "p2", "state": "S"}
    assert [x["name"] for x in _read(ns)] == ["p2", "p1"]
    assert ns.calls["cool"] == [{"name": "p2"}]


def test_activate_missing(tmp_path):
    ns = _ns(tmp_path)
    _seed(ns, [OLD])
    assert gps.provider_settings_action(ns, {"action": "activate", "name": "nope"}) == {"ok": False, "err": "Provider not found."}
    assert gps.provider_settings_action(ns, {"action": "activate"})["err"] == "Provider not found."


# ---- detect local ----
@pytest.mark.parametrize("act", ["detect_local", "detect-local", "local_models", "DETECT_LOCAL"])
def test_detect_local(tmp_path, act):
    ns = _ns(tmp_path)
    r = gps.provider_settings_action(ns, {"action": act, "base": "  http://localhost:1 "})
    assert r == {"ok": True, "found": True}
    assert ns.calls["detect"] == ["http://localhost:1"]
    assert ns.calls["write"] == []


# ---- test action ----
def test_test_basic_no_old(tmp_path):
    ns = _ns(tmp_path)
    r = gps.provider_settings_action(ns, {"action": "test", "base": "https://a.com/", "model": "m", "key": "kkkkkkkk"})
    assert r == {"ok": True, "tested": True}
    assert ns.calls["test"] == [("https://a.com", "kkkkkkkk", "m", "openai")]
    assert ns.calls["write"] == []


def test_test_inherits_from_old(tmp_path):
    ns = _ns(tmp_path)
    _seed(ns, [OLD])
    gps.provider_settings_action(ns, {"action": "test", "name": "p1"})
    assert ns.calls["test"] == [("https://api.x.com/v1", "RESOLVED:oldkey1234", "m1", "anthropic")]


def test_test_changed_base_needs_key_unless_local(tmp_path):
    ns = _ns(tmp_path)
    _seed(ns, [OLD])
    r = gps.provider_settings_action(ns, {"action": "test", "name": "p1", "base": "https://new.com"})
    assert r == {"ok": False, "err": "API key is required when changing the provider base URL."}
    gps.provider_settings_action(ns, {"action": "test", "name": "p1", "base": "http://localhost:9"})
    assert ns.calls["test"][-1][1] == LOCAL_KEY


def test_test_local_default_key_without_old(tmp_path):
    ns = _ns(tmp_path)
    gps.provider_settings_action(ns, {"action": "test", "base": "http://localhost:9", "model": "m"})
    assert ns.calls["test"] == [("http://localhost:9", LOCAL_KEY, "m", "openai")]


def test_test_invalid_url(tmp_path):
    ns = _ns(tmp_path)
    r = gps.provider_settings_action(ns, {"action": "test", "base": "nope", "model": "m", "key": "abcdefgh"})
    assert r == {"ok": False, "err": "Invalid base URL."}
    assert ns.calls["test"] == []


def test_test_api_mapping(tmp_path):
    ns = _ns(tmp_path)
    for given, want in [("claude", "anthropic"), ("google", "gemini"), ("", "openai"), ("zzz", "openai")]:
        gps.provider_settings_action(ns, {"action": "test", "base": "https://a.com", "model": "m", "key": "abcdefgh", "api": given})
        assert ns.calls["test"][-1][3] == want
    # old api overridden when payload api invalid; kept via kind fallback
    _seed(ns, [dict(OLD, api="", kind="gemini")])
    gps.provider_settings_action(ns, {"action": "test", "name": "p1", "api": "bad"})
    assert ns.calls["test"][-1][3] == "gemini"
    gps.provider_settings_action(ns, {"action": "test", "name": "p1", "api": "claude"})
    assert ns.calls["test"][-1][3] == "anthropic"


def test_test_runs_outside_lock(tmp_path):
    held = []
    lock = threading.Lock()

    def _tc(b, k, m, api="openai"):
        held.append(lock.locked())
        return {"ok": True}

    ns = _ns(tmp_path, _PROVIDER_FILE_LOCK=lock, _provider_test_connection=_tc)
    gps.provider_settings_action(ns, {"action": "test", "base": "https://a.com", "model": "m", "key": "abcdefgh"})
    assert held == [False]


def test_save_runs_under_lock(tmp_path):
    held = []
    lock = threading.Lock()
    ns = _ns(tmp_path, _PROVIDER_FILE_LOCK=lock)
    ns._provider_apply_active = lambda items: held.append(lock.locked())
    gps.provider_settings_action(ns, {"name": "n", "base": "https://a.com", "model": "m", "key": "abcdefgh"})
    assert held == [True]


# ---- secret hygiene ----
def test_errors_do_not_leak_key(tmp_path):
    ns = _ns(tmp_path)
    r = gps.provider_settings_action(ns, {"base": "https://a.com", "model": "m", "key": "sh"})
    assert "sh" not in json.dumps(r).replace("short", "").replace("should", "") or "key" in r["err"].lower()
    assert "secretvalue" not in json.dumps(gps.provider_settings_action(
        ns, {"action": "delete", "name": "x", "key": "secretvalue"}))


# ---- live seams ----
def test_live_seam_late_patch(tmp_path):
    ns = _ns(tmp_path)
    ns._provider_settings_state = lambda: {"state": "A"}
    assert gps.provider_settings_action(ns, {"action": "activate", "name": "x"})["ok"] is False
    _seed(ns, [OLD])
    assert gps.provider_settings_action(ns, {"action": "activate", "name": "p1"})["state"] == "A"
    ns._provider_settings_state = lambda: {"state": "B"}
    assert gps.provider_settings_action(ns, {"action": "activate", "name": "p1"})["state"] == "B"


def test_missing_dep_raises_attribute_error(tmp_path):
    ns = _ns(tmp_path)
    del ns._provider_write_file
    with pytest.raises(AttributeError):
        gps.provider_settings_action(ns, {})


# ---- wrapper ----
def test_wrapper_delegates_with_harness_module(monkeypatch):
    seen = {}

    def fake(harness, payload):
        seen["h"], seen["p"] = harness, payload
        return {"ok": "wrapped"}

    monkeypatch.setattr(g, "_provider_settings_action_core", fake)
    assert g._provider_settings_action({"a": 1}) == {"ok": "wrapped"}
    assert seen["h"] is g and seen["p"] == {"a": 1}


def test_wrapper_live_detect_local(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "_provider_file_path", lambda: str(tmp_path / "p.json"))
    monkeypatch.setattr(g, "_provider_detect_local", lambda b: {"ok": True, "base": b})
    assert g._provider_settings_action({"action": "detect_local", "base": "http://x"}) == {"ok": True, "base": "http://x"}


def test_wrapper_non_dict_payload(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "_provider_file_path", lambda: str(tmp_path / "p.json"))
    assert g._provider_settings_action(None) == {"ok": False, "err": "Model is required."}


def test_harness_has_all_deps():
    for n in ("_PROVIDER_FILE_LOCK", "_PROVIDER_LOCAL_KEY", "_llm_key_ok", "_provider_apply_active",
              "_provider_base_local", "_provider_clear_cooldown", "_provider_detect_local",
              "_provider_file_path", "_provider_settings_state", "_provider_test_connection",
              "_provider_validate_url", "_provider_write_file", "_resolve_provider_key",
              "json", "os", "re", "urllib"):
        assert hasattr(g, n), n
    assert hasattr(g.urllib, "parse")
