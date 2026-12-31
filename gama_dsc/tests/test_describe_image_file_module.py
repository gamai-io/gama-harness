"""Offline characterization tests for gama_describe_image_file.describe_image_file and harness wrapper g._describe_image_file."""
import hashlib
import json
import os
import re
import time
import types
import uuid

import pytest

import gama_describe_image_file as mod
import gama_harness as g

LONG = "Crvena kocka lijevo, plava kugla desno, tekst 'ABC' na zelenoj pozadini, bijela pozadina iza svega."


def _ck(raw):
    return "/tmp/gama_vision_cache/%s.json" % hashlib.sha256(raw).hexdigest()[:32]


@pytest.fixture
def img(tmp_path):
    raw = b"IMG-" + uuid.uuid4().hex.encode()
    p = tmp_path / "x.png"
    p.write_bytes(raw)
    ck = _ck(raw)
    if os.path.exists(ck):
        os.remove(ck)
    yield p, raw, ck
    if os.path.exists(ck):
        os.remove(ck)


def _ns(**kw):
    calls = {"gemini": [], "local": [], "vast": [], "ask": [], "bbox": []}
    logs = []
    gem = kw.pop("gemini", {})
    local = kw.pop("local", {})
    vast = kw.pop("vast", {})
    ask = kw.pop("ask", {})
    ask_seq = kw.pop("ask_seq", None)
    bbox = kw.pop("bbox", "")

    def _gemini(prompt, b64):
        calls["gemini"].append((prompt, b64))
        return gem

    def _local(prompt, b64, timeout=None):
        calls["local"].append((prompt, b64, timeout))
        return local

    def _vast(prompt, b64, timeout=None):
        calls["vast"].append((prompt, b64, timeout))
        return vast

    def _ask(prompt, b64, skip_gemini=False):
        calls["ask"].append((prompt, b64, skip_gemini))
        if ask_seq is not None:
            return ask_seq.pop(0)
        return ask

    def _bbox(t):
        calls["bbox"].append(t)
        return bbox

    ns = types.SimpleNamespace(
        _VLM_DOWN=kw.pop("vlm_down", [0]),
        _bbox_to_desc=_bbox,
        _re=re,
        _shrink_b64=lambda b: "S:" + b,
        _vision_gemini_openai=_gemini,
        _vision_local_vl=_local,
        _vision_text=lambda v: (v or {}).get("text", "") if isinstance(v, dict) else "",
        _vision_vast=_vast,
        json=json,
        log=lambda m: logs.append(m),
        os=kw.pop("os_mod", os),
        time=kw.pop("time_mod", time),
        vision_ask=_ask,
    )
    ns.calls, ns.logs = calls, logs
    return ns


def test_missing_file_returns_empty(tmp_path):
    ns = _ns()
    assert mod.describe_image_file(ns, str(tmp_path / "nope.png")) == ("", "")
    assert ns.calls["gemini"] == []


def test_empty_file_falls_through_providers(tmp_path):
    p = tmp_path / "e.png"
    p.write_bytes(b"")
    ck = _ck(b"")
    if os.path.exists(ck):
        os.remove(ck)
    ns = _ns()
    try:
        assert mod.describe_image_file(ns, str(p)) == ("", None)
    finally:
        if os.path.exists(ck):
            os.remove(ck)


def test_oversized_file_is_read_and_shrunk(tmp_path, monkeypatch):
    raw = b"BIG" + uuid.uuid4().bytes * 200000  # ~3 MB
    p = tmp_path / "big.png"
    p.write_bytes(raw)
    ck = _ck(raw)
    seen = {}
    ns = _ns(gemini={"ok": True, "text": LONG, "via": "gemini"})
    ns._shrink_b64 = lambda b: seen.setdefault("len", len(b)) and "SHRUNK"
    try:
        assert mod.describe_image_file(ns, str(p)) == (LONG, "gemini")
    finally:
        if os.path.exists(ck):
            os.remove(ck)
    assert seen["len"] > 4_000_000
    assert ns.calls["gemini"][0][1] == "SHRUNK"
    assert ns.calls["local"] == []  # gemini success skips the local VLM


