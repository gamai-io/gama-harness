"""Offline characterization tests for gama_mcp_call.mcp_call and harness wrapper g.mcp_call."""
import json as _json
import os
import types

import pytest

import gama_mcp_call as m
import gama_harness as g


class _Resp:
    def __init__(self, payload=None, bad=False):
        self.payload, self.bad = payload, bad

    def json(self):
        if self.bad:
            raise ValueError("bad json")
        return self.payload


def _ns(**kw):
    logs, execs, posts = [], [], []
    post = kw.pop("post", None)

    def _post(url, **k):
        posts.append((url, k))
        if isinstance(post, Exception):
            raise post
        return post if post is not None else _Resp({"ok": True, "result": {}})

    def _exec(n, a):
        execs.append((n, a))
        return {"ok": True, "via": "exec", "n": n}

    ns = types.SimpleNamespace(
        CONFIG=kw.pop("CONFIG", {}),
        MCP_URL=kw.pop("MCP_URL", "http://mcp"),
        _cur_user=kw.pop("cur_user", lambda: "user"),
        _db_from_text=kw.pop("db_from_text", lambda t: ""),
        _local_sql=kw.pop("local_sql", lambda q, db: None),
        _profile_gate_blocked=kw.pop("gate", lambda n, a: None),
        _self_restart_block=kw.pop("srb", lambda c: None),
        _sql_guard=kw.pop("guard", lambda q: (True, "")),
        exec_tool=kw.pop("exec_tool", _exec),
        json=_json,
        log=lambda *a, **k: logs.append(a),
        os=kw.pop("os", os),
        requests=types.SimpleNamespace(post=_post),
    )
    assert not kw, kw
    ns.logs, ns.execs, ns.posts = logs, execs, posts
    return ns


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("GAMA_HC_TOKEN", raising=False)
    monkeypatch.delenv("GAMA_MCP_TIMEOUT", raising=False)


def test_profile_gate_blocks():
    seen = []
    ns = _ns(gate=lambda n, a: seen.append((n, a)) or {"ok": False, "blocked": "p"})
    assert m.mcp_call(ns, "x", {"a": 1}) == {"ok": False, "blocked": "p"}
    assert seen == [("x", {"a": 1})] and not ns.posts


def test_gate_gets_empty_dict_for_non_dict_args():
    seen = []
    ns = _ns(gate=lambda n, a: seen.append(a))
    m.mcp_call(ns, "x", "str")
    assert seen == [{}]


@pytest.mark.parametrize("nm", ["shell", "bash", "sh", "exec"])
def test_shell_goes_to_exec_tool_with_native_hand(nm):
    ns = _ns()
    r = m.mcp_call(ns, nm, {"cmd": "ls"})
    assert r["via"] == "exec"
    assert ns.execs == [(nm, {"cmd": "ls", "_native_hand": 1})]
    assert not ns.posts


def test_shell_command_key_and_already_native_falls_to_http():
    ns = _ns()
    m.mcp_call(ns, "shell", {"command": "ls"})
    assert ns.execs[0][1]["_native_hand"] == 1
    ns2 = _ns()
    m.mcp_call(ns2, "shell", {"cmd": "ls", "_native_hand": 1})
    assert not ns2.execs and len(ns2.posts) == 1


def test_shell_empty_cmd_goes_http():
    ns = _ns()
    m.mcp_call(ns, "shell", {"cmd": "  "})
    assert not ns.execs and len(ns.posts) == 1


def test_hc_self_restart_blocked_and_logged():
    ns = _ns(srb=lambda c: "nope")
    r = m.mcp_call(ns, "hc", {"cmd": "systemctl restart gama"})
    assert r == {"ok": False, "err": "nope", "blocked": "self_restart"}
    assert any("blokiran hc" in a[0] for a in ns.logs)
    assert not ns.execs and not ns.posts


def test_hc_exec_fallback_and_native_flag():
    ns = _ns()
    r = m.mcp_call(ns, "hc", {"command": "ls"})
    assert r["n"] == "hc"
    assert ns.execs == [("hc", {"command": "ls", "_native_hc": 1})]
    ns2 = _ns()
    m.mcp_call(ns2, "hc", {"cmd": "ls", "_native_hc": 1})
    assert not ns2.execs and len(ns2.posts) == 1


def test_native_hand_exception_logged_then_continues():
    def boom(n, a):
        raise RuntimeError("kaboom")

    ns = _ns(exec_tool=boom)
    r = m.mcp_call(ns, "shell", {"cmd": "ls"})
    assert r["ok"] is True and len(ns.posts) == 1
    assert ns.logs[0][1] == "error" and "kaboom" in ns.logs[0][0]


