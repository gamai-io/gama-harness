# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_vision_ask (offline, fake harness)."""
import os
import sys
import types

import pytest

import gama_harness as g
import gama_vision_ask as vam


class FakeResp:
    def __init__(self, payload=None, raise_exc=None):
        self.payload = payload if payload is not None else {}
        self.raise_exc = raise_exc

    def raise_for_status(self):
        if self.raise_exc:
            raise self.raise_exc

    def json(self):
        return self.payload


class Clock:
    def __init__(self, start=1000.0, step=0.0):
        self.t = start
        self.step = step

    def time(self):
        v = self.t
        self.t += self.step
        return v


def make_h(providers=None, post=None, vtext=None, gemini=None, config=None,
           keymap=None, requests_obj="default", clock=None, env=None):
    calls = {"post": [], "log": [], "gemini": [], "providers": [], "keys": [], "vtext": []}
    keymap = keymap or {}

    def _provider_list(kind):
        calls["providers"].append(kind)
        return providers if providers is not None else []

    def _resolve_provider_key(k):
        calls["keys"].append(k)
        return keymap.get(k, "")

    def _vision_gemini_openai(prompt, b64):
        calls["gemini"].append((prompt, b64))
        return gemini

    def _vision_text(j):
        calls["vtext"].append(j)
        if vtext is not None:
            return vtext(j)
        try:
            return j["choices"][0]["message"]["content"]
        except Exception:
            return ""

    def log(msg, *a, **k):
        calls["log"].append(msg)

    if requests_obj == "default":
        def _post(url, json=None, headers=None, timeout=None):
            calls["post"].append({"url": url, "json": json, "headers": headers, "timeout": timeout})
            if post is not None:
                return post(url, json, headers, timeout)
            return FakeResp({"choices": [{"message": {"content": "opis"}}]})
        requests_obj = types.SimpleNamespace(post=_post)

    osm = types.SimpleNamespace(environ=dict(env or {}))
    h = types.SimpleNamespace(
        CONFIG=config if config is not None else {},
        _provider_list=_provider_list,
        _resolve_provider_key=_resolve_provider_key,
        _vision_gemini_openai=_vision_gemini_openai,
        _vision_text=_vision_text,
        log=log,
        os=osm,
        requests=requests_obj,
        time=clock or Clock(),
    )
    h.calls = calls
    return h


@pytest.fixture(autouse=True)
def no_cluster_api(monkeypatch):
    # Disable the optional cluster-api path by default (module is imported lazily).
    monkeypatch.setitem(sys.modules, "gama_cluster_api",
                        types.SimpleNamespace(available=lambda: False))


PROV = {"base": "https://p.example/v1/", "model": "m1", "key": "K"}


def test_empty_b64():
    h = make_h()
    assert vam.vision_ask(h, "p", "") == {"ok": False, "err": "no image"}
    assert vam.vision_ask(h, "p", None) == {"ok": False, "err": "no image"}
    assert h.calls["gemini"] == []


def test_requests_missing():
    h = make_h(requests_obj=None)
    assert vam.vision_ask(h, "p", "abc") == {"ok": False, "err": "requests is not installed"}


def test_empty_prompt_still_proceeds():
    h = make_h(providers=[PROV])
    r = vam.vision_ask(h, "", "abc", skip_gemini=True)
    assert r["ok"] is True
    assert h.calls["post"][0]["json"]["messages"][0]["content"][0]["text"] == ""


def test_gemini_hit_short_circuits():
    res = {"ok": True, "message": {"content": "G"}, "via": "gemini"}
    h = make_h(providers=[PROV], gemini=res)
    assert vam.vision_ask(h, "p", "abc") is res
    assert h.calls["gemini"] == [("p", "abc")]
    assert h.calls["post"] == []
    assert h.calls["providers"] == []


def test_gemini_miss_falls_through():
    h = make_h(providers=[PROV], gemini=None)
    r = vam.vision_ask(h, "p", "abc", skip_gemini=False)
    assert h.calls["gemini"] == [("p", "abc")]
    assert r["ok"] and r["via"] == "m1"


