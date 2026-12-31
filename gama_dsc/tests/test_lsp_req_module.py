"""Offline characterization tests for gama_lsp_req.lsp_req and harness wrapper g._lsp_req."""
import json
import types

import pytest

import gama_lsp_req as m
import gama_harness as g


class _Clock:
    def __init__(self, t=1000.0, step=0.0):
        self.t = t
        self.step = step

    def time(self):
        v = self.t
        self.t += self.step
        return v


class _Thread:
    """Fake thread: runs target synchronously on start; is_alive configurable."""
    alive = False
    instances = []
    start_exc = None

    def __init__(self, target=None, daemon=None):
        self.target = target
        self.daemon = daemon
        self.joined = None
        _Thread.instances.append(self)

    def start(self):
        if _Thread.start_exc:
            raise _Thread.start_exc
        if not _Thread.alive:
            self.target()

    def join(self, t=None):
        self.joined = t

    def is_alive(self):
        return _Thread.alive


class _Threading:
    Thread = _Thread


class _Bridge:
    def __init__(self, ret=None, exc=None):
        self.ret, self.exc, self.calls = ret, exc, []

    def call(self, name, args, **kw):
        self.calls.append((name, args, kw))
        if self.exc:
            raise self.exc
        return self.ret


class _OS:
    def __init__(self, env=None):
        self.environ = env or {}


def _h(bridge=None, dead=0.0, tmo=30, env=None, clock=None):
    _Thread.alive = False
    _Thread.instances = []
    _Thread.start_exc = None
    return types.SimpleNamespace(
        _LSP_DEAD_UNTIL=[dead], _LSP_TMO=tmo, _mcp_bridge=bridge,
        _threading=_Threading, json=json, os=_OS(env),
        time=clock or _Clock(),
    )


def test_no_bridge():
    h = _h(bridge=None)
    assert m.lsp_req(h, "t", {}) == (False, None, 0, "MCP gateway nije aktivan (serena nedostupna)")


def test_dead_until_blocks_and_expires():
    b = _Bridge({"result": {"text": "{}"}})
    h = _h(b, dead=2000.0, clock=_Clock(1000.0))
    assert m.lsp_req(h, "t", {}) == (False, None, 0, "serena cooldown (fallback AST/grep)")
    assert b.calls == []
    h.time = _Clock(2000.0)  # boundary: not < dead -> proceeds
    ok, d, ms, e = m.lsp_req(h, "t", {})
    assert ok is True and d == {} and len(b.calls) == 1


def test_success_json_text_and_call_shape():
    b = _Bridge({"result": {"text": '{"a": 1}'}, "ms": 42})
    h = _h(b)
    args = {"p": "x"}
    assert m.lsp_req(h, "find_symbol", args) == (True, {"a": 1}, 42, "")
    assert b.calls == [("serena.find_symbol", args, {"route": "auto", "no_cache": True})]
    assert b.calls[0][1] is args
    assert _Thread.instances[0].daemon is True


def test_non_json_text_wrapped():
    h = _h(_Bridge({"result": {"text": "plain"}}))
    assert m.lsp_req(h, "t", {})[:2] == (True, {"text": "plain"})


def test_dict_without_text_returned_as_is():
    res = {"ok": True, "x": 1}
    h = _h(_Bridge({"result": res}))
    ok, d, ms, e = m.lsp_req(h, "t", {})
    assert (ok, e) == (True, "") and d is res


def test_ok_false_uses_text_then_err_then_default_and_truncates():
    assert m.lsp_req(_h(_Bridge({"result": {"ok": False, "text": "boom"}})), "t", {})[:4:3] == (False, "boom")
    assert m.lsp_req(_h(_Bridge({"result": {"ok": False, "err": "E"}})), "t", {})[3] == "E"
    assert m.lsp_req(_h(_Bridge({"result": {"ok": False}})), "t", {})[3] == "serena greska"
    r = m.lsp_req(_h(_Bridge({"result": {"ok": False, "text": "x" * 7000}})), "t", {})
    assert r[1] is None and len(r[3]) == 6000


def test_string_result_json_and_plain():
    assert m.lsp_req(_h(_Bridge({"result": "[1, 2]"})), "t", {})[:2] == (True, [1, 2])
    assert m.lsp_req(_h(_Bridge({"result": "hello"})), "t", {})[:2] == (True, {"text": "hello"})


@pytest.mark.parametrize("ret", [{}, {"result": None}, {"result": 5}, {"result": []}, None])
def test_empty_result_shapes(ret):
    h = _h(_Bridge(ret))
    assert m.lsp_req(h, "sym", {}) == (False, None, 0, "prazan odgovor serena.sym")


def test_bridge_exception_becomes_gateway_error():
    h = _h(_Bridge(exc=RuntimeError("x" * 300)))
    ok, d, ms, e = m.lsp_req(h, "t", {})
    assert (ok, d) == (False, None)
    assert e == "gateway: " + "x" * 200


