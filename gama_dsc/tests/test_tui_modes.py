"""Offline tests for TUI permission-mode helpers, HTTP client and App wiring."""
import sys
import types

import pytest

import gama_tui as tui


def _make_app(**kw):
    """App without curses/__init__ (offline, no config files touched)."""
    app = tui.App.__new__(tui.App)
    app.token = kw.get("token", "tok")
    app.base = kw.get("base", "http://127.0.0.1:7125")
    app.model = kw.get("model", "auto")
    app.sid = kw.get("sid", "tui-sid-1")
    app.lines = []
    app.stream_text = ""
    app.scroll = 0
    app.permission_mode = kw.get("permission_mode", "")
    app.approvals_count = 0
    app.ctx_pct = None
    app.cost = None
    app.elapsed_s = None
    app.turn_start = None
    app.status = "online"
    return app


# ---- pure helpers -------------------------------------------------------

def test_normalize_and_validate_permission_mode():
    assert tui.PERMISSION_MODES == ("default", "plan", "ask", "acceptEdits", "yolo")
    for mode in tui.PERMISSION_MODES:
        assert tui.normalize_permission_mode(mode) == mode
        assert tui.validate_permission_mode(mode) is True
    for alias in ("acceptEdits", "acceptedits", "ACCEPTEDITS", "accept_edits",
                  "accept-edits", "edits", " Edits "):
        assert tui.normalize_permission_mode(alias) == "acceptEdits"
    assert tui.normalize_permission_mode("PLAN") == "plan"
    assert tui.normalize_permission_mode(" Default ") == "default"
    assert tui.normalize_permission_mode("ASK") == "ask"
    assert tui.normalize_permission_mode("YOLO") == "yolo"
    for bad in ("", "   ", None, "nope", "yolo!", "accept", "default plan"):
        assert tui.normalize_permission_mode(bad) is None
        assert tui.validate_permission_mode(bad) is False


def test_parse_slash_command_recognizes_permissions_and_perm():
    assert tui.parse_slash_command("/permissions") == ("permissions", "")
    assert tui.parse_slash_command("/permissions plan") == ("permissions", "plan")
    assert tui.parse_slash_command("/perm ask") == ("permissions", "ask")
    assert tui.parse_slash_command("/perm accept_edits") == ("permissions", "accept_edits")
    assert tui.parse_slash_command("/PERM YOLO") == ("permissions", "YOLO")
    assert tui.parse_slash_command("/model deepseek-flash") == ("model", "deepseek-flash")
    assert tui.parse_slash_command("/unknown") is None


def test_parse_permissions_command_show_set_invalid():
    assert tui.parse_permissions_command("/permissions") == ("show", "")
    assert tui.parse_permissions_command("/perm") == ("show", "")
    assert tui.parse_permissions_command("  /permissions   ") == ("show", "")
    assert tui.parse_permissions_command("/permissions plan") == ("set", "plan")
    assert tui.parse_permissions_command("/perm ask") == ("set", "ask")
    assert tui.parse_permissions_command("/perm YOLO") == ("set", "yolo")
    assert tui.parse_permissions_command("/permissions default") == ("set", "default")
    assert tui.parse_permissions_command("/permissions acceptEdits") == ("set", "acceptEdits")
    assert tui.parse_permissions_command("/perm accept_edits") == ("set", "acceptEdits")
    assert tui.parse_permissions_command("/perm accept-edits") == ("set", "acceptEdits")
    assert tui.parse_permissions_command("/permissions nope") == ("invalid", "nope")
    assert tui.parse_permissions_command("/permissions plan extra") == ("invalid", "plan extra")
    assert tui.parse_permissions_command("/perm\tplan") == ("set", "plan")
    for non in ("", None, "plan", "/model plan", "/status", "/permissionsx plan"):
        assert tui.parse_permissions_command(non) is None