def test_skip_gemini_true_never_calls_gemini():
    h = make_h(providers=[PROV], gemini={"ok": True})
    r = vam.vision_ask(h, "p", "abc", skip_gemini=True)
    assert h.calls["gemini"] == []
    assert r == {"ok": True, "message": {"content": "opis"}, "via": "m1"}


def test_request_shape_and_data_url():
    h = make_h(providers=[PROV], keymap={"K": "secret"})
    vam.vision_ask(h, "p", "RAW", skip_gemini=True)
    c = h.calls["post"][0]
    assert c["url"] == "https://p.example/v1/chat/completions"
    assert c["headers"] == {"Content-Type": "application/json", "Authorization": "Bearer secret"}
    assert c["json"]["model"] == "m1"
    assert c["json"]["temperature"] == 0.2 and c["json"]["max_tokens"] == 1024
    parts = c["json"]["messages"][0]["content"]
    assert parts[0] == {"type": "text", "text": "p"}
    assert parts[1]["image_url"]["url"] == "data:image/png;base64,RAW"
    assert h.calls["providers"] == ["vision"]
    assert h.calls["keys"] == ["K"]


def test_data_url_passthrough():
    h = make_h(providers=[PROV])
    vam.vision_ask(h, "p", "data:image/jpeg;base64,XX", skip_gemini=True)
    url = h.calls["post"][0]["json"]["messages"][0]["content"][1]["image_url"]["url"]
    assert url == "data:image/jpeg;base64,XX"


def test_no_key_no_auth_header():
    h = make_h(providers=[PROV], keymap={})
    vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert "Authorization" not in h.calls["post"][0]["headers"]