def test_gemini_success_writes_cache_and_default_prompt_overridden(img):
    p, raw, ck = img
    ns = _ns(gemini={"ok": True, "text": LONG, "via": "gemini"})
    assert mod.describe_image_file(ns, str(p), prompt="custom") == (LONG, "gemini")
    sent_prompt = ns.calls["gemini"][0][0]
    assert sent_prompt.startswith("Opiši sliku kratko i konkretno")  # caller prompt is overridden
    data = json.load(open(ck, encoding="utf-8"))
    assert data["text"] == LONG and data["via"] == "gemini" and isinstance(data["ts"], float)


def test_cache_hit_skips_providers(img):
    p, raw, ck = img
    os.makedirs(os.path.dirname(ck), exist_ok=True)
    json.dump({"text": "cached txt", "via": "gemini", "ts": 1}, open(ck, "w", encoding="utf-8"))
    ns = _ns()
    assert mod.describe_image_file(ns, str(p)) == ("cached txt", "gemini")
    assert ns.calls["gemini"] == [] and ns.calls["ask"] == []
    assert any("VISION_CACHE_V1 hit" in m for m in ns.logs)


def test_cache_hit_default_via(img):
    p, raw, ck = img
    os.makedirs(os.path.dirname(ck), exist_ok=True)
    json.dump({"text": "t"}, open(ck, "w", encoding="utf-8"))
    assert mod.describe_image_file(_ns(), str(p)) == ("t", "cache")


def test_cache_expired_is_miss(img):
    p, raw, ck = img
    os.makedirs(os.path.dirname(ck), exist_ok=True)
    json.dump({"text": "old", "via": "x"}, open(ck, "w", encoding="utf-8"))
    old = time.time() - 7200
    os.utime(ck, (old, old))
    ns = _ns(gemini={"ok": True, "text": LONG, "via": "gemini"})
    assert mod.describe_image_file(ns, str(p)) == (LONG, "gemini")
    assert json.load(open(ck, encoding="utf-8"))["text"] == LONG


def test_cache_empty_text_is_miss(img):
    p, raw, ck = img
    os.makedirs(os.path.dirname(ck), exist_ok=True)
    json.dump({"text": "", "via": "x"}, open(ck, "w", encoding="utf-8"))
    ns = _ns(gemini={"ok": True, "text": LONG, "via": "gemini"})
    assert mod.describe_image_file(ns, str(p)) == (LONG, "gemini")


def test_corrupt_cache_disables_caching_but_still_works(img):
    p, raw, ck = img
    os.makedirs(os.path.dirname(ck), exist_ok=True)
    open(ck, "w").write("{not json")
    ns = _ns(gemini={"ok": True, "text": LONG, "via": "gemini"})
    assert mod.describe_image_file(ns, str(p)) == (LONG, "gemini")
    # _ck was set to None in the except -> corrupt file is left untouched
    assert open(ck).read() == "{not json"


def test_local_vl_used_when_gemini_empty(img):
    p, raw, ck = img
    ns = _ns(gemini={}, local={"ok": True, "text": LONG, "via": "local-vl"})
    # no color-word problem: LONG has colors and >=80 chars
    assert mod.describe_image_file(ns, str(p)) == (LONG, "local-vl")
    prompt, b64, timeout = ns.calls["local"][0]
    assert timeout == 10
    assert not b64.startswith("S:")  # raw b64 (not shrunk) goes to local VL
    assert ns.calls["vast"] == [] and ns.calls["ask"] == []


