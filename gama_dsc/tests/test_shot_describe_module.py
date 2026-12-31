"""Offline characterization tests for gama_shot_describe.shot_describe_fast and harness wrapper."""
import base64
import os
import threading
import time
import types

import pytest

import gama_shot_describe as sd

BIG_B64 = base64.b64encode(b"\x89PNG" + b"x" * 3000).decode()
SMALL_B64 = base64.b64encode(b"tiny").decode()


def make_h(tmp_path, **ov):
    calls = {"log": [], "fleet": [], "vision": [], "vast": [], "shrink": []}

    def fleet_hc(node, cmd, timeout=0):
        calls["fleet"].append((node, cmd, timeout))
        return {"ok": True, "out": {"b64": BIG_B64}}

    def extract(d):
        return d.get("b64") if isinstance(d, dict) else None

    def vision_ask(prompt, b64, skip_gemini=False):
        calls["vision"].append((prompt, b64, skip_gemini))
        return {"ok": True, "text": "Desktop sa prozorom."}

    def vast(prompt, b64, timeout=0):
        calls["vast"].append((prompt, b64, timeout))
        return {"ok": True, "text": "vast opis"}

    def shrink(b, n):
        calls["shrink"].append((b, n))
        return b

    ns = dict(
        DATA_DIR=str(tmp_path),
        _deep_b64=lambda r: None,
        _extract_b64=extract,
        _named_remote_node=lambda t: None,
        _shrink_b64=shrink,
        _vision_text=lambda v: (v or {}).get("text", ""),
        _vision_vast=vast,
        fleet_hc=fleet_hc,
        log=lambda m: calls["log"].append(m),
        os=os,
        time=time,
        vision_ask=vision_ask,
    )
    ns.update(ov)
    h = types.SimpleNamespace(**ns)
    h.calls = calls
    return h


def _no_vision(p, b, skip_gemini=False):
    return {"ok": False, "err": "e0"}


def test_success_default_node(tmp_path):
    h = make_h(tmp_path)
    r = sd.shot_describe_fast(h, "screenshot")
    assert r["ok"] is True and r["steps"] == 1 and r["fastpath"] == "shot_desc"
    assert r["say"].startswith("**Ekran — workstation**\nDesktop sa prozorom.")
    assert r["file"] and os.path.getsize(r["file"]) > 1000
    assert r["file"].startswith(os.path.join(str(tmp_path), "out", "shot_workstation_"))
    assert "[FILE: %s]" % r["file"] in r["say"]
    assert [t["tool"] for t in r["trajectory"]] == ["hc", "vision"]
    assert h.calls["fleet"][0] == ("workstation", "screenshot_b64", 120)
    assert h.calls["vision"][0][2] is True
    assert h.calls["shrink"][0][1] == 640
    assert h.calls["vast"] == []
    assert "SHOT_DESC_CAP_V1" in h.calls["log"][0]


def test_named_node_and_node_exception(tmp_path):
    h = make_h(tmp_path, _named_remote_node=lambda t: "laptop")
    r = sd.shot_describe_fast(h, "x")
    assert "laptop" in r["say"]
    assert h.calls["fleet"][0][0] == "laptop"

    def boom(t):
        raise RuntimeError("x")

    h = make_h(tmp_path, _named_remote_node=boom)
    assert "workstation" in sd.shot_describe_fast(h, "x")["say"]


def test_b64_deep_fallback(tmp_path):
    h = make_h(tmp_path,
               fleet_hc=lambda n, c, timeout=0: {"ok": True, "out": {"zzz": 1}},
               _deep_b64=lambda r: BIG_B64)
    assert sd.shot_describe_fast(h, "x")["ok"] is True


def test_b64_extract_whole_result_fallback(tmp_path):
    h = make_h(tmp_path, fleet_hc=lambda n, c, timeout=0: {"b64": BIG_B64})
    assert sd.shot_describe_fast(h, "x")["ok"] is True


def test_no_image_returns_failure(tmp_path):
    h = make_h(tmp_path, fleet_hc=lambda n, c, timeout=0: {"ok": False})
    r = sd.shot_describe_fast(h, "x")
    assert r["ok"] is False and r["err"] == "screenshot timeout" and r["steps"] == 0
    assert r["say"] == "Screenshot failed on **workstation** (no image)."
    assert r["trajectory"] == [{"tool": "hc", "args": {"host": "workstation", "cmd": "screenshot_b64"}, "ok": False}]
    assert h.calls["vision"] == []


def test_fleet_exception_becomes_no_image(tmp_path):
    def bad(n, c, timeout=0):
        raise OSError("down")

    h = make_h(tmp_path, fleet_hc=bad)
    r = sd.shot_describe_fast(h, "x")
    assert r["ok"] is False and r["steps"] == 0