def test_gemini_host_key_from_env():
    p = {"base": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gm", "key": "k"}
    h = make_h(providers=[p], env={"GEMINI_API_KEY": "envkey"}, config={"gemini_key": "cfgkey"})
    vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert h.calls["post"][0]["headers"]["Authorization"] == "Bearer envkey"


def test_gemini_host_key_from_config():
    p = {"base": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gm"}
    h = make_h(providers=[p], config={"gemini_key": "cfgkey"})
    vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert h.calls["post"][0]["headers"]["Authorization"] == "Bearer cfgkey"


def test_gemini_host_key_missing_everywhere():
    p = {"base": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gm"}
    h = make_h(providers=[p])
    vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert "Authorization" not in h.calls["post"][0]["headers"]


def test_resolved_key_wins_over_env_for_gemini_host():
    p = {"base": "https://generativelanguage.googleapis.com/v1", "model": "gm", "key": "K"}
    h = make_h(providers=[p], keymap={"K": "resolved"}, env={"GEMINI_API_KEY": "envkey"})
    vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert h.calls["post"][0]["headers"]["Authorization"] == "Bearer resolved"


def test_default_model_when_missing():
    h = make_h(providers=[{"base": "https://p/v1"}])
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert h.calls["post"][0]["json"]["model"] == "gemini-3.8-flash"
    assert r["via"] is None


def test_provider_without_base_skipped():
    h = make_h(providers=[{"model": "nobase"}, {"base": "", "model": "empty"}, PROV])
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert len(h.calls["post"]) == 1
    assert r["via"] == "m1"


def test_no_providers_error():
    h = make_h(providers=[])
    assert vam.vision_ask(h, "p", "x", skip_gemini=True) == {"ok": False, "err": "vision error: None"}


def test_only_no_base_providers_error():
    h = make_h(providers=[{"model": "x"}])
    assert vam.vision_ask(h, "p", "x", skip_gemini=True) == {"ok": False, "err": "vision error: None"}


def test_http_error_then_next_provider_success():
    p2 = {"base": "https://q/v1", "model": "m2"}
    n = {"i": 0}

    def post(url, js, hd, to):
        n["i"] += 1
        if n["i"] == 1:
            return FakeResp(raise_exc=RuntimeError("500 boom"))
        return FakeResp({"choices": [{"message": {"content": "ok2"}}]})

    h = make_h(providers=[PROV, p2], post=post)
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert r == {"ok": True, "message": {"content": "ok2"}, "via": "m2"}


def test_all_providers_error_reports_last():
    p2 = {"base": "https://q/v1", "model": "m2"}

    def post(url, js, hd, to):
        raise TimeoutError("timed out " + "x" * 300)

    h = make_h(providers=[PROV, p2], post=post)
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert r["ok"] is False
    assert r["err"].startswith("vision error: m2: timed out")
    # error text truncated to 120 chars
    assert r["err"] == "vision error: m2: " + ("timed out " + "x" * 300)[:120]


def test_json_decode_error_caught():
    class Bad:
        def raise_for_status(self):
            pass

        def json(self):
            raise ValueError("bad json")

    h = make_h(providers=[PROV], post=lambda *a: Bad())
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert r == {"ok": False, "err": "vision error: m1: bad json"}


def test_empty_text_continues_and_reports():
    h = make_h(providers=[PROV], vtext=lambda j: "")
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert r == {"ok": False, "err": "vision error: prazan odgovor (m1)"}
    assert h.calls["vtext"]


def test_empty_text_then_next_provider_ok():
    p2 = {"base": "https://q/v1", "model": "m2"}
    outs = iter(["", "fine"])
    h = make_h(providers=[PROV, p2], vtext=lambda j: next(outs))
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert r["via"] == "m2" and r["message"]["content"] == "fine"


def test_timeout_capped_at_8(monkeypatch):
    h = make_h(providers=[PROV], env={"GAMA_VISION_TIMEOUT": "100"})
    vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert h.calls["post"][0]["timeout"] == 8.0


def test_timeout_small_env_value():
    h = make_h(providers=[PROV], env={"GAMA_VISION_TIMEOUT": "5"})
    vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert h.calls["post"][0]["timeout"] == 5.0


def test_timeout_empty_env_defaults():
    h = make_h(providers=[PROV], env={"GAMA_VISION_TIMEOUT": ""})
    vam.vision_ok = None
    vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert h.calls["post"][0]["timeout"] == 8.0


def test_overall_deadline_expired():
    class Jump:
        def __init__(self):
            self.n = 0

        def time(self):
            self.n += 1
            return 0.0 if self.n == 1 else 10000.0

    h = make_h(providers=[PROV], clock=Jump())
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert r == {"ok": False, "err": "vision error:  | vision ukupni rok istekao"}
    assert h.calls["post"] == []


def test_deadline_after_first_failure_appends():
    p2 = {"base": "https://q/v1", "model": "m2"}

    class Clk:
        def __init__(self):
            self.t = 0.0

        def time(self):
            return self.t

    clk = Clk()

    def post(url, js, hd, to):
        clk.t += 100.0
        raise RuntimeError("slow")

    h = make_h(providers=[PROV, p2], post=post, clock=clk)
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert r["err"] == "vision error: m1: slow | vision ukupni rok istekao"
    assert len(h.calls["post"]) == 1


def test_trailing_slash_base_stripped():
    h = make_h(providers=[{"base": "https://a/v1///", "model": "m"}])
    vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert h.calls["post"][0]["url"] == "https://a/v1/chat/completions"


# ---- cluster api path ----

def _install_cluster(monkeypatch, available=True, result="CAP", raises=None, store=None):
    def chat_image(prompt, raw, model=None, max_tokens=None, timeout=None):
        if store is not None:
            store.update(prompt=prompt, raw=raw, model=model, max_tokens=max_tokens, timeout=timeout)
        if raises:
            raise raises
        return result

    monkeypatch.setitem(sys.modules, "gama_cluster_api",
                        types.SimpleNamespace(available=lambda: available, chat_image=chat_image))


def test_cluster_api_success_default_mode(monkeypatch):
    store = {}
    _install_cluster(monkeypatch, store=store)
    h = make_h(providers=[PROV], clock=Clock(100.0, 0.0))
    r = vam.vision_ask(h, "opisi sliku", "data:image/png;base64,RAWB", skip_gemini=True)
    assert r == {"ok": True, "message": {"content": "CAP"}, "via": "cluster_api-Qwen/Qwen3.8-27B", "ms": 0}
    assert store["raw"] == "RAWB" and store["max_tokens"] == 1400 and store["timeout"] == 60.0
    assert h.calls["post"] == []


def test_cluster_api_skipped_for_coordinate_prompt_in_desc_mode(monkeypatch):
    _install_cluster(monkeypatch)
    h = make_h(providers=[PROV])
    r = vam.vision_ask(h, "klikni na dugme", "x", skip_gemini=True)
    assert r["via"] == "m1"


def test_cluster_api_used_for_coordinate_prompt_when_mode_not_desc(monkeypatch):
    _install_cluster(monkeypatch)
    h = make_h(providers=[PROV], env={"GAMA_VISION_cluster_api": "on"})
    r = vam.vision_ask(h, "klikni", "x", skip_gemini=True)
    assert r["via"].startswith("cluster_api-")


def test_cluster_api_disabled(monkeypatch):
    _install_cluster(monkeypatch)
    for off in ("0", "false", "no", "off", "OFF"):
        h = make_h(providers=[PROV], env={"GAMA_VISION_cluster_api": off})
        r = vam.vision_ask(h, "p", "x", skip_gemini=True)
        assert r["via"] == "m1"


def test_cluster_api_custom_model_timeout(monkeypatch):
    store = {}
    _install_cluster(monkeypatch, store=store)
    h = make_h(env={"GAMA_VISION_cluster_api_MODEL": "M", "GAMA_VISION_cluster_api_TIMEOUT": "7",
                    "GAMA_VISION_MAX_TOKENS": "50"})
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert r["via"] == "cluster_api-M"
    assert store["timeout"] == 7.0 and store["max_tokens"] == 50


def test_cluster_api_exception_logged_and_falls_back(monkeypatch):
    _install_cluster(monkeypatch, raises=RuntimeError("down"))
    h = make_h(providers=[PROV])
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert r["via"] == "m1"
    assert h.calls["log"] == ["VISION_cluster_api_V1 fallback: down"]


def test_cluster_api_empty_result_falls_back(monkeypatch):
    _install_cluster(monkeypatch, result="")
    h = make_h(providers=[PROV])
    assert vam.vision_ask(h, "p", "x", skip_gemini=True)["via"] == "m1"
    assert h.calls["log"] == []


def test_cluster_api_unavailable_falls_back(monkeypatch):
    _install_cluster(monkeypatch, available=False)
    h = make_h(providers=[PROV])
    assert vam.vision_ask(h, "p", "x", skip_gemini=True)["via"] == "m1"


def test_cluster_api_import_error_logged(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_cluster_api", None)  # forces ImportError
    h = make_h(providers=[PROV])
    r = vam.vision_ask(h, "p", "x", skip_gemini=True)
    assert r["via"] == "m1"
    assert len(h.calls["log"]) == 1 and h.calls["log"][0].startswith("VISION_cluster_api_V1 fallback:")


# ---- wrapper ----

def test_wrapper_default_skip_gemini_false(monkeypatch):
    seen = {}

    def fake(harness, prompt, b64, skip_gemini=None):
        seen.update(h=harness, prompt=prompt, b64=b64, skip=skip_gemini)
        return {"ok": True}

    monkeypatch.setattr(g, "vision_ask_core", fake)
    assert g.vision_ask("P", "B") == {"ok": True}
    assert seen["h"] is sys.modules[g.__name__]
    assert (seen["prompt"], seen["b64"], seen["skip"]) == ("P", "B", False)


def test_wrapper_forwards_keyword_and_positional(monkeypatch):
    seen = []

    def fake(harness, prompt, b64, skip_gemini=None):
        seen.append(skip_gemini)
        return {}

    monkeypatch.setattr(g, "vision_ask_core", fake)
    g.vision_ask("P", "B", skip_gemini=True)
    g.vision_ask("P", "B", True)
    assert seen == [True, True]
