"""Batch 189: HTTP /process bridge for TUI jobs/process activity overlay."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gama_harness as g
from test_import_worktree_http import iw_server, _req, _err  # noqa: F401


def test_process_route_list_calls_tool(iw_server, monkeypatch):
    port, _tmp = iw_server
    calls = []

    def fake_nt_process(args):
        calls.append((dict(args), g._CUR_SID_V.get()))
        return {"ok": True, "count": 1, "processes": [{"pid": 4242, "status": "running"}]}

    monkeypatch.setattr(g, "_nt_process", fake_nt_process)
    r = _req(port, "/process", body={"action": "list", "sid": "sid-1"})
    assert r.get("ok") is True
    assert r.get("count") == 1 and r["processes"][0]["pid"] == 4242
    assert calls == [({"action": "list"}, "sid-1")]
    assert g._CUR_SID_V.get() != "sid-1"


def test_process_route_output_and_kill_passthrough(iw_server, monkeypatch):
    port, _tmp = iw_server
    calls = []

    def fake_nt_process(args):
        calls.append(dict(args))
        return {"ok": True, "pid": args.get("pid"), "action_seen": args.get("action"),
                "tail": "line1\nline2"}

    monkeypatch.setattr(g, "_nt_process", fake_nt_process)
    r = _req(port, "/process", body={"action": "output", "pid": 7, "tail": 20, "sid": "sid-1"})
    assert r.get("ok") is True and r.get("pid") == 7 and r.get("tail") == "line1\nline2"
    r2 = _req(port, "/process", body={"action": "kill", "pid": 7, "sid": "sid-1"})
    assert r2.get("ok") is True and calls[-1]["action"] == "kill"


def test_process_route_auth_and_validation(iw_server, monkeypatch):
    port, _tmp = iw_server
    monkeypatch.setattr(g, "_nt_process", lambda args: {"ok": True, "args": args})
    code, _er = _err(port, "/process", body={"action": "list", "sid": "sid-1"}, token="bad")
    assert code == 401
    code, er = _err(port, "/process", body=["not", "an", "object"])
    assert code == 400 and "object" in er.get("err", "")


def test_process_route_tool_error_is_returned(iw_server, monkeypatch):
    port, _tmp = iw_server

    def boom(args):
        raise RuntimeError("process boom")

    monkeypatch.setattr(g, "_nt_process", boom)
    code, r = _err(port, "/process", body={"action": "list", "sid": "sid-1"})
    assert code == 500 and r.get("ok") is False and "process:" in r.get("err", "")


def test_process_route_requires_sid_and_scopes_context(iw_server, monkeypatch):
    port, _tmp = iw_server
    monkeypatch.setattr(g, "_token_admin_ok", lambda t: False)
    monkeypatch.setattr(g, "_sess_can_access", lambda *a, **k: False)
    code, er = _err(port, "/process", body={"action": "list"}, token="tok")
    assert code == 400 and "sid" in er.get("err", "")
    code, er = _err(port, "/process", body={"action": "list", "sid": "other"}, token="tok")
    assert code == 403
    monkeypatch.setattr(g, "_sess_can_access", lambda *a, **k: True)
    seen = []
    monkeypatch.setattr(g, "_nt_process", lambda args: seen.append((dict(args), g._CUR_SID_V.get())) or {"ok": True})
    r = _req(port, "/process", body={"action": "output", "pid": 9, "sid": "s1"}, token="tok")
    assert r.get("ok") is True
    assert seen == [({"action": "output", "pid": 9}, "s1")]
    assert g._CUR_SID_V.get() != "s1"
