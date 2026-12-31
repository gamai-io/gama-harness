"""Offline characterization tests for gama_load_config.load_config and harness wrapper g.load_config."""
import json as _json
import os
import sys
import types

import pytest

import gama_load_config as glc
import gama_harness as g

ENV_KEYS = [
    "GAMA_HARNESS_TOKEN", "GAMA_HC_TOKEN", "HARNESS_TOKEN", "HARNESS_HC_TOKEN",
    "GAMA_HARNESS_TOKEN_OLD", "GAMA_BUS_SECRET", "GAMACODE_GATEWAY_TOKEN", "GAMA_WAHA_KEY",
    "GAMA_LLM_KEY", "GAMA_VISION_KEY", "HARNESS_LLM_BASE", "HARNESS_LLM_KEY", "HARNESS_MODEL",
    "HARNESS_VISION_MODEL", "HARNESS_HC_HOST", "HARNESS_SEARXNG_URL", "HARNESS_PORT",
    "HARNESS_HC_PORT",
]


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    fake = types.ModuleType("gama_secrets")
    fake.calls = 0

    def ensure_loaded():
        fake.calls += 1
    fake.ensure_loaded = ensure_loaded
    monkeypatch.setitem(sys.modules, "gama_secrets", fake)
    return fake


def _ns(data_dir, default=None, logs=None):
    logs = logs if logs is not None else []
    return types.SimpleNamespace(
        DATA_DIR=str(data_dir),
        DEFAULT_CONFIG=default if default is not None else {"port": 1, "model": "m", "llm": [{"key": ""}]},
        json=_json,
        log=lambda msg, lvl="info": logs.append((msg, lvl)),
        os=os,
    ), logs


def test_missing_file_returns_defaults_copy(tmp_path):
    ns, logs = _ns(tmp_path)
    cfg = glc.load_config(ns)
    assert cfg == ns.DEFAULT_CONFIG
    assert cfg is not ns.DEFAULT_CONFIG
    assert logs == []
    assert list(tmp_path.iterdir()) == []  # nothing written


def test_missing_data_dir_not_created(tmp_path):
    d = tmp_path / "nope"
    ns, _ = _ns(d)
    cfg = glc.load_config(ns)
    assert cfg["port"] == 1
    assert not d.exists()


def test_valid_json_merges_and_overrides(tmp_path):
    (tmp_path / "harness.json").write_text(_json.dumps({"port": 9, "extra": "x"}), encoding="utf-8")
    ns, logs = _ns(tmp_path)
    cfg = glc.load_config(ns)
    assert cfg["port"] == 9 and cfg["extra"] == "x" and cfg["model"] == "m"
    assert logs == []
    assert "extra" not in ns.DEFAULT_CONFIG


def test_unicode_file(tmp_path):
    (tmp_path / "harness.json").write_text(_json.dumps({"model": "šđč"}, ensure_ascii=False), encoding="utf-8")
    ns, _ = _ns(tmp_path)
    assert glc.load_config(ns)["model"] == "šđč"


@pytest.mark.parametrize("payload", ["[1, 2]", '"str"', "5", "null"])
def test_non_dict_json_ignored(tmp_path, payload):
    (tmp_path / "harness.json").write_text(payload, encoding="utf-8")
    ns, logs = _ns(tmp_path)
    assert glc.load_config(ns) == ns.DEFAULT_CONFIG
    assert logs == []


@pytest.mark.parametrize("payload", ["{bad", "", "{'a':1}"])
def test_corrupt_json_logs_warning_and_defaults(tmp_path, payload):
    (tmp_path / "harness.json").write_text(payload, encoding="utf-8")
    ns, logs = _ns(tmp_path)
    cfg = glc.load_config(ns)
    assert cfg == ns.DEFAULT_CONFIG
    assert len(logs) == 1
    msg, lvl = logs[0]
    assert msg.startswith("harness.json greska: ") and lvl == "warning"


def test_invalid_utf8_logged(tmp_path):
    (tmp_path / "harness.json").write_bytes(b"\xff\xfe\x00bad")
    ns, logs = _ns(tmp_path)
    assert glc.load_config(ns) == ns.DEFAULT_CONFIG
    assert len(logs) == 1 and logs[0][1] == "warning"