def test_vision_existing_path_uses_exec(tmp_path):
    p = tmp_path / "a.png"
    p.write_bytes(b"x")
    for key in ("path", "image", "file"):
        ns = _ns()
        r = m.mcp_call(ns, "vision", {key: str(p)})
        assert r["n"] == "vision" and not ns.posts


def test_vision_missing_path_or_non_dict_goes_http(tmp_path):
    ns = _ns()
    m.mcp_call(ns, "vision", {"path": str(tmp_path / "no")})
    assert len(ns.posts) == 1 and not ns.execs
    ns2 = _ns()
    m.mcp_call(ns2, "vision", None)
    assert len(ns2.posts) == 1


def test_sql_guard_rejects():
    ns = _ns(guard=lambda q: (False, "drop"))
    assert m.mcp_call(ns, "sql", {"query": "DROP"}) == {"ok": False, "err": "SQL odbijen: drop"}
    assert not ns.posts


def test_local_sql_ok_result():
    calls = []
    ns = _ns(local_sql=lambda q, db: calls.append((q, db)) or [1, 2])
    r = m.mcp_call(ns, "sql", {"query": "select 1", "db": " MyDB "})
    assert r == {"ok": True, "result": [1, 2]}
    assert calls == [("select 1", "mydb")] and not ns.posts


def test_local_sql_failure_dict_returned_as_is():
    ns = _ns(local_sql=lambda q, db: {"ok": False, "err": "e"})
    assert m.mcp_call(ns, "sql", {"query": "q"}) == {"ok": False, "err": "e"}


def test_local_sql_ok_dict_wrapped():
    ns = _ns(local_sql=lambda q, db: {"ok": True, "rows": 1})
    assert m.mcp_call(ns, "sql", {"query": "q"}) == {"ok": True, "result": {"ok": True, "rows": 1}}


def test_db_from_text_and_default_db():
    calls = []
    ns = _ns(db_from_text=lambda t: "fromtext", cur_user=lambda: "txt",
             local_sql=lambda q, db: calls.append(db) or "r")
    m.mcp_call(ns, "sql", {"query": "q"})
    ns2 = _ns(local_sql=lambda q, db: calls.append(db) or "r")
    m.mcp_call(ns2, "sql", {"query": "q", "db": ""})
    assert calls == ["fromtext", "appdb"]


def test_local_sql_none_falls_to_http():
    ns = _ns()
    m.mcp_call(ns, "sql", {"query": "q"})
    assert len(ns.posts) == 1


def test_sql_non_dict_args_skip_guard_and_go_http():
    def guard(q):
        raise AssertionError("guard must not run")

    ns = _ns(guard=guard)
    m.mcp_call(ns, "sql", None)
    assert ns.posts[0][1]["json"] == {"name": "sql", "arguments": {}}


def test_http_request_shape_default_and_env(monkeypatch):
    ns = _ns(CONFIG={"hc_tok": "cfg"}, MCP_URL="http://h:1")
    m.mcp_call(ns, "t", {"a": 1})
    url, k = ns.posts[0]
    assert url == "http://h:1/call"
    assert k["json"] == {"name": "t", "arguments": {"a": 1}}
    assert k["headers"] == {"X-Token": "cfg"} and k["timeout"] == 300
    monkeypatch.setenv("GAMA_HC_TOKEN", "env")
    monkeypatch.setenv("GAMA_MCP_TIMEOUT", "7")
    ns2 = _ns(CONFIG={"hc_tok": "cfg"})
    m.mcp_call(ns2, "t", {})
    k2 = ns2.posts[0][1]
    assert k2["headers"] == {"X-Token": "env"} and k2["timeout"] == 7


def test_no_token_empty_header():
    ns = _ns()
    m.mcp_call(ns, "t", {})
    assert ns.posts[0][1]["headers"] == {"X-Token": ""}


def test_http_success_dict_adds_ok_and_logs():
    ns = _ns(post=_Resp({"ok": True, "result": {"x": 1}}))
    assert m.mcp_call(ns, "t", {"a": "e"}) == {"x": 1, "ok": True}
    msg = ns.logs[-1][0]
    assert msg.startswith("mcp_call t args=") and "ok=True" in msg


