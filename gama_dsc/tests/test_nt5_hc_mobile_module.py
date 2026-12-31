"""Offline characterization tests for gama_nt5_hc_mobile.nt5_hc_mobile and the harness wrapper."""
import base64
import os as _real_os
import re
import sys
import types

import pytest

sys.path.insert(0, _real_os.path.dirname(_real_os.path.dirname(_real_os.path.dirname(_real_os.path.abspath(__file__)))))

from gama_nt5_hc_mobile import nt5_hc_mobile  # noqa: E402


class FakeTime:
    def __init__(self):
        self.sleeps = []

    def sleep(self, s):
        self.sleeps.append(s)

    def strftime(self, fmt):
        return "20260101_000000"


def make_h(tmp_path, responses=None):
    """responses: dict cmd (exact or prefix before ':') -> result dict, or callable(node, cmd, t)."""
    responses = responses or {}
    calls = []

    def mobile_cmd(node, cmd, timeout):
        calls.append((node, cmd, timeout))
        r = responses.get(cmd)
        if r is None:
            r = responses.get(cmd.split(":")[0], {"ok": True, "out": "o", "ms": 5})
        return r(node, cmd, timeout) if callable(r) else r

    def join(a, *p):
        if a == "/tmp":
            a = str(tmp_path)
        return _real_os.path.join(a, *p)

    fake_os = types.SimpleNamespace(
        makedirs=lambda d, exist_ok=False: _real_os.makedirs(str(tmp_path), exist_ok=True),
        path=types.SimpleNamespace(join=join, getsize=_real_os.path.getsize),
    )
    return types.SimpleNamespace(
        _canon_node_name=lambda n: n.lower(),
        _nt5_app_component=lambda a: ("pkg.%s" % a, "pkg.%s/.Main" % a) if a else ("", ""),
        _nt5_mobile_cmd=mobile_cmd,
        _nt5_sha=lambda p: "sha:" + _real_os.path.basename(p),
        _re=re,
        os=fake_os,
        time=FakeTime(),
        calls=calls,
    )


def test_list_default_node_and_aliases(tmp_path):
    raw = "package:com.a\r\npackage:com.b\n\n  \npackage:com.c"
    for act in ("apps", "list", "lista", " LIST "):
        h = make_h(tmp_path, {"apps": {"ok": True, "apps": raw, "ms": 7}})
        r = nt5_hc_mobile(h, {"action": act})
        assert r == {"ok": True, "action": "list", "node": "tablet", "count": 3,
                     "apps": ["com.a", "com.b", "com.c"], "ms": 7}
        assert h.calls == [("tablet", "apps", 60)]


def test_list_failure_and_empty(tmp_path):
    h = make_h(tmp_path, {"apps": {"ok": False, "err": "dead"}})
    assert nt5_hc_mobile(h, {"action": "list"}) == {"ok": False, "action": "list", "node": "tablet", "err": "dead"}
    h = make_h(tmp_path, {"apps": {"ok": False}})
    assert nt5_hc_mobile(h, {"action": "list"})["err"] == "apps nije uspio"
    h = make_h(tmp_path, {"apps": {"ok": True, "ms": 1}})
    r = nt5_hc_mobile(h, {"action": "list"})
    assert r["count"] == 0 and r["apps"] == []


def test_node_canonicalization_and_blank_default(tmp_path):
    h = make_h(tmp_path)
    assert nt5_hc_mobile(h, {"action": "back", "node": "  PHONE "})["node"] == "phone"
    assert h.calls[0][0] == "phone"
    h = make_h(tmp_path)
    h._canon_node_name = lambda n: ""
    assert nt5_hc_mobile(h, {"action": "back", "node": "x"})["node"] == "tablet"
    h = make_h(tmp_path)
    assert nt5_hc_mobile(h, {"action": "back", "node": None})["node"] == "tablet"