def test_read_error_directory(tmp_path):
    (tmp_path / "harness.json").mkdir()
    ns, logs = _ns(tmp_path)
    assert glc.load_config(ns) == ns.DEFAULT_CONFIG
    assert len(logs) == 1 and logs[0][0].startswith("harness.json greska:")


def test_open_raises_logged(tmp_path, monkeypatch):
    (tmp_path / "harness.json").write_text("{}", encoding="utf-8")
    ns, logs = _ns(tmp_path)

    def boom(*a, **k):
        raise PermissionError("denied")
    monkeypatch.setattr("builtins.open", boom)
    assert glc.load_config(ns) == ns.DEFAULT_CONFIG
    assert logs == [("harness.json greska: denied", "warning")]


def test_no_writes(tmp_path):
    (tmp_path / "harness.json").write_text('{"port": 2}', encoding="utf-8")
    before = (tmp_path / "harness.json").read_text()
    ns, _ = _ns(tmp_path)
    glc.load_config(ns)
    assert (tmp_path / "harness.json").read_text() == before
    assert [p.name for p in tmp_path.iterdir()] == ["harness.json"]


def test_secrets_ensure_loaded_called(_clean, tmp_path):
    ns, _ = _ns(tmp_path)
    glc.load_config(ns)
    assert _clean.calls == 1


def test_secrets_failure_swallowed(tmp_path, monkeypatch):
    fake = types.ModuleType("gama_secrets")

    def bad():
        raise RuntimeError("x")
    fake.ensure_loaded = bad
    monkeypatch.setitem(sys.modules, "gama_secrets", fake)
    ns, logs = _ns(tmp_path)
    assert glc.load_config(ns) == ns.DEFAULT_CONFIG
    assert logs == []