def test_http_existing_ok_preserved():
    ns = _ns(post=_Resp({"ok": True, "result": {"ok": False, "err": "z"}}))
    assert m.mcp_call(ns, "t", {}) == {"ok": False, "err": "z"}


def test_http_result_json_string_parsed():
    ns = _ns(post=_Resp({"ok": True, "result": '{"a": 2}'}))
    assert m.mcp_call(ns, "t", {}) == {"a": 2, "ok": True}


def test_http_result_plain_string_becomes_text():
    ns = _ns(post=_Resp({"ok": True, "result": "hello"}))
    r = m.mcp_call(ns, "t", {})
    assert r == {"text": "hello", "ok": True}
    assert "hello" in ns.logs[-1][0]


def test_http_result_non_dict_wrapped():
    ns = _ns(post=_Resp({"ok": True, "result": [1]}))
    assert m.mcp_call(ns, "t", {}) == {"result": [1], "ok": True}
    ns2 = _ns(post=_Resp({"ok": True}))
    assert m.mcp_call(ns2, "t", {}) == {"result": None, "ok": True}


def test_http_json_string_non_dict_wrapped():
    ns = _ns(post=_Resp({"ok": True, "result": "[1]"}))
    assert m.mcp_call(ns, "t", {}) == {"result": [1], "ok": True}


def test_http_not_ok_marks_false():
    ns = _ns(post=_Resp({"ok": False, "result": {"a": 1}}))
    assert m.mcp_call(ns, "t", {}) == {"a": 1, "ok": False}
    ns2 = _ns(post=_Resp({}))
    assert m.mcp_call(ns2, "t", {})["ok"] is False


def test_http_inner_status_error():
    ns = _ns(post=_Resp({"ok": True, "result": {"status": 500}}))
    r = m.mcp_call(ns, "t", {})
    assert r["ok"] is False and r["err"] == "http 500"


def test_http_status_below_400_not_error():
    ns = _ns(post=_Resp({"ok": True, "result": {"status": 200}}))
    assert m.mcp_call(ns, "t", {})["ok"] is True


def test_http_detail_and_error_fields():
    ns = _ns(post=_Resp({"ok": True, "result": {"detail": "d" * 300}}))
    r = m.mcp_call(ns, "t", {})
    assert r["ok"] is False and r["err"] == "d" * 200
    ns2 = _ns(post=_Resp({"ok": True, "result": {"error": "bad"}}))
    assert m.mcp_call(ns2, "t", {})["err"] == "bad"


def test_http_inner_result_error_sets_http_err():
    ns = _ns(post=_Resp({"ok": True, "result": {"result": {"error": "x"}}}))
    r = m.mcp_call(ns, "t", {})
    assert r["ok"] is False and r["err"] == "http None"


def test_http_inner_error_keeps_existing_err():
    ns = _ns(post=_Resp({"ok": True, "result": {"status": 404, "err": "mine"}}))
    assert m.mcp_call(ns, "t", {})["err"] == "mine"


def test_http_bad_json_returns_error():
    ns = _ns(post=_Resp(bad=True))
    assert m.mcp_call(ns, "t", {}) == {"ok": False, "err": "mcp_call: bad json"}


def test_http_timeout_error_truncated():
    ns = _ns(post=TimeoutError("t" * 400))
    r = m.mcp_call(ns, "t", {})
    assert r["ok"] is False and r["err"] == "mcp_call: " + "t" * 150


def test_http_null_json_treated_empty():
    ns = _ns(post=_Resp(None))
    assert m.mcp_call(ns, "t", {})["ok"] is False


def test_log_failure_swallowed():
    ns = _ns(post=_Resp({"ok": True, "result": {"a": 1}}))

    def badlog(*a, **k):
        raise RuntimeError("log")

    ns.log = badlog
    assert m.mcp_call(ns, "t", {"a": 1})["ok"] is True


def test_unserializable_args_log_skipped_result_kept():
    ns = _ns(post=_Resp({"ok": True, "result": {"a": 1}}))
    r = m.mcp_call(ns, "t", {"a": object()})
    assert r["ok"] is True and not ns.logs


def test_none_name_goes_http():
    ns = _ns()
    r = m.mcp_call(ns, None, None)
    assert r["ok"] is True
    assert ns.posts[0][1]["json"] == {"name": None, "arguments": {}}


def test_wrapper_forwards(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "mcp_call_core", lambda h, n, a: seen.append((h, n, a)) or "R")
    assert g.mcp_call("n", {"a": 1}) == "R"
    assert seen == [(g, "n", {"a": 1})]