def test_screenshot_thread_timeout(tmp_path, monkeypatch):
    class FakeThread:
        def __init__(self, target=None, daemon=None):
            pass

        def start(self):
            pass

        def join(self, t=None):
            pass

        def is_alive(self):
            return True

    monkeypatch.setattr(threading, "Thread", FakeThread)
    h = make_h(tmp_path)
    r = sd.shot_describe_fast(h, "x")
    assert r["ok"] is False and r["err"] == "screenshot timeout" and r["steps"] == 0
    assert "did not arrive within 30s" in r["say"] and "workstation" in r["say"]


def test_small_image_no_file(tmp_path):
    h = make_h(tmp_path, fleet_hc=lambda n, c, timeout=0: {"out": {"b64": SMALL_B64}})
    r = sd.shot_describe_fast(h, "x")
    assert r["ok"] is True and r["file"] is None
    assert "[FILE" not in r["say"]


def test_invalid_b64_no_file(tmp_path):
    h = make_h(tmp_path, fleet_hc=lambda n, c, timeout=0: {"out": {"b64": "!"}})
    r = sd.shot_describe_fast(h, "x")
    assert r["file"] is None


def test_vision_fallback_to_vast(tmp_path):
    h = make_h(tmp_path, vision_ask=_no_vision)
    r = sd.shot_describe_fast(h, "x")
    assert r["ok"] is True and "vast opis" in r["say"]
    assert h.calls["vast"][0][2] == 10


def test_vision_all_fail_with_file(tmp_path):
    h = make_h(tmp_path, vision_ask=_no_vision, _vision_vast=lambda p, b, timeout=0: None)
    r = sd.shot_describe_fast(h, "x")
    assert r["ok"] is True and r["file"]
    assert "description unavailable (e0)" in r["say"]
    assert r["trajectory"][1] == {"tool": "vision", "args": {"path": r["file"]}, "ok": False, "err": "e0"}


def test_vision_error_truncated_to_160(tmp_path):
    h = make_h(tmp_path, vision_ask=lambda p, b, skip_gemini=False: None,
               _vision_vast=lambda p, b, timeout=0: {"ok": False, "err": "E" * 500})
    r = sd.shot_describe_fast(h, "x")
    assert "(%s)" % ("E" * 160) in r["say"] and "E" * 161 not in r["say"]


def test_vision_none_default_message(tmp_path):
    h = make_h(tmp_path, vision_ask=lambda p, b, skip_gemini=False: None,
               _vision_vast=lambda p, b, timeout=0: None)
    r = sd.shot_describe_fast(h, "x")
    assert "vision nedostupan" in r["say"]


def test_vision_exception(tmp_path):
    def boom(*a, **k):
        raise RuntimeError("kaboom")

    h = make_h(tmp_path, vision_ask=boom)
    r = sd.shot_describe_fast(h, "x")
    assert "kaboom" in r["say"]


def test_failure_without_file(tmp_path):
    bad = {"ok": False, "err": "bad"}
    h = make_h(tmp_path, fleet_hc=lambda n, c, timeout=0: {"out": {"b64": SMALL_B64}},
               vision_ask=lambda p, b, skip_gemini=False: bad,
               _vision_vast=lambda p, b, timeout=0: bad)
    r = sd.shot_describe_fast(h, "x")
    assert r["ok"] is False and r["err"] == "vision failed: bad" and r["file"] is None
    assert r["say"] == "Screenshot was taken, but vision analysis failed: bad."
    assert r["steps"] == 1


def test_vision_timeout_shape(tmp_path, monkeypatch):
    real = threading.Thread
    gate = threading.Event()
    state = {"n": 0}

    class T(real):
        def join(self, t=None):
            state["n"] += 1
            if state["n"] == 2:  # vision thread: skip waiting
                return None
            return super().join(t)

    def slow(*a, **k):
        gate.wait(5)
        return {"ok": True, "text": "late"}

    h = make_h(tmp_path, vision_ask=slow)
    monkeypatch.setattr(threading, "Thread", T)
    try:
        r = sd.shot_describe_fast(h, "x")
    finally:
        gate.set()
    assert r["ok"] is True and "vision timeout" in r["say"]


def test_wrapper_forwards_cap_s(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    seen = {}

    def fake(harness, text, cap_s=90.0):
        seen.update(h=harness, text=text, cap_s=cap_s)
        return {"ok": True}

    monkeypatch.setattr(gh, "_shot_describe_fast_core", fake)
    assert gh._shot_describe_fast("hello", cap_s=12.5) == {"ok": True}
    assert seen["cap_s"] == 12.5 and seen["text"] == "hello" and seen["h"] is gh
    gh._shot_describe_fast("t")
    assert seen["cap_s"] == 90.0