def test_open_success_sleeps_and_focus(tmp_path):
    h = make_h(tmp_path, {"open": {"ok": True, "out": "started", "ms": 9},
                          "focus": {"ok": True, "focus": "F" * 300}})
    r = nt5_hc_mobile(h, {"action": "otvori", "app": "chrome"})
    assert r == {"ok": True, "action": "open", "node": "tablet", "app": "pkg.chrome",
                 "component": "pkg.chrome/.Main", "out": "started", "focus": "F" * 200,
                 "err": "", "ms": 9}
    assert h.calls == [("tablet", "open:pkg.chrome/.Main", 60), ("tablet", "focus", 20)]
    assert h.time.sleeps == [0.9]


def test_open_requires_app(tmp_path):
    h = make_h(tmp_path)
    r = nt5_hc_mobile(h, {"action": "open", "app": "  "})
    assert r["ok"] is False and r["action"] == "open" and "obavezan" in r["err"]
    assert h.calls == []


def test_open_command_failure(tmp_path):
    h = make_h(tmp_path, {"open": {"ok": False, "err": "nope"}, "focus": {}})
    r = nt5_hc_mobile(h, {"action": "open", "app": "x"})
    assert r["ok"] is False and r["err"] == "nope" and r["focus"] == "" and r["out"] is None


def test_tap(tmp_path):
    h = make_h(tmp_path, {"tap": {"ok": True, "out": "t", "ms": 2}})
    r = nt5_hc_mobile(h, {"action": "klik", "x": "10", "y": 20.9})
    assert r == {"ok": True, "action": "tap", "node": "tablet", "x": 10, "y": 20,
                 "out": "t", "err": "", "ms": 2}
    assert h.calls == [("tablet", "tap:10 20", 60)]


@pytest.mark.parametrize("a", [{}, {"x": 1}, {"x": "a", "y": 2}, {"x": 1, "y": None}])
def test_tap_invalid(tmp_path, a):
    h = make_h(tmp_path)
    r = nt5_hc_mobile(h, dict(a, action="tap"))
    assert r["ok"] is False and r["err"] == "x i y (brojevi) su obavezni" and h.calls == []


def test_tap_failure(tmp_path):
    h = make_h(tmp_path, {"tap": {"ok": False, "err": "bad"}})
    r = nt5_hc_mobile(h, {"action": "tap", "x": 1, "y": 2})
    assert r["ok"] is False and r["err"] == "bad"


def test_type_escapes_and_chars(tmp_path):
    h = make_h(tmp_path)
    r = nt5_hc_mobile(h, {"action": "ukucaj", "text": "a b\r\nc"})
    assert r["ok"] is True and r["chars"] == 6 and r["action"] == "type"
    assert h.calls == [("tablet", "type:a%sb%s%sc", 60)]


def test_type_empty_and_failure(tmp_path):
    h = make_h(tmp_path)
    assert nt5_hc_mobile(h, {"action": "type"}) == {"ok": False, "action": "type", "node": "tablet",
                                                    "err": "text is required"}
    h = make_h(tmp_path, {"type": {"ok": False, "err": "e"}})
    r = nt5_hc_mobile(h, {"action": "type", "text": "x"})
    assert r["ok"] is False and r["err"] == "e"


def test_shot_saves_file(tmp_path):
    data = b"\x89PNG" + b"x" * 100
    h = make_h(tmp_path, {"screenshot": {"ok": True, "png_b64": base64.b64encode(data).decode(), "ms": 4}})
    r = nt5_hc_mobile(h, {"action": "slika", "node": "Tab"})
    p = str(tmp_path / "mobile_tab_20260101_000000.png")
    assert r == {"ok": True, "action": "shot", "node": "tab", "path": p, "bytes": len(data),
                 "sha256": "sha:mobile_tab_20260101_000000.png", "black": True, "ms": 4,
                 "url": "/download?path=%s" % p, "file_marker": "[FILE: %s]" % p}
    with open(p, "rb") as f:
        assert f.read() == data
    assert h.calls == [("tab", "screenshot", 120)]


