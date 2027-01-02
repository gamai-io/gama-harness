"""Batch 182: CLI resume (-c/-s), App sid, lifetime session cost (offline)."""
import json
import os
import types

import pytest

import gama_tui as T
from gama_core.sessions import session_cost_lifetime as scl
from gama_core.sessions.session_cost_lifetime import session_cost_lifetime


# ---- latest_session_sid -----------------------------------------------------
def test_latest_from_server_newest_ts(monkeypatch):
    items = [{"sid": "a", "ts": 10}, {"sid": "b", "ts": "30.5"}, {"sid": "c", "updated_at": 20},
             "junk", {"sid": "", "ts": 999}]
    monkeypatch.setattr(T, "list_sessions", lambda t="", b="": {"ok": True, "items": items})
    assert T.latest_session_sid() == "b"


def test_latest_server_no_ts_first(monkeypatch):
    monkeypatch.setattr(T, "list_sessions",
                        lambda t="", b="": {"ok": True, "items": [{"sid": "x"}, {"sid": "y"}]})
    assert T.latest_session_sid() == "x"


def test_latest_fallback_local(monkeypatch):
    monkeypatch.setattr(T, "list_sessions", lambda t="", b="": {"ok": False, "items": []})
    monkeypatch.setattr(T, "_read_sids", lambda: {"old": {"ts": 1}, "new": {"ts": 50}, "": {"ts": 99}})
    assert T.latest_session_sid() == "new"