def test_gateway_err_dict_from_bridge():
    h = _h(_Bridge({"_err": "bad", "ms": 7}))
    assert m.lsp_req(h, "t", {}) == (False, None, 7, "gateway: bad")


def test_ms_fallback_to_elapsed_and_bad_ms():
    h = _h(_Bridge({"result": "{}"}), clock=_Clock(100.0, step=0.5))
    ok, d, ms, e = m.lsp_req(h, "t", {})
    assert ok and ms == 500  # t0 at 100.0 (after dead check), elapsed read at 100.5
    h = _h(_Bridge({"result": "{}", "ms": "abc"}), clock=_Clock(100.0, step=0.5))
    assert m.lsp_req(h, "t", {})[2] == 500


@pytest.mark.parametrize("timeout,env_tmo,expect", [
    (None, 30, 30), (0, 30, 30), (5, 30, 5), (7.9, 30, 7),
])
def test_timeout_defaults(timeout, env_tmo, expect):
    h = _h(_Bridge({"result": "{}"}), tmo=env_tmo)
    m.lsp_req(h, "t", {}, timeout=timeout)
    assert _Thread.instances[0].joined == expect


def test_timeout_positional_param():
    h = _h(_Bridge({"result": "{}"}))
    m.lsp_req(h, "t", {}, 9)
    assert _Thread.instances[0].joined == 9


def test_timeout_path_sets_cooldown_default():
    b = _Bridge({"result": "{}"})
    h = _h(b, clock=_Clock(1000.0))
    _Thread.alive = True
    r = m.lsp_req(h, "tool", {}, timeout=3)
    assert r[:2] == (False, None) and r[3] == "timeout 3s (serena.tool)"
    assert h._LSP_DEAD_UNTIL[0] == 1600.0
    # subsequent call blocked
    assert m.lsp_req(h, "tool", {})[3] == "serena cooldown (fallback AST/grep)"


def test_timeout_cooldown_env_and_invalid_and_empty():
    h = _h(_Bridge({"result": "{}"}), env={"GAMA_LSP_COOLDOWN": "50"})
    _Thread.alive = True
    m.lsp_req(h, "t", {}, timeout=1)
    assert h._LSP_DEAD_UNTIL[0] == 1050.0
    h = _h(_Bridge({"result": "{}"}), env={"GAMA_LSP_COOLDOWN": ""})
    _Thread.alive = True
    m.lsp_req(h, "t", {}, timeout=1)
    assert h._LSP_DEAD_UNTIL[0] == 1600.0
    h = _h(_Bridge({"result": "{}"}), env={"GAMA_LSP_COOLDOWN": "zzz"}, dead=5.0)
    _Thread.alive = True
    r = m.lsp_req(h, "t", {}, timeout=1)
    assert r[3] == "timeout 1s (serena.t)"
    assert h._LSP_DEAD_UNTIL[0] == 5.0  # invalid env: unchanged


def test_thread_start_failure():
    h = _h(_Bridge({"result": "{}"}))
    _Thread.start_exc = OSError("no threads " + "y" * 300)
    ok, d, ms, e = m.lsp_req(h, "t", {})
    assert (ok, d, ms) == (False, None, 0)
    assert e == "thread: no threads " + "y" * (150 - len("no threads "))


def test_id_order_sequential_calls():
    b = _Bridge({"result": "{}"})
    h = _h(b)
    m.lsp_req(h, "a", {"i": 1})
    m.lsp_req(h, "b", {"i": 2})
    m.lsp_req(h, "c", {"i": 3})
    assert [c[0] for c in b.calls] == ["serena.a", "serena.b", "serena.c"]
    assert [c[1]["i"] for c in b.calls] == [1, 2, 3]


def test_wrapper_default_timeout_none_and_kw_forwarding(monkeypatch):
    seen = []

    def fake(harness, tool, args, timeout=None):
        seen.append((harness, tool, args, timeout))
        return "R"

    monkeypatch.setattr(g, "_lsp_req_core", fake)
    assert g._lsp_req("t", {"a": 1}) == "R"
    assert g._lsp_req("t2", {}, timeout=4) == "R"
    assert g._lsp_req("t3", {}, 8) == "R"
    assert seen[0][0] is g and seen[0][1:] == ("t", {"a": 1}, None)
    assert seen[1][3] == 4 and seen[2][3] == 8


def test_wrapper_real_core_with_patched_harness(monkeypatch):
    b = _Bridge({"result": {"text": '{"k": 2}'}, "ms": 3})
    monkeypatch.setattr(g, "_mcp_bridge", b)
    monkeypatch.setattr(g, "_LSP_DEAD_UNTIL", [0.0])
    assert g._lsp_req("x", {"q": 1}) == (True, {"k": 2}, 3, "")
    assert b.calls[0][0] == "serena.x"