def test_cloud_first_skips_local_and_goes_vast(img, monkeypatch):
    p, raw, ck = img
    monkeypatch.setenv("GAMA_VISION_CLOUD_FIRST", "yes")
    ns = _ns(gemini={}, local={"ok": True, "text": "NO"}, vast={"ok": True, "text": LONG, "via": "vast"},
             ask={"ok": True, "text": LONG, "via": "ask"})
    # cloud-first: local skipped, vast skipped too (not _cloud_first false) -> vision_ask
    res = mod.describe_image_file(ns, str(p))
    assert ns.calls["local"] == [] and ns.calls["vast"] == []
    assert ns.calls["ask"][0][2] is True
    assert res == (LONG, "ask")


def test_vast_fallback_after_local_failure(img, monkeypatch):
    p, raw, ck = img
    monkeypatch.delenv("GAMA_VISION_CLOUD_FIRST", raising=False)
    ns = _ns(local={"ok": False}, vast={"ok": True, "text": LONG, "via": "vast"})
    assert mod.describe_image_file(ns, str(p)) == (LONG, "vast")
    assert ns.calls["vast"][0][2] == 20
    assert ns.calls["ask"] == []


def test_vlm_down_skips_vast(img, monkeypatch):
    p, raw, ck = img
    monkeypatch.delenv("GAMA_VISION_CLOUD_FIRST", raising=False)
    ns = _ns(local={}, vast={"ok": True, "text": "X"}, vlm_down=[time.time() + 100],
             ask={"ok": True, "text": LONG, "via": "ask"})
    assert mod.describe_image_file(ns, str(p)) == (LONG, "ask")
    assert ns.calls["vast"] == []


def test_vlm_down_bad_value_treated_as_up(img):
    p, raw, ck = img
    ns = _ns(local={}, vlm_down=["bad"], vast={"ok": True, "text": LONG, "via": "vast"})
    assert mod.describe_image_file(ns, str(p)) == (LONG, "vast")


def test_all_providers_fail_returns_empty_and_no_cache(img):
    p, raw, ck = img
    ns = _ns()
    assert mod.describe_image_file(ns, str(p)) == ("", None)
    assert not os.path.exists(ck)


def test_vision_ask_returns_none_handled(img):
    p, raw, ck = img
    ns = _ns(ask=None)
    assert mod.describe_image_file(ns, str(p)) == ("", None)


def test_bbox_fast_return(img):
    p, raw, ck = img
    ns = _ns(local={"ok": True, "text": '[{"bbox_2d": [1,2,3,4]}]', "via": "local-vl"}, bbox="Na slici: kvadrat.")
    assert mod.describe_image_file(ns, str(p)) == ("Na slici: kvadrat.", "local-vl+bbox")
    assert json.load(open(ck, encoding="utf-8"))["via"] == "local-vl+bbox"
    assert any("BBOX_FAST_RETURN_V1" in m for m in ns.logs)
    assert ns.calls["vast"] == [] and ns.calls["ask"] == []


def test_short_text_triggers_bbox_attempt_and_reset_when_none(img):
    p, raw, ck = img
    ns = _ns(local={"ok": True, "text": "short", "via": "local-vl"}, bbox="",
             vast={"ok": True, "text": LONG, "via": "vast"})
    assert mod.describe_image_file(ns, str(p)) == (LONG, "vast")
    assert ns.calls["bbox"] == ["short"]


def test_bbox_fast_return_default_via_when_missing(img):
    p, raw, ck = img
    ns = _ns(local={"ok": True, "text": "{bbox}", "via": ""}, bbox="D")
    assert mod.describe_image_file(ns, str(p)) == ("D", "local-vl+bbox")


def test_bbox_flag_on_final_result_converts(img):
    p, raw, ck = img
    ns = _ns(vast={"ok": True, "text": LONG, "via": "vast", "bbox": True}, bbox="Boxed crvena plava zelena " * 5)
    txt, via = mod.describe_image_file(ns, str(p))
    assert via == "vast+bbox" and txt.startswith("Boxed")


