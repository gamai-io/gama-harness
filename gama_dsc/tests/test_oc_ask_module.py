"""Offline characterization tests for gama_oc_ask.oc_ask and harness wrapper."""
import ast
import os
import sys
import threading
import time
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import gama_oc_ask as mod  # noqa: E402

OID = "ses_abcdefgh12345678"
DEFAULT_CHAIN = [
    {"providerID": "deepseek", "modelID": "deepseek-flash"},
    {"providerID": "gemini", "modelID": "gemini-3.1-flash-lite"},
]


class Resp:
    def __init__(self, j=None, exc=None):
        self._j = j
        self._exc = exc

    def json(self):
        if self._exc:
            raise self._exc
        return self._j


class FakeRequests:
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.calls = []

    def post(self, url, json=None, timeout=None, **kw):
        self.calls.append({"url": url, "json": json, "timeout": timeout, "kw": kw})
        r = self.responses.pop(0) if self.responses else Resp({})
        if isinstance(r, BaseException):
            raise r
        return r


def textj(t):
    return {"parts": [{"type": "text", "text": t}]}


def make_h(responses=None, **over):
    h = types.SimpleNamespace()
    h._OC_ACTIVE = [None]
    h._OC_ACTIVE_BY_SID = {}
    h._OC_ACTIVE_LOCK = threading.Lock()
    h._OC_ACTIVE_SID = [None]
    h._OC_BASE = "http://oc:4096"
    h._OC_SERIAL = threading.Lock()
    h.session_calls = []

    def _oc_session(sid):
        h.session_calls.append(sid)
        return OID

    h._oc_session = _oc_session
    h.emitted = []
    h.emit_gama = lambda m, *a, **k: h.emitted.append(m)
    h.logs = []
    h.log = lambda m, *a: h.logs.append((m,) + a)
    h.os = types.SimpleNamespace(environ=dict())
    h.requests = FakeRequests(responses)
    for k, v in over.items():
        setattr(h, k, v)
    return h


def test_success_shape_and_payload():
    h = make_h([Resp(textj("  hello  "))])
    r = mod.oc_ask(h, 42, "sidA")
    assert r == dict(
        ok=True, say="hello", steps=1, engine="opencode-server",
        model="deepseek/deepseek-flash",
        trajectory=[dict(tool="opencode", args=dict(sid=OID), ok=True)],
    )
    c = h.requests.calls[0]
    assert c["url"] == "http://oc:4096/session/%s/message" % OID
    assert c["json"] == dict(parts=[dict(type="text", text="42")], model=DEFAULT_CHAIN[0])
    assert c["timeout"] == 90
    assert h.session_calls == ["sidA"]
    assert h.emitted == ["🟢 opencode sesija 12345678"]


def test_requests_none_returns_none_without_session():
    h = make_h(requests=None)
    assert mod.oc_ask(h, "x", "s") is None
    assert h.session_calls == []
    assert h.emitted == []


def test_timeout_default_env_and_explicit():
    h = make_h([Resp(textj("a"))])
    h.os.environ["GAMA_OC_TIMEOUT"] = "33"
    mod.oc_ask(h, "x", "s")
    assert h.requests.calls[0]["timeout"] == 33
    h = make_h([Resp(textj("a"))])
    h.os.environ["GAMA_OC_TIMEOUT"] = "33"
    mod.oc_ask(h, "x", "s", timeout=7)
    assert h.requests.calls[0]["timeout"] == 7


def test_explicit_model_no_fallback():
    m = dict(providerID="p", modelID="m")
    h = make_h([Resp(dict(parts=[]))])
    assert mod.oc_ask(h, "x", "s", model=m) is None
    assert len(h.requests.calls) == 1
    assert h.requests.calls[0]["json"]["model"] == m
    h = make_h([Resp(textj("ok"))])
    assert mod.oc_ask(h, "x", "s", model=m)["model"] == "p/m"


def test_fallback_chain_on_empty_then_success():
    h = make_h([Resp(dict(info=dict(error="boom"), parts=[dict(type="tool", text="z")])),
                Resp(textj("second"))])
    r = mod.oc_ask(h, "x", "s")
    assert r["say"] == "second"
    assert r["model"] == "gemini/gemini-3.1-flash-lite"
    assert [c["json"]["model"] for c in h.requests.calls] == DEFAULT_CHAIN
    assert any("deepseek/deepseek-flash bez teksta (boom)" in e[0] for e in h.logs)


def test_empty_without_error_logs_prazno():
    h = make_h([Resp({}), Resp(textj("   "))])
    assert mod.oc_ask(h, "x", "s") is None
    assert len(h.requests.calls) == 2
    assert sum("(prazno)" in e[0] for e in h.logs) == 2