def test_palette_has_permission_actions():
    ids = [c[0] for c in tui.palette_commands()]
    assert "permissions" in ids and "permissions_next" in ids
    assert tui.parse_palette_command("permissions") == ("permissions", "")
    assert tui.parse_palette_command("permissions_next") == ("permissions_next", "")
    filtered = {c[0] for c in tui.palette_commands("perm")}
    assert {"permissions", "permissions_next"} <= filtered


# ---- HTTP client helpers ------------------------------------------------

def test_get_permission_mode_success_payload(monkeypatch):
    calls = []

    def fake_http(method, path, body=None, token="", base="", timeout=60):
        calls.append((method, path, body, token, base, timeout))
        return {"ok": True, "status": 200,
                "data": {"ok": True, "sid": "s-1", "mode": "acceptEdits",
                         "modes": list(tui.PERMISSION_MODES)}}

    monkeypatch.setattr(tui, "_http", fake_http)
    r = tui.get_permission_mode("s-1", token="tok", base="http://h:1", timeout=7)
    assert r["ok"] is True and r["mode"] == "acceptEdits"
    assert r["sid"] == "s-1"
    assert r["modes"] == list(tui.PERMISSION_MODES)
    assert calls == [("GET", "/permissions/mode?sid=s-1", None, "tok", "http://h:1", 7)]


def test_get_permission_mode_without_sid_and_case_normalization(monkeypatch):
    calls = []

    def fake_http(method, path, body=None, token="", base="", timeout=60):
        calls.append((method, path, body))
        return {"ok": True, "status": 200, "data": {"ok": True, "mode": "PLAN"}}

    monkeypatch.setattr(tui, "_http", fake_http)
    r = tui.get_permission_mode("", token="t", base="http://h")
    assert r["ok"] is True and r["mode"] == "plan"
    assert calls == [("GET", "/permissions/mode", None)]


def test_get_permission_mode_errors_are_safe(monkeypatch):
    # HTTP-level error (not 404/405 -> no POST fallback)
    calls = []

    def fail_500(method, path, body=None, token="", base="", timeout=60):
        calls.append(method)
        return {"ok": False, "status": 500, "err": "boom"}

    monkeypatch.setattr(tui, "_http", fail_500)
    r = tui.get_permission_mode("s-1")
    assert r["ok"] is False and r["mode"] == ""
    assert r["status"] == 500 and "boom" in r["err"]
    assert calls == ["GET"]

    # Transport exception never propagates
    def boom(*a, **k):
        raise RuntimeError("network down")

    monkeypatch.setattr(tui, "_http", boom)
    r2 = tui.get_permission_mode("s-1")
    assert r2["ok"] is False and "network down" in r2["err"]

    # Server-side ok:false inside data
    monkeypatch.setattr(tui, "_http", lambda *a, **k: {
        "ok": True, "status": 200, "data": {"ok": False, "err": "bad sid"}})
    r3 = tui.get_permission_mode("s-1")
    assert r3["ok"] is False and "bad sid" in r3["err"]

    # Unknown mode value in response is rejected
    monkeypatch.setattr(tui, "_http", lambda *a, **k: {
        "ok": True, "status": 200, "data": {"ok": True, "mode": "weird"}})
    r4 = tui.get_permission_mode("s-1")
    assert r4["ok"] is False and "nepoznat" in r4["err"]

    # Non-dict response
    monkeypatch.setattr(tui, "_http", lambda *a, **k: "oops")
    r5 = tui.get_permission_mode("s-1")
    assert r5["ok"] is False and "invalid" in r5["err"]