def test_shot_large_not_black(tmp_path):
    data = b"z" * 50000
    h = make_h(tmp_path, {"screenshot": {"png_b64": base64.b64encode(data).decode()}})
    assert nt5_hc_mobile(h, {"action": "shot"})["black"] is False


def test_shot_no_data_and_bad_b64(tmp_path):
    h = make_h(tmp_path, {"screenshot": {"ok": False, "err": "cap fail"}})
    assert nt5_hc_mobile(h, {"action": "shot"}) == {"ok": False, "action": "shot", "node": "tablet",
                                                    "err": "cap fail"}
    h = make_h(tmp_path, {"screenshot": {}})
    assert nt5_hc_mobile(h, {"action": "shot"})["err"] == "no snapshot"
    h = make_h(tmp_path, {"screenshot": {"png_b64": "!!!notb64"}})
    r = nt5_hc_mobile(h, {"action": "shot"})
    assert r["ok"] is False and r["err"].startswith("snimanje: ")


def test_notifications_uses_size_width(tmp_path):
    h = make_h(tmp_path, {"size": {"size": "Physical size: 800x1280"},
                          "swipe": {"ok": True, "ms": 3}, "focus": {"focus": "fx"}})
    r = nt5_hc_mobile(h, {"action": "notif"})
    assert r == {"ok": True, "action": "notifications", "node": "tablet", "via": "swipe-shade",
                 "focus": "fx", "err": "", "ms": 3}
    assert [c[1] for c in h.calls] == ["size", "swipe:400 0 400 1200", "focus"]
    assert h.time.sleeps == [0.6]


def test_notifications_default_width_and_size_exception(tmp_path):
    h = make_h(tmp_path, {"size": {"size": "garbage"}, "swipe": {"ok": False, "err": "s"}})
    r = nt5_hc_mobile(h, {"action": "obavijesti"})
    assert h.calls[1][1] == "swipe:300 0 300 1200"
    assert r["ok"] is False and r["err"] == "s"

    def boom(node, cmd, t):
        raise RuntimeError("x")

    h = make_h(tmp_path, {"size": boom})
    r = nt5_hc_mobile(h, {"action": "notifications"})
    assert r["ok"] is True
    assert [c[1] for c in h.calls] == ["size", "swipe:300 0 300 1200", "focus"]


@pytest.mark.parametrize("acts,canon", [(("back", "nazad"), "back"),
                                        (("home", "pocetna", "početna"), "home"),
                                        (("wake", "probudi"), "wake")])
def test_simple_actions(tmp_path, acts, canon):
    for a in acts:
        h = make_h(tmp_path, {canon: {"ok": True, "out": "k", "ms": 1}})
        r = nt5_hc_mobile(h, {"action": a})
        assert r == {"ok": True, "action": canon, "node": "tablet", "out": "k", "err": "", "ms": 1}
        assert h.calls == [("tablet", canon, 30)]
    h = make_h(tmp_path, {canon: {"ok": False, "err": "fail"}})
    r = nt5_hc_mobile(h, {"action": canon})
    assert r["ok"] is False and r["err"] == "fail"


def test_unknown_action(tmp_path):
    h = make_h(tmp_path)
    r = nt5_hc_mobile(h, {"action": " FooBar "})
    assert r == {"ok": False, "action": "foobar", "node": "tablet",
                 "err": "action must be list|open|tap|type|shot|notifications|back|home|wake"}
    assert nt5_hc_mobile(h, {})["action"] == ""
    assert h.calls == []


def test_harness_wrapper_forwarding(monkeypatch):
    import gama_harness as gh
    seen = {}

    def fake(harness, args):
        seen["h"], seen["a"] = harness, args
        return {"sentinel": 1}

    monkeypatch.setattr(gh, "_nt5_hc_mobile_core", fake)
    a = {"action": "home"}
    assert gh._nt5_hc_mobile(a) == {"sentinel": 1}
    assert seen["h"] is gh and seen["a"] is a