def test_none_json_treated_as_empty():
    h = make_h([Resp(None), Resp(textj("ok"))])
    assert mod.oc_ask(h, "x", "s")["say"] == "ok"


def test_text_parts_concatenated_and_say_cap():
    parts = [dict(type="text", text="ab"), dict(type="x", text="no"),
             dict(type="text", text=None), dict(type="text", text="cd")]
    h = make_h([Resp(dict(parts=parts))])
    assert mod.oc_ask(h, "x", "s")["say"] == "abcd"
    h = make_h([Resp(textj("abcdefgh"))])
    h.os.environ["GAMA_OC_SAY_MAX"] = "3"
    assert mod.oc_ask(h, "x", "s")["say"] == "abc"
    h = make_h([Resp(textj("a" * 20000))])
    assert len(mod.oc_ask(h, "x", "s")["say"]) == 16000


def test_post_exception_falls_to_next_model():
    h = make_h([TimeoutError("timed out"), Resp(textj("ok"))])
    r = mod.oc_ask(h, "x", "s")
    assert r["model"].startswith("gemini/")
    assert any("deepseek-flash greska: timed out" in e[0] for e in h.logs)


def test_bad_json_all_models_return_none():
    h = make_h([Resp(exc=ValueError("bad json")), Resp(exc=ValueError("bad json"))])
    assert mod.oc_ask(h, "x", "s") is None
    assert len(h.requests.calls) == 2
    assert sum("greska: bad json" in e[0] for e in h.logs) == 2


def test_error_message_truncated_to_120():
    h = make_h([RuntimeError("e" * 500), Resp(textj("ok"))])
    mod.oc_ask(h, "x", "s")
    assert h.logs[0][0].endswith("e" * 120)
    assert "e" * 121 not in h.logs[0][0]


def test_non_200_error_body_treated_as_failure():
    body = dict(info=dict(error="HTTP 500"))
    h = make_h([Resp(body), Resp(body)])
    assert mod.oc_ask(h, "x", "s") is None
    assert all("HTTP 500" in e[0] for e in h.logs)


def test_session_error_logged_and_state_clean():
    def bad(sid):
        raise RuntimeError("oc session: nope")

    h = make_h(_oc_session=bad)
    assert mod.oc_ask(h, "x", "s") is None
    assert h.logs == [("oc_ask greska: oc session: nope", "error")]
    assert h.requests.calls == []
    assert h._OC_ACTIVE == [None] and h._OC_ACTIVE_SID == [None]
    assert h._OC_ACTIVE_BY_SID == {}


def test_state_set_during_request_and_cleared_after():
    h = make_h()
    seen = {}

    class R(FakeRequests):
        def post(self, *a, **k):
            seen["active"] = h._OC_ACTIVE[0]
            seen["sid"] = h._OC_ACTIVE_SID[0]
            seen["by"] = dict(h._OC_ACTIVE_BY_SID)
            seen["serial_locked"] = h._OC_SERIAL.locked()
            return Resp(textj("ok"))

    h.requests = R()
    mod.oc_ask(h, "x", "sidZ")
    assert seen == dict(active=OID, sid="sidZ", by=dict(sidZ=OID), serial_locked=True)
    assert h._OC_ACTIVE == [None] and h._OC_ACTIVE_SID == [None]
    assert h._OC_ACTIVE_BY_SID == {}
    assert not h._OC_SERIAL.locked() and not h._OC_ACTIVE_LOCK.locked()


def test_serial_lock_released_after_post_exception():
    h = make_h([RuntimeError("x"), RuntimeError("y")])
    mod.oc_ask(h, "x", "s")
    assert not h._OC_SERIAL.locked()


def test_none_sid_uses_empty_string_key():
    h = make_h()
    seen = {}

    class R(FakeRequests):
        def post(self, *a, **k):
            seen["by"] = dict(h._OC_ACTIVE_BY_SID)
            seen["sid"] = h._OC_ACTIVE_SID[0]
            return Resp(textj("ok"))

    h.requests = R()
    mod.oc_ask(h, "x", None)
    assert seen["by"] == {"": OID} and seen["sid"] == ""
    assert h.session_calls == [None]
    assert h._OC_ACTIVE_BY_SID == {}


def test_cleanup_keeps_replaced_mapping():
    h = make_h()

    class R(FakeRequests):
        def post(self, *a, **k):
            h._OC_ACTIVE_BY_SID["s"] = "ses_replaced"
            return Resp(textj("ok"))

    h.requests = R()
    mod.oc_ask(h, "x", "s")
    assert h._OC_ACTIVE_BY_SID == dict(s="ses_replaced")
    assert h._OC_ACTIVE == [None] and h._OC_ACTIVE_SID == [None]