def test_get_permission_mode_falls_back_to_post_when_get_missing(monkeypatch):
    calls = []

    def fake_http(method, path, body=None, token="", base="", timeout=60):
        calls.append((method, path, body, token, base, timeout))
        if method == "GET":
            return {"ok": False, "status": 404, "err": "not found"}
        return {"ok": True, "status": 200, "data": {"ok": True, "mode": "ask"}}

    monkeypatch.setattr(tui, "_http", fake_http)
    r = tui.get_permission_mode("s-2", token="tok", base="http://h", timeout=5)
    assert r["ok"] is True and r["mode"] == "ask"
    assert calls[0][0] == "GET" and calls[0][1] == "/permissions/mode?sid=s-2"
    assert calls[1][0] == "POST" and calls[1][1] == "/permissions/mode"
    assert calls[1][2] == {"sid": "s-2"}

    # If fallback also fails, return its error safely (405 triggers fallback too)
    calls2 = []

    def fake_http2(method, path, body=None, token="", base="", timeout=60):
        calls2.append(method)
        if method == "GET":
            return {"ok": False, "status": 405, "err": "method"}
        return {"ok": False, "status": 500, "err": "post failed"}

    monkeypatch.setattr(tui, "_http", fake_http2)
    r2 = tui.get_permission_mode("s-2")
    assert r2["ok"] is False and "post failed" in r2["err"]
    assert calls2 == ["GET", "POST"]


def test_set_permission_mode_posts_sid_and_canonical_mode(monkeypatch):
    calls = []

    def fake_http(method, path, body=None, token="", base="", timeout=60):
        calls.append((method, path, body, token, base, timeout))
        return {"ok": True, "status": 200,
                "data": {"ok": True, "sid": body["sid"], "mode": body["mode"]}}

    monkeypatch.setattr(tui, "_http", fake_http)
    r = tui.set_permission_mode("s-1", "PLAN", token="tok", base="http://h:1", timeout=9)
    assert r["ok"] is True and r["mode"] == "plan"
    assert calls == [("POST", "/permissions/mode", {"sid": "s-1", "mode": "plan"},
                      "tok", "http://h:1", 9)]

    calls.clear()
    r2 = tui.set_permission_mode("s-2", "accept_edits", token="tok", base="http://h:1")
    assert r2["ok"] is True and r2["mode"] == "acceptEdits"
    assert calls[0][2] == {"sid": "s-2", "mode": "acceptEdits"}


def test_set_permission_mode_rejects_invalid_and_handles_errors(monkeypatch):
    calls = []
    monkeypatch.setattr(tui, "_http", lambda *a, **k: calls.append(a) or {"ok": True})
    r = tui.set_permission_mode("s-1", "bogus")
    assert r["ok"] is False and "invalid mode" in r["err"]
    assert calls == []

    def server_err(method, path, body=None, token="", base="", timeout=60):
        return {"ok": False, "status": 403, "err": "sid pripada drugoj sesiji"}

    monkeypatch.setattr(tui, "_http", server_err)
    r2 = tui.set_permission_mode("s-1", "yolo")
    assert r2["ok"] is False and r2["status"] == 403
    assert "drugoj sesiji" in r2["err"]

    def raises(*a, **k):
        raise OSError("offline")

    monkeypatch.setattr(tui, "_http", raises)
    r3 = tui.set_permission_mode("s-1", "ask")
    assert r3["ok"] is False and "offline" in r3["err"]

    # ok response without echoed mode falls back to the canonical request mode
    monkeypatch.setattr(tui, "_http", lambda *a, **k: {
        "ok": True, "status": 200, "data": {"ok": True}})
    r4 = tui.set_permission_mode("s-1", "edits")
    assert r4["ok"] is True and r4["mode"] == "acceptEdits"

    # data.ok=false is an error
    monkeypatch.setattr(tui, "_http", lambda *a, **k: {
        "ok": True, "status": 200, "data": {"ok": False, "err": "sid je obavezan"}})
    r5 = tui.set_permission_mode("", "plan")
    assert r5["ok"] is False and "sid je obavezan" in r5["err"]


# ---- statusline ---------------------------------------------------------

def test_statusline_includes_permission_mode():
    plain = tui._local_statusline({"model": "m", "sid": "s"})
    assert "perm " not in plain
    with_mode = tui._local_statusline({"model": "m", "sid": "s", "permission_mode": "ask"})
    assert with_mode.endswith("| perm ask")

    assert "perm yolo" in tui.render_statusline(
        {"model": "m", "sid": "s", "permission_mode": "yolo"}, "concise")
    assert "perm " not in tui.render_statusline({"model": "m", "sid": "s"}, "concise")