def test_token_env_priority(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_HC_TOKEN", "hc")
    monkeypatch.setenv("HARNESS_TOKEN", "ht")
    ns, _ = _ns(tmp_path)
    cfg = glc.load_config(ns)
    # HARNESS_TOKEN in env_map is applied later and overrides "token"
    assert cfg["token"] == "ht"
    assert cfg["hc_tok"] == "hc"


def test_token_first_env_wins_when_alone(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_HARNESS_TOKEN", "a")
    monkeypatch.setenv("GAMA_HC_TOKEN", "b")
    ns, _ = _ns(tmp_path)
    cfg = glc.load_config(ns)
    assert cfg["token"] == "a" and cfg["hc_tok"] == "b"


def test_other_secret_envs(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_HARNESS_TOKEN_OLD", "old")
    monkeypatch.setenv("GAMA_BUS_SECRET", "bus")
    monkeypatch.setenv("GAMACODE_GATEWAY_TOKEN", "gw")
    monkeypatch.setenv("GAMA_WAHA_KEY", "wk")
    ns, _ = _ns(tmp_path)
    cfg = glc.load_config(ns)
    assert (cfg["token_old"], cfg["bus_secret"], cfg["gateway_token"], cfg["waha_key"]) == ("old", "bus", "gw", "wk")


def test_empty_env_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_BUS_SECRET", "")
    ns, _ = _ns(tmp_path, default={"bus_secret": "keep"})
    assert glc.load_config(ns)["bus_secret"] == "keep"


def test_llm_key_override_shares_nested(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_LLM_KEY", "K")
    ns, _ = _ns(tmp_path)
    cfg = glc.load_config(ns)
    assert cfg["llm"][0]["key"] == "K"
    # shallow copy: nested list is shared with DEFAULT_CONFIG (characterization)
    assert ns.DEFAULT_CONFIG["llm"][0]["key"] == "K"


def test_llm_key_ignored_when_not_list(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_LLM_KEY", "K")
    ns, _ = _ns(tmp_path, default={"llm": "x"})
    assert glc.load_config(ns)["llm"] == "x"
    ns, _ = _ns(tmp_path, default={"llm": []})
    assert glc.load_config(ns)["llm"] == []


def test_llm_bad_element_swallowed(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_LLM_KEY", "K")
    ns, _ = _ns(tmp_path, default={"llm": ["notadict"]})
    assert glc.load_config(ns)["llm"] == ["notadict"]


def test_vision_key(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_VISION_KEY", "V")
    ns, _ = _ns(tmp_path, default={"vision": [{"key": ""}]})
    cfg = glc.load_config(ns)
    assert cfg["vision_key"] == "V" and cfg["vision"][0]["key"] == "V"
    ns, _ = _ns(tmp_path, default={"vision": [3]})
    assert glc.load_config(ns)["vision_key"] == "V"


def test_env_map_overrides_file(tmp_path, monkeypatch):
    (tmp_path / "harness.json").write_text(_json.dumps({"model": "file", "hc_host": "fh"}), encoding="utf-8")
    monkeypatch.setenv("HARNESS_MODEL", "envm")
    monkeypatch.setenv("HARNESS_LLM_BASE", "http://b")
    monkeypatch.setenv("HARNESS_LLM_KEY", "lk")
    monkeypatch.setenv("HARNESS_VISION_MODEL", "vm")
    monkeypatch.setenv("HARNESS_SEARXNG_URL", "http://s")
    ns, _ = _ns(tmp_path)
    cfg = glc.load_config(ns)
    assert cfg["model"] == "envm" and cfg["hc_host"] == "fh"
    assert cfg["llm_base"] == "http://b" and cfg["llm_key"] == "lk"
    assert cfg["vision_model"] == "vm" and cfg["searxng_url"] == "http://s"


def test_ports_int_and_invalid(tmp_path, monkeypatch):
    monkeypatch.setenv("HARNESS_PORT", "8080")
    monkeypatch.setenv("HARNESS_HC_PORT", "abc")
    ns, _ = _ns(tmp_path, default={"port": 1, "hc_port": 2})
    cfg = glc.load_config(ns)
    assert cfg["port"] == 8080 and cfg["hc_port"] == 2


def test_returned_dict_isolated_top_level(tmp_path):
    ns, _ = _ns(tmp_path)
    cfg = glc.load_config(ns)
    cfg["port"] = 999
    cfg["new"] = 1
    assert ns.DEFAULT_CONFIG["port"] == 1 and "new" not in ns.DEFAULT_CONFIG
    assert glc.load_config(ns)["port"] == 1


def test_repeated_calls_pick_up_changes(tmp_path):
    ns, logs = _ns(tmp_path)
    p = tmp_path / "harness.json"
    assert glc.load_config(ns)["port"] == 1
    p.write_text('{"port": 5}', encoding="utf-8")
    assert glc.load_config(ns)["port"] == 5
    p.write_text("{", encoding="utf-8")
    assert glc.load_config(ns)["port"] == 1
    assert len(logs) == 1
    p.unlink()
    assert glc.load_config(ns)["port"] == 1
    assert len(logs) == 1


def test_returns_dict_type(tmp_path):
    ns, _ = _ns(tmp_path)
    assert type(glc.load_config(ns)) is dict


def test_wrapper_forwards_live_harness(monkeypatch):
    seen = []

    def fake(h):
        seen.append(h)
        return {"sentinel": 1}
    monkeypatch.setattr(g, "load_config_core", fake)
    assert g.load_config() == {"sentinel": 1}
    assert seen == [sys.modules[g.__name__]]


def test_wrapper_uses_live_patched_data_dir(tmp_path, monkeypatch):
    (tmp_path / "harness.json").write_text('{"zz_marker": 7}', encoding="utf-8")
    monkeypatch.setattr(g, "DATA_DIR", str(tmp_path))
    assert g.load_config()["zz_marker"] == 7


def test_wrapper_uses_live_patched_log(tmp_path, monkeypatch):
    (tmp_path / "harness.json").write_text("{", encoding="utf-8")
    monkeypatch.setattr(g, "DATA_DIR", str(tmp_path))
    logs = []
    monkeypatch.setattr(g, "log", lambda m, l="info": logs.append((m, l)))
    g.load_config()
    assert len(logs) == 1 and logs[0][1] == "warning"
