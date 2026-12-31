"""Offline characterization tests for gama_direct_hc_node.direct_hc_node and harness wrapper g._direct_hc_node."""
import json
import os
import socket
import types

import pytest

import gama_direct_hc_node as m
import gama_harness as g


class FakeSock:
    def __init__(self, chunks, sendall_exc=None):
        self.chunks = list(chunks)
        self.sent = b""
        self.closed = False
        self.timeout = None
        self.opts = []
        self.sendall_exc = sendall_exc

    def settimeout(self, t):
        self.timeout = t

    def setsockopt(self, *a):
        self.opts.append(a)

    def sendall(self, b):
        if self.sendall_exc:
            raise self.sendall_exc
        self.sent += b

    def recv(self, n):
        return self.chunks.pop(0) if self.chunks else b""

    def close(self):
        self.closed = True


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def time(self):
        return self.t


@pytest.fixture
def env(monkeypatch):
    monkeypatch.delenv("GAMA_DIRECT_TCP", raising=False)
    monkeypatch.delenv("GAMA_HC_TOKEN", raising=False)
    monkeypatch.delenv("GAMA_HC_DIRECT_PORT", raising=False)
    clock = Clock()
    ns = types.SimpleNamespace(
        CONFIG={}, _DIRECT_BAD={}, _node_ts_ip=lambda n: "100.1.2.3",
        json=json, os=os, time=clock)
    calls = []

    def install(*socks_or_excs):
        q = list(socks_or_excs)

        def cc(addr, timeout=None):
            calls.append((addr, timeout))
            x = q.pop(0)
            if isinstance(x, Exception):
                raise x
            return x
        monkeypatch.setattr(socket, "create_connection", cc)
    ns.install = install
    ns.calls = calls
    ns.clock = clock
    return ns


def _ok(d):
    return [(json.dumps(d) + "\n").encode()]


def test_env_disable(env, monkeypatch):
    for v in ("0", "false", "OFF", "No"):
        monkeypatch.setenv("GAMA_DIRECT_TCP", v)
        assert m.direct_hc_node(env, "workstation", "x") is None
    assert env.calls == []


def test_bad_cache_active_and_expired(env):
    env._DIRECT_BAD["workstation"] = 1001.0
    assert m.direct_hc_node(env, "workstation", "x") is None
    assert env.calls == []
    env.clock.t = 1002.0
    s = FakeSock(_ok({"ok": True}))
    env.install(s)
    assert m.direct_hc_node(env, "workstation", "x") == {"ok": True}


def test_missing_ip(env):
    env._node_ts_ip = lambda n: ""
    assert m.direct_hc_node(env, "workstation", "x") is None
    assert env._DIRECT_BAD == {}


def test_request_construction_and_success(env):
    s = FakeSock([b'{"ok": true, ', b'"v": "\xc4\x87"}\nrest'])
    env.install(s)
    r = m.direct_hc_node(env, "Server", "hello", timeout=30)
    assert r == {"ok": True, "v": "ć"}
    assert env.calls == [(("100.1.2.3", 7130), 1.5)]  # server port 7130
    assert s.timeout == 30
    assert json.loads(s.sent.decode()) == {"cmd": "hello"}
    assert s.sent.endswith(b"\n")
    assert s.closed
    assert s.opts and s.opts[0][1] == socket.TCP_NODELAY
    assert env._DIRECT_BAD == {}


def test_connect_timeout_min(env):
    env.install(FakeSock(_ok({"ok": 1})))
    m.direct_hc_node(env, "workstation", "x", timeout=1)
    assert env.calls[0][1] == 1


def test_token_env_over_config(env, monkeypatch):
    env.CONFIG["hc_tok"] = "cfg"
    s = FakeSock(_ok({"ok": True}))
    env.install(s)
    m.direct_hc_node(env, "workstation", "x")
    assert json.loads(s.sent)["tok"] == "cfg"
    monkeypatch.setenv("GAMA_HC_TOKEN", "envt")
    s2 = FakeSock(_ok({"ok": True}))
    env.install(s2)
    m.direct_hc_node(env, "workstation", "x")
    assert json.loads(s2.sent)["tok"] == "envt"


def test_default_port_env(env, monkeypatch):
    monkeypatch.setenv("GAMA_HC_DIRECT_PORT", "7999")
    env.install(FakeSock(_ok({"ok": True})))
    m.direct_hc_node(env, "unknownnode", "x")
    assert env.calls[0][0][1] == 7999


@pytest.mark.parametrize("chunks", [[], [b"\n"], [b"[1]\n"], [b"notjson\n"]])
def test_bad_responses_mark_45s(env, chunks):
    s = FakeSock(chunks)
    env.install(s)
    assert m.direct_hc_node(env, "workstation", "x") is None
    assert env._DIRECT_BAD["workstation"] == 1045.0
    assert s.closed


def test_refused_response_marks_600(env):
    env.install(FakeSock(_ok({"ok": False, "err": "Connection REFUSED"})))
    assert m.direct_hc_node(env, "workstation", "x") is None
    assert env._DIRECT_BAD["workstation"] == 1600.0


def test_ok_false_other_err_returned(env):
    env.install(FakeSock(_ok({"ok": False, "err": "boom"})))
    assert m.direct_hc_node(env, "workstation", "x") == {"ok": False, "err": "boom"}


def test_connect_timeout_and_refused_exception(env):
    env.install(socket.timeout("timed out"))
    assert m.direct_hc_node(env, "workstation", "x") is None
    assert env._DIRECT_BAD["workstation"] == 1045.0
    env.install(ConnectionRefusedError("refused"))
    assert m.direct_hc_node(env, "kuca", "x") is None
    assert env._DIRECT_BAD["kuca"] == 1600.0


def test_send_error_closes_socket(env):
    s = FakeSock([], sendall_exc=OSError("pipe"))
    env.install(s)
    assert m.direct_hc_node(env, "workstation", "x") is None
    assert s.closed


def test_nodeb_fallback_port(env):
    env.install(OSError("down"), FakeSock(_ok({"ok": True, "p": 2})))
    assert m.direct_hc_node(env, "nodeb", "x") == {"ok": True, "p": 2}
    assert [c[0][1] for c in env.calls] == [7100, 7101]
    assert env._DIRECT_BAD == {}


def test_nodeb_both_fail_uses_last_error(env):
    env.install(OSError("a"), ConnectionRefusedError("refused b"))
    assert m.direct_hc_node(env, "nodeb", "x") is None
    assert env._DIRECT_BAD["nodeb"] == 1600.0


def test_wrapper_forwards(monkeypatch):
    seen = []

    def fake(h, node, cmd, timeout=120):
        seen.append((h, node, cmd, timeout))
        return {"r": 1}
    monkeypatch.setattr(g, "_direct_hc_node_core", fake)
    assert g._direct_hc_node("n", "c") == {"r": 1}
    assert g._direct_hc_node("n", "c", timeout=7) == {"r": 1}
    assert g._direct_hc_node("n", "c", 9) == {"r": 1}
    assert seen[0] == (g, "n", "c", 120)
    assert seen[1][3] == 7 and seen[2][3] == 9
