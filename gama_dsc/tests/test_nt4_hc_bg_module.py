"""Offline characterization tests for gama_nt4_hc_bg.nt4_hc_bg and harness wrapper g._nt4_hc_bg."""
import sys
import types

import gama_harness as g
import gama_nt4_hc_bg as mod


def _ns(local=True, focus_seq=None, responses=None, **over):
    """Fake harness. responses: dict cmd-prefix -> result; calls recorded in h.calls."""
    responses = responses or {}
    focus_seq = list(focus_seq or [])
    calls = []
    h = types.SimpleNamespace(calls=calls, cleared=[0])

    def _resp(cmd):
        if cmd == "focus":
            return {"ok": True, "title": focus_seq.pop(0) if focus_seq else ""}
        for k, v in responses.items():
            if cmd == k or cmd.startswith(k + " "):
                return v(cmd) if callable(v) else v
        return {"ok": True}

    def hc(cmd, timeout=None):
        calls.append(("hc", cmd, timeout))
        return _resp(cmd)

    def fleet_hc(node, cmd, timeout=None):
        calls.append(("fleet", node, cmd, timeout))
        return _resp(cmd)

    def direct(node, cmd, timeout=None):
        calls.append(("direct", node, cmd, timeout))
        return _resp(cmd)

    def clear():
        h.cleared[0] += 1

    h._canon_node_name = lambda n: n.upper() if n else ""
    h._clear_gw_cache = clear
    h._direct_hc_node = direct
    h._is_local_target = lambda n: local
    h._nt4_focus_title = lambda r: (r or {}).get("title", "") if isinstance(r, dict) else ""
    h._nt4_unwrap = lambda r: r if isinstance(r, dict) else {"ok": False, "err": "bad"}
    h.fleet_hc = fleet_hc
    h.hc = hc
    for k, v in over.items():
        setattr(h, k, v)
    return h


def _cmds(h):
    return [c[-2] if c[0] in ("fleet", "direct") else c[1] for c in h.calls]


def test_node_required():
    h = _ns()
    assert mod.nt4_hc_bg(h, {"action": "list"}) == {"ok": False, "err": "node je obavezan"}
    assert mod.nt4_hc_bg(h, {"node": "   ", "action": "list"})["ok"] is False
    assert h.calls == []


def test_bad_action():
    h = _ns()
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "focus"})
    assert r == {"ok": False, "err": "action must be list|read|click|type"}
    assert mod.nt4_hc_bg(h, {"node": "n1"})["ok"] is False
    assert h.calls == []


def test_list_local_ok_shape():
    h = _ns(focus_seq=["A", "A"], responses={"windows": {"ok": True, "windows": [1]}})
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": " LIST "})
    assert r["ok"] is True
    assert r["node"] == "N1" and r["action"] == "list"
    assert r["result"] == {"ok": True, "windows": [1]}
    assert r["focus_before"] == "A" and r["focus_after"] == "A"
    assert r["focus_changed"] is False
    assert "warning" not in r and "err" not in r
    assert h.cleared[0] == 1
    assert _cmds(h) == ["focus", "windows", "focus"]
    assert h.calls[0] == ("hc", "focus", 20)
    assert h.calls[1] == ("hc", "windows", 45)


def test_remote_focus_direct_others_fleet():
    h = _ns(local=False, focus_seq=["A", "A"])
    mod.nt4_hc_bg(h, {"node": "n1", "action": "list"})
    assert h.calls[0] == ("direct", "N1", "focus", 20)
    assert h.calls[1] == ("fleet", "N1", "windows", 45)
    assert h.calls[2] == ("direct", "N1", "focus", 20)


def test_remote_direct_non_dict_fallback():
    h = _ns(local=False, _direct_hc_node=lambda n, c, timeout=None: None)
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "list"})
    assert r["focus_before"] == "" and r["focus_after"] == ""
    assert r["focus_changed"] is False
    assert r["ok"] is True


def test_focus_changed_warning():
    h = _ns(focus_seq=["A", "B"])
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "list"})
    assert r["focus_changed"] is True
    assert r["warning"] == "fokus se promijenio tokom akcije"
    assert r["ok"] is True


def test_no_focus_not_changed():
    h = _ns(focus_seq=["", "B"])
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "list"})
    assert r["focus_changed"] is False


def test_read_requires_target():
    h = _ns()
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "read"})
    assert r == {"ok": False, "err": "read trazi target/window"}


def test_read_ok_uses_window_alias_and_truncates():
    h = _ns(responses={"read_text": {"ok": True, "text": "hi"}})
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "read", "window": "W" * 300})
    assert r["ok"] is True and r["result"]["text"] == "hi"
    cmds = _cmds(h)
    assert "read_text " + "W" * 200 in cmds
    assert not any(c.startswith("watch_text") for c in cmds)


def test_target_preferred_over_window():
    h = _ns()
    mod.nt4_hc_bg(h, {"node": "n1", "action": "read", "target": "T", "window": "W"})
    assert "read_text T" in _cmds(h)