def test_statusline_appends_mode_even_with_external_renderer(monkeypatch):
    fake_mod = types.SimpleNamespace(
        render=lambda st, style="concise": "model | sid")
    monkeypatch.setitem(sys.modules, "gama_statusline", fake_mod)
    out = tui.render_statusline({"model": "m", "sid": "s", "permission_mode": "plan"},
                                "concise")
    assert out == "model | sid | perm plan"


# ---- App wiring ---------------------------------------------------------

def test_app_slash_show_and_set_updates_statusline(monkeypatch):
    app = _make_app()
    get_calls = []

    def fake_get(sid="", token="", base="", timeout=15):
        get_calls.append((sid, token, base))
        return {"ok": True, "mode": "plan"}

    monkeypatch.setattr(tui, "get_permission_mode", fake_get)
    assert app.handle_slash("/permissions") is True
    assert get_calls == [("tui-sid-1", "tok", "http://127.0.0.1:7125")]
    assert app.permission_mode == "plan"
    assert any("[permissions]" in ln and "plan" in ln for ln in app.lines)
    assert app.status_state()["permission_mode"] == "plan"
    assert "perm plan" in tui.render_statusline(app.status_state(), "concise")

    set_calls = []

    def fake_set(sid, mode, token="", base="", timeout=15):
        set_calls.append((sid, mode, token, base))
        return {"ok": True, "mode": mode}

    monkeypatch.setattr(tui, "set_permission_mode", fake_set)
    assert app.handle_slash("/perm yolo") is True
    assert set_calls[-1] == ("tui-sid-1", "yolo", "tok", "http://127.0.0.1:7125")
    assert app.permission_mode == "yolo"
    assert any("mode: yolo" in ln for ln in app.lines)
    assert "perm yolo" in tui.render_statusline(app.status_state(), "concise")

    assert app.handle_slash("/permissions accept_edits") is True
    assert set_calls[-1][1] == "acceptEdits"
    assert app.permission_mode == "acceptEdits"


def test_app_invalid_mode_and_error_messages(monkeypatch):
    app = _make_app(permission_mode="plan")
    set_calls = []
    monkeypatch.setattr(tui, "set_permission_mode",
                        lambda *a, **k: set_calls.append(a) or {"ok": True, "mode": "ask"})
    assert app.handle_slash("/permissions bogus") is True
    assert set_calls == []
    assert app.permission_mode == "plan"
    assert any("nepoznat mode" in ln and "bogus" in ln for ln in app.lines)

    monkeypatch.setattr(tui, "get_permission_mode",
                        lambda *a, **k: {"ok": False, "err": "offline"})
    assert app.handle_slash("/permissions") is True
    assert any("nije dostupno" in ln and "offline" in ln for ln in app.lines)

    monkeypatch.setattr(tui, "get_permission_mode",
                        lambda *a, **k: {"ok": False, "status": 502})
    assert app.handle_slash("/perm") is True
    assert any("nije dostupno" in ln and "502" in ln for ln in app.lines)

    monkeypatch.setattr(tui, "set_permission_mode",
                        lambda *a, **k: {"ok": False, "status": 500, "err": "boom"})
    assert app.handle_slash("/permissions ask") is True
    assert app.permission_mode == "plan"
    assert any("greska" in ln and "boom" in ln for ln in app.lines)