def test_quality_retry_when_no_color_replaces_with_longer(img):
    p, raw, ck = img
    ns = _ns(vast={"ok": True, "text": "Neki oblik i tekst bez boje", "via": "vast"},
             ask={"ok": True, "text": "Duži opis: crvena kocka, plavi krug, tekst ABC", "via": "ask2"})
    txt, via = mod.describe_image_file(ns, str(p))
    assert (txt, via) == ("Duži opis: crvena kocka, plavi krug, tekst ABC", "ask2")
    assert ns.calls["ask"][0][2] is False
    assert any("VISION_QUALITY_RETRY_V1" in m for m in ns.logs)
    assert json.load(open(ck, encoding="utf-8"))["via"] == "ask2"


def test_quality_retry_keeps_original_if_retry_not_longer(img):
    p, raw, ck = img
    ns = _ns(vast={"ok": True, "text": "Neki oblik i tekst bez boje", "via": "vast"},
             ask={"ok": True, "text": "kratko", "via": "ask2"})
    assert mod.describe_image_file(ns, str(p)) == ("Neki oblik i tekst bez boje", "vast")


def test_no_quality_retry_for_gemini_via(img):
    p, raw, ck = img
    ns = _ns(gemini={"ok": True, "text": "bez boje ali dovoljno dug opis " * 4, "via": "gemini-flash"})
    txt, via = mod.describe_image_file(ns, str(p))
    assert via == "gemini-flash" and ns.calls["ask"] == []


def test_ok_flag_required_for_local_result(img):
    p, raw, ck = img
    # local text w/o ok=True is not accepted; falls to vast
    ns = _ns(local={"ok": False, "text": LONG, "via": "local-vl"}, vast={"ok": True, "text": LONG, "via": "vast"})
    assert mod.describe_image_file(ns, str(p))[1] == "vast"


def test_cache_write_failure_is_swallowed(img):
    p, raw, ck = img

    class _OS:
        path = os.path
        environ = os.environ

        @staticmethod
        def makedirs(*a, **k):
            raise OSError("ro")

    ns = _ns(gemini={"ok": True, "text": LONG, "via": "gemini"}, os_mod=_OS)
    # _OS lacks isfile -> first try block fails -> _ck None; still returns result
    assert mod.describe_image_file(ns, str(p)) == (LONG, "gemini")
    assert not os.path.exists(ck)


def test_provider_exception_returns_empty(img):
    p, raw, ck = img
    ns = _ns()

    def boom(prompt, b64):
        raise RuntimeError("x")

    ns._vision_gemini_openai = boom
    assert mod.describe_image_file(ns, str(p)) == ("", "")


def test_missing_harness_attr_returns_attribute_error(img):
    p, raw, ck = img
    ns = _ns()
    del ns.vision_ask
    with pytest.raises(AttributeError):
        mod.describe_image_file(ns, str(p))


def test_wrapper_default_prompt_and_forwarding(monkeypatch):
    seen = {}

    def fake(h, path, prompt="?"):
        seen["args"] = (h, path, prompt)
        return ("t", "v")

    monkeypatch.setattr(g, "_describe_image_file_core", fake)
    assert g._describe_image_file("/p.png") == ("t", "v")
    assert seen["args"][0] is g and seen["args"][1] == "/p.png"
    assert seen["args"][2] == "Opiši detaljno šta vidiš na slici."
    g._describe_image_file("/q.png", "pr")
    assert seen["args"][2] == "pr"
    g._describe_image_file("/q.png", prompt="kw")
    assert seen["args"][2] == "kw"


def test_wrapper_live_missing_file(tmp_path):
    assert g._describe_image_file(str(tmp_path / "none.png")) == ("", "")


def test_module_exposes_function_and_harness_has_deps():
    assert callable(mod.describe_image_file)
    for name in ("_VLM_DOWN", "_bbox_to_desc", "_re", "_shrink_b64", "_vision_gemini_openai", "_vision_local_vl",
                 "_vision_text", "_vision_vast", "json", "log", "os", "time", "vision_ask"):
        assert hasattr(g, name), name