def test_read_falls_back_to_watch_text():
    h = _ns(responses={"read_text": {"ok": False, "err": "Nepoznata komanda"},
                       "watch_text": {"ok": True, "text": "w"}})
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "read", "target": "T"})
    assert r["ok"] is True and r["result"] == {"ok": True, "text": "w"}
    assert "watch_text T" in _cmds(h)


def test_read_fallback_also_fails_keeps_first_error():
    h = _ns(responses={"read_text": {"ok": False, "err": "boom"},
                       "watch_text": {"ok": False, "err": "boom2"}})
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "read", "target": "T"})
    assert r["ok"] is False
    assert r["err"] == "boom"
    assert r["result"]["err"] == "boom"


def test_read_unknown_command_ok_true_still_falls_back():
    h = _ns(responses={"read_text": {"ok": True, "err": "nepoznata komanda x"},
                       "watch_text": {"ok": True, "text": "z"}})
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "read", "target": "T"})
    assert r["result"]["text"] == "z" and r["ok"] is True


def test_click_requires_target():
    h = _ns()
    assert mod.nt4_hc_bg(h, {"node": "n1", "action": "click"}) == {
        "ok": False, "err": "click trazi target (ime kontrole)"}


def test_click_dispatch():
    h = _ns(local=False, responses={"uiact": {"ok": True}})
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "click", "target": "OK"})
    assert r["ok"] is True and r["action"] == "click"
    assert ("fleet", "N1", "uiact OK", 45) in h.calls


def test_click_denied_not_ok():
    h = _ns(responses={"uiact": {"ok": True, "denied": True}})
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "click", "target": "OK"})
    assert r["ok"] is False
    assert "err" not in r


def test_type_validation():
    h = _ns()
    assert mod.nt4_hc_bg(h, {"node": "n1", "action": "type", "text": "x"}) == {
        "ok": False, "err": "type trazi target (ime kontrole)"}
    assert mod.nt4_hc_bg(h, {"node": "n1", "action": "type", "target": "E"}) == {
        "ok": False, "err": "type trazi text"}


def test_type_ok_sanitizes_newlines_and_truncates():
    h = _ns()
    text = "a\r\nb\nc" + "x" * 3000
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "type", "target": "E", "text": text})
    assert r["ok"] is True
    cmd = [c for c in _cmds(h) if c.startswith("uia_set")][0]
    body = cmd[len("uia_set E "):]
    assert "\n" not in body and "\r" not in body
    assert len(body) == 2000
    assert body.startswith("a  b c")


def test_type_unsupported_returns_early():
    for e in ("Nepoznata komanda", "unknown cmd"):
        h = _ns(focus_seq=["A"], responses={"uia_set": {"ok": False, "err": e}})
        r = mod.nt4_hc_bg(h, {"node": "n1", "action": "type", "target": "E", "text": "t"})
        assert r == {"ok": False, "err": "uia_set is not supported on node (not using SendKeys)",
                     "node": "N1", "focus_before": "A", "focus_changed": False}
        assert h.cleared[0] == 0
        assert _cmds(h).count("focus") == 1


def test_type_other_error_reports():
    h = _ns(responses={"uia_set": {"ok": False, "err": "denied by uac"}})
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "type", "target": "E", "text": "t"})
    assert r["ok"] is False and r["err"] == "denied by uac"


def test_send_exception_becomes_error_dict():
    def boom(cmd, timeout=None):
        raise RuntimeError("x" * 500)
    h = _ns(hc=boom)
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "list"})
    assert r["ok"] is False
    assert r["result"]["err"] == "x" * 160
    assert r["err"] == "x" * 160
    assert r["focus_before"] == "" and r["focus_changed"] is False


def test_remote_fleet_exception():
    def boom(node, cmd, timeout=None):
        raise ValueError("fleet down")
    h = _ns(local=False, fleet_hc=boom)
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "list"})
    assert r["ok"] is False and r["err"] == "fleet down"


def test_clear_cache_exception_swallowed():
    def bad():
        raise RuntimeError("c")
    h = _ns(_clear_gw_cache=bad)
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "list"})
    assert r["ok"] is True


def test_result_without_ok_defaults_true():
    h = _ns(responses={"windows": {"items": []}})
    r = mod.nt4_hc_bg(h, {"node": "n1", "action": "list"})
    assert r["ok"] is True


def test_none_args_values():
    h = _ns()
    r = mod.nt4_hc_bg(h, {"node": None, "action": None})
    assert r["ok"] is False


def test_never_sends_activation_commands():
    h = _ns(local=False)
    for a in ("list", "read", "click", "type"):
        mod.nt4_hc_bg(h, {"node": "n", "action": a, "target": "T", "text": "x"})
    allowed = ("focus", "windows", "read_text", "watch_text", "uiact", "uia_set")
    for c in _cmds(h):
        assert c.split(" ")[0] in allowed


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return {"ok": True, "fwd": 1}

    monkeypatch.setattr(g, "_nt4_hc_bg_core", fake)
    a = {"node": "x"}
    assert g._nt4_hc_bg(a) == {"ok": True, "fwd": 1}
    assert seen["a"] is a
    assert seen["h"] is sys.modules[g.__name__]


def test_wrapper_real_validation():
    assert g._nt4_hc_bg({}) == {"ok": False, "err": "node je obavezan"}