def test_app_palette_actions_show_and_cycle(monkeypatch):
    app = _make_app(permission_mode="plan")
    monkeypatch.setattr(tui, "get_permission_mode",
                        lambda *a, **k: {"ok": True, "mode": "plan"})
    assert app.run_command("permissions") is True
    assert app.permission_mode == "plan"
    assert any("[permissions]" in ln and "plan" in ln for ln in app.lines)

    set_calls = []

    def fake_set(sid, mode, token="", base="", timeout=15):
        set_calls.append(mode)
        return {"ok": True, "mode": mode}

    monkeypatch.setattr(tui, "set_permission_mode", fake_set)
    # plan -> ask -> acceptEdits -> yolo -> default -> plan
    assert app.run_command("permissions_next") is True
    assert app.permission_mode == "ask"
    app.run_command("permissions_next")
    assert app.permission_mode == "acceptEdits"
    app.run_command("permissions_next")
    assert app.permission_mode == "yolo"
    app.run_command("permissions_next")
    assert app.permission_mode == "default"
    app.run_command("permissions_next")
    assert app.permission_mode == "plan"
    assert set_calls == ["ask", "acceptEdits", "yolo", "default", "plan"]
    assert "perm plan" in tui.render_statusline(app.status_state(), "concise")


def test_existing_slash_behavior_still_works():
    app = _make_app()
    assert app.handle_slash("/model test-model") is True
    assert app.model == "test-model"
    assert app.handle_slash("/clear") is True
    assert app.lines == []
    assert app.handle_slash("/definitely-not-a-command") is False


# ---- headless CLI flags -------------------------------------------------

def test_cli_get_permission_mode(monkeypatch, capsys):
    seen = {}

    def fake_get(sid, token="", base="", **kw):
        seen.update(sid=sid, token=token, base=base)
        return {"ok": True, "mode": "plan", "modes": ["default", "plan"]}
    monkeypatch.setattr(tui, "get_permission_mode", fake_get)
    assert tui.main(["--get-permission-mode", "--token", "t", "--base", "http://x"]) == 0
    out = capsys.readouterr().out
    assert "mode: plan" in out and "default, plan" in out
    assert seen == {"sid": "local", "token": "t", "base": "http://x"}


def test_cli_get_permission_mode_error(monkeypatch, capsys):
    monkeypatch.setattr(tui, "get_permission_mode",
                        lambda *a, **k: {"ok": False, "err": "boom"})
    assert tui.main(["--get-permission-mode", "--sid", "s1"]) == 1
    assert "boom" in capsys.readouterr().err


def test_cli_set_permission_mode(monkeypatch, capsys):
    calls = []

    def fake_http(method, path, body=None, token="", base="", timeout=60):
        calls.append((method, path, body))
        return {"ok": True, "status": 200, "data": {"ok": True, "mode": body["mode"]}}
    monkeypatch.setattr(tui, "_http", fake_http)
    assert tui.main(["--set-permission-mode", "accept-edits", "--sid", "s9"]) == 0
    assert calls == [("POST", "/permissions/mode", {"sid": "s9", "mode": "acceptEdits"})]
    assert "mode: acceptEdits" in capsys.readouterr().out


def test_cli_set_permission_mode_invalid_no_request(monkeypatch, capsys):
    def boom(*a, **k):
        raise AssertionError("no HTTP expected")
    monkeypatch.setattr(tui, "_http", boom)
    assert tui.main(["--set-permission-mode", "bogus"]) == 1
    assert "invalid mode" in capsys.readouterr().err


def test_cli_set_permission_mode_server_error(monkeypatch, capsys):
    monkeypatch.setattr(tui, "_http", lambda *a, **k: {
        "ok": False, "status": 403, "err": "forbidden"})
    assert tui.main(["--set-permission-mode", "yolo"]) == 1
    assert "forbidden" in capsys.readouterr().err


def test_tui_url_safety():
    assert tui.validate_base_url("https://remote.example")[0] is True
    assert tui.validate_base_url("http://127.0.0.1:7125")[0] is True
    assert tui.validate_base_url("http://localhost:7125")[0] is True
    assert tui.validate_base_url("http://remote.example")[0] is False
    assert tui.validate_base_url("ftp://127.0.0.1")[0] is False
    r = tui._http("GET", "/health", token="t", base="http://remote.example", timeout=1)
    assert r["ok"] is False and "loopback" in r["err"]