def test_singleton_not_cleared_when_sid_differs():
    h = make_h()

    class R(FakeRequests):
        def post(self, *a, **k):
            h._OC_ACTIVE_SID[0] = "zzz"
            return Resp(textj("ok"))

    h.requests = R()
    mod.oc_ask(h, "x", "s")
    assert h._OC_ACTIVE_SID == ["zzz"]
    assert h._OC_ACTIVE == [OID]


def test_parallel_distinct_sids_tracked_concurrently():
    h = make_h()
    h._oc_session = lambda sid: "ses_%s_12345678" % sid
    barrier = threading.Barrier(2, timeout=5)
    snap = []

    def emit(m):
        barrier.wait()
        snap.append(dict(h._OC_ACTIVE_BY_SID))

    h.emit_gama = emit
    h.requests = FakeRequests()
    h.requests.responses = [Resp(textj("ok")), Resp(textj("ok"))]
    out = {}

    def run(sid):
        out[sid] = mod.oc_ask(h, "t", sid)

    ts = [threading.Thread(target=run, args=(s,)) for s in ("a", "b")]
    for t in ts:
        t.start()
    for t in ts:
        t.join(10)
    assert out["a"]["trajectory"][0]["args"]["sid"] == "ses_a_12345678"
    assert out["b"]["trajectory"][0]["args"]["sid"] == "ses_b_12345678"
    assert len(snap) == 2
    assert h._OC_ACTIVE_BY_SID == {}


def test_serial_lock_serializes_posts():
    h = make_h()
    state = dict(cur=0, peak=0)
    lk = threading.Lock()

    class R(FakeRequests):
        def post(self, *a, **k):
            with lk:
                state["cur"] += 1
                state["peak"] = max(state["peak"], state["cur"])
            time.sleep(0.05)
            with lk:
                state["cur"] -= 1
            return Resp(textj("ok"))

    h.requests = R()
    ts = [threading.Thread(target=mod.oc_ask, args=(h, "t", s)) for s in "abc"]
    for t in ts:
        t.start()
    for t in ts:
        t.join(10)
    assert state["peak"] == 1


def test_lock_failure_is_swallowed():
    class BadLock:
        def __enter__(self):
            raise RuntimeError("lock")

        def __exit__(self, *a):
            return False

    h = make_h(_OC_ACTIVE_LOCK=BadLock(), requests=FakeRequests([Resp(textj("ok"))]))
    r = mod.oc_ask(h, "x", "s")
    assert r["ok"] is True
    # finally-block lock failure is swallowed before singleton reset
    assert h._OC_ACTIVE == [OID]


def test_emit_failure_returns_none_with_error_log():
    def bad(m):
        raise RuntimeError("emit down")

    h = make_h(emit_gama=bad)
    assert mod.oc_ask(h, "x", "s") is None
    assert h.logs == [("oc_ask greska: emit down", "error")]


def test_text_stringified():
    h = make_h([Resp(textj("ok"))])
    mod.oc_ask(h, dict(a=1), "s")
    assert h.requests.calls[0]["json"]["parts"][0]["text"] == str(dict(a=1))


def _load_wrapper():
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    for n in ast.parse(src).body:
        if isinstance(n, ast.FunctionDef) and n.name == "_oc_ask":
            return ast.get_source_segment(src, n)
    pytest.fail("_oc_ask wrapper missing")


def test_harness_wrapper_forwards_defaults_and_keywords():
    code = _load_wrapper()
    calls = []

    def core(harness, text, sid, timeout=None, model=None):
        calls.append((harness, text, sid, timeout, model))
        return "R"

    fake = types.ModuleType("fake_harness_mod")
    sys.modules["fake_harness_mod"] = fake
    ns = dict(sys=sys, _oc_ask_core=core, __name__="fake_harness_mod")
    try:
        exec(code, ns)
        assert ns["_oc_ask"]("t", "s") == "R"
        assert calls[-1] == (fake, "t", "s", None, None)
        ns["_oc_ask"]("t", "s", timeout=5, model=dict(m=1))
        assert calls[-1] == (fake, "t", "s", 5, dict(m=1))
        ns["_oc_ask"]("t", "s", 6, dict(x=2))
        assert calls[-1][3:] == (6, dict(x=2))
    finally:
        sys.modules.pop("fake_harness_mod", None)


def test_harness_imports_core():
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    assert "from gama_oc_ask import oc_ask as _oc_ask_core" in src