def test_latest_fallback_when_list_raises(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("net")
    monkeypatch.setattr(T, "list_sessions", boom)
    monkeypatch.setattr(T, "_read_sids", lambda: {"l": {"ts": 5}})
    assert T.latest_session_sid() == "l"


def test_latest_none(monkeypatch):
    monkeypatch.setattr(T, "list_sessions", lambda t="", b="": {"ok": True, "items": []})
    monkeypatch.setattr(T, "_read_sids", lambda: {})
    assert T.latest_session_sid() == ""


# ---- resolve_cli_session ----------------------------------------------------
def test_resolve_explicit_wins(monkeypatch):
    monkeypatch.setattr(T, "latest_session_sid", lambda *a, **k: "latest")
    assert T.resolve_cli_session(True, " mine ") == ("mine", "")


def test_resolve_continue(monkeypatch):
    monkeypatch.setattr(T, "latest_session_sid", lambda *a, **k: "latest")
    assert T.resolve_cli_session(True, "") == ("latest", "")


def test_resolve_continue_local_fallback(monkeypatch):
    monkeypatch.setattr(T, "latest_session_sid", lambda *a, **k: "")
    assert T.resolve_cli_session(True, "", local_sid="loc") == ("loc", "")


def test_resolve_continue_none_error(monkeypatch):
    monkeypatch.setattr(T, "latest_session_sid", lambda *a, **k: "")
    sid, err = T.resolve_cli_session(True, "")
    assert sid == "" and "--continue" in err


def test_resolve_no_flags():
    assert T.resolve_cli_session(False, "") == ("", "")


# ---- run_prompt / App / main ------------------------------------------------
def test_run_prompt_passes_sid(monkeypatch, capsys):
    seen = {}

    def fake_chat(prompt, sid, **k):
        seen["sid"] = sid
        return {"ok": True, "say": "hi"}
    monkeypatch.setattr(T, "chat", fake_chat)
    assert T.run_prompt("p", sid="given-1") == 0
    assert seen["sid"] == "given-1"
    assert "hi" in capsys.readouterr().out
    assert T.run_prompt("p") == 0 and seen["sid"].startswith("tui-")
    monkeypatch.setattr(T, "chat", lambda *a, **k: {"ok": False, "say": ""})
    assert T.run_prompt("p", sid="  ") == 1


def test_app_sid():
    pytest.importorskip("curses")
    a = T.App("t", "http://x", sid="resume-me")
    assert a.sid == "resume-me"
    b = T.App("t", "http://x")
    assert b.sid.startswith("tui-") and b.sid != "resume-me"
    assert T.App("t", "http://x", sid="  ").sid.startswith("tui-")


def _main_env(monkeypatch, tmp_path):
    monkeypatch.setenv("GAMA_TUI_SIDS", str(tmp_path / "sids.json"))
    calls = []

    def fake_chat(prompt, sid, **k):
        calls.append((prompt, sid))
        return {"ok": True, "say": "ok"}
    monkeypatch.setattr(T, "chat", fake_chat)
    return calls


def test_main_continue(monkeypatch, tmp_path):
    calls = _main_env(monkeypatch, tmp_path)
    monkeypatch.setattr(T, "list_sessions", lambda t="", b="": {
        "ok": True, "items": [{"sid": "s-old", "ts": 1}, {"sid": "s-new", "ts": 2}]})
    assert T.main(["-c", "--prompt", "hello", "--token", "tok"]) == 0
    assert calls == [("hello", "s-new")]


def test_main_session_explicit(monkeypatch, tmp_path):
    calls = _main_env(monkeypatch, tmp_path)
    monkeypatch.setattr(T, "list_sessions",
                        lambda t="", b="": {"ok": True, "items": [{"sid": "z", "ts": 9}]})
    assert T.main(["-s", "pick", "--prompt", "yo", "--token", "tok"]) == 0
    assert calls == [("yo", "pick")]


def test_main_continue_no_sessions(monkeypatch, tmp_path, capsys):
    calls = _main_env(monkeypatch, tmp_path)
    monkeypatch.setattr(T, "list_sessions", lambda t="", b="": {"ok": True, "items": []})
    monkeypatch.setattr(T, "_read_sids", lambda: {})
    assert T.main(["--continue", "--prompt", "x", "--token", "tok"]) == 1
    assert calls == []
    assert "--continue" in capsys.readouterr().err


# ---- lifetime cost ----------------------------------------------------------
@pytest.fixture(autouse=True)
def _clear_cache():
    scl._CACHE.clear()
    yield
    scl._CACHE.clear()


def _w(p, rows, mode="w"):
    with open(p, mode, encoding="utf-8") as f:
        for r in rows:
            f.write((r if isinstance(r, str) else json.dumps(r)) + "\n")


def test_lifetime_sums_old_and_recent(tmp_path):
    p = tmp_path / "usage.jsonl"
    _w(p, [{"sid": "a", "cost_usd": 1.5, "ts": 1},
           {"sid": "a", "cost_usd": 0.25, "ts": 2 ** 31},
           {"sid": "b", "cost_usd": 9}])
    assert session_cost_lifetime(None, "a", path=str(p)) == 1.75
    assert session_cost_lifetime(None, "b", path=str(p)) == 9.0
    assert session_cost_lifetime(None, "zzz", path=str(p)) == 0.0


def test_lifetime_ignores_garbage(tmp_path):
    p = tmp_path / "usage.jsonl"
    _w(p, ["{broken", "[1,2]", "42", "", {"sid": "", "cost_usd": 5}, {"cost_usd": 5},
           {"sid": "a", "cost_usd": "x"}, {"sid": "a", "cost_usd": None}, {"sid": "a", "cost_usd": 2}])
    assert session_cost_lifetime(None, "a", path=str(p)) == 2.0


def test_lifetime_missing_and_empty_sid(tmp_path):
    assert session_cost_lifetime(None, "a", path=str(tmp_path / "none.jsonl")) == 0.0
    p = tmp_path / "u.jsonl"
    _w(p, [{"sid": "a", "cost_usd": 1}])
    assert session_cost_lifetime(None, "", path=str(p)) == 0.0
    assert session_cost_lifetime(None, None, path=str(p)) == 0.0


def test_lifetime_incremental(tmp_path):
    p = tmp_path / "u.jsonl"
    _w(p, [{"sid": "a", "cost_usd": 1}])
    assert session_cost_lifetime(None, "a", path=str(p)) == 1.0
    off1 = scl._CACHE[os.path.abspath(str(p))]["off"]
    _w(p, [{"sid": "a", "cost_usd": 0.5}, {"sid": "b", "cost_usd": 2}], mode="a")
    assert session_cost_lifetime(None, "a", path=str(p)) == 1.5
    st = scl._CACHE[os.path.abspath(str(p))]
    assert st["off"] > off1 and st["totals"]["b"] == 2.0


def test_lifetime_partial_line_deferred(tmp_path):
    p = tmp_path / "u.jsonl"
    _w(p, [{"sid": "a", "cost_usd": 1}])
    with open(p, "a") as f:
        f.write('{"sid": "a", "cost_usd": 4')
    assert session_cost_lifetime(None, "a", path=str(p)) == 1.0
    with open(p, "a") as f:
        f.write("}\n")
    assert session_cost_lifetime(None, "a", path=str(p)) == 5.0


def test_lifetime_truncation_resets(tmp_path):
    p = tmp_path / "u.jsonl"
    _w(p, [{"sid": "a", "cost_usd": 10}, {"sid": "a", "cost_usd": 10}])
    assert session_cost_lifetime(None, "a", path=str(p)) == 20.0
    _w(p, [{"sid": "a", "cost_usd": 1}])
    assert session_cost_lifetime(None, "a", path=str(p)) == 1.0


def test_lifetime_default_path_from_harness(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    _w(out / "usage.jsonl", [{"sid": "a", "cost_usd": 3}])
    h = types.SimpleNamespace(_data_root=lambda: str(tmp_path))
    assert session_cost_lifetime(h, "a") == 3.0


def test_lifetime_never_raises():
    assert session_cost_lifetime(object(), "a") == 0.0
