"""Offline characterization tests for gama_fast_code_sister.fast_code_sister and harness wrapper g._fast_code_sister."""
import os as _os
import threading as _threading
import time as _time
import types

import pytest

import gama_fast_code_sister as fcs
import gama_harness as g


def _ns(litellm=None, stream=None, sister=None, **kw):
    logs, events, calls = [], [], {"litellm": [], "stream": [], "sister": []}
    emit_raises = kw.pop("emit_raises", False)

    def _litellm_code(p, **k):
        calls["litellm"].append((p, k))
        if isinstance(litellm, Exception):
            raise litellm
        if callable(litellm):
            return litellm(p, **k)
        return litellm if litellm is not None else {"ok": False, "err": "none"}

    def _llm(msgs, **k):
        calls["stream"].append((msgs, k))
        if isinstance(stream, Exception):
            raise stream
        if callable(stream):
            return stream(msgs, **k)
        return stream if stream is not None else {"message": {"content": ""}}

    def _sister(p, **k):
        calls["sister"].append((p, k))
        if isinstance(sister, Exception):
            raise sister
        return sister(p, **k) if callable(sister) else sister

    def _emit(e):
        if emit_raises:
            raise RuntimeError("emit")
        events.append(e)

    def _log(m, *a):
        logs.append((m,) + a)

    ns = types.SimpleNamespace(
        _litellm_code=_litellm_code,
        _strip_code_fence=kw.pop("strip", lambda s: s.strip()),
        emit_event=_emit,
        llm_chat_stream=_llm,
        log=_log,
        os=_os,
        sister_agent=_sister,
        threading=_threading,
        time=_time,
    )
    assert not kw
    ns.logs, ns.events, ns.calls = logs, events, calls
    return ns


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("GAMA_FAST_CODE_TIMEOUT", raising=False)
    monkeypatch.setenv("GAMA_FAST_CODE_FALLBACK_TIMEOUT", "60")


# ---------- empty input ----------
@pytest.mark.parametrize("t", [None, "", "   \n"])
def test_empty_text_returns_none_without_calls(t):
    ns = _ns()
    assert fcs.fast_code_sister(ns, t) is None
    assert not any(ns.calls.values())


# ---------- litellm success ----------
def test_litellm_success_shape_and_event():
    ns = _ns(litellm={"ok": True, "code": "print(1)", "model": "ds", "ms": 7})
    r = fcs.fast_code_sister(ns, "  napisi kod  ")
    assert r["ok"] is True and r["say"] == "print(1)"
    assert r["engine"] == r["provider"] == "litellm:ds"
    assert r["fastpath"] == "fast_code" and r["steps"] == 0 and r["trajectory"] == []
    assert r["litellm_ms"] == 7 and isinstance(r["total_ms"], int)
    assert ns.events == [{"type": "gama_text", "text": "print(1)"}]
    assert ns.calls["litellm"][0][0] == "napisi kod"
    assert not ns.calls["stream"] and not ns.calls["sister"]


def test_litellm_default_model_and_truncation():
    ns = _ns(litellm={"ok": True, "code": "x" * 7000})
    r = fcs.fast_code_sister(ns, "t")
    assert len(r["say"]) == 6000 and r["engine"] == "litellm:deepseek"
    assert r["litellm_ms"] is None


def test_litellm_success_survives_emit_failure():
    ns = _ns(litellm={"ok": True, "code": "c"}, emit_raises=True)
    assert fcs.fast_code_sister(ns, "t")["say"] == "c"


def test_budget_precheck_returned_as_is():
    d = {"budget_precheck": True, "ok": False}
    ns = _ns(litellm=d)
    assert fcs.fast_code_sister(ns, "t") is d
    assert not ns.calls["stream"] and not ns.calls["sister"]


# ---------- timeout ----------
def test_timeout_default_12():
    ns = _ns(litellm={"ok": True, "code": "c"})
    fcs.fast_code_sister(ns, "t")
    assert ns.calls["litellm"][0][1] == {"timeout": 12.0}


def test_timeout_env(monkeypatch):
    monkeypatch.setenv("GAMA_FAST_CODE_TIMEOUT", "3.5")
    ns = _ns(litellm={"ok": True, "code": "c"})
    fcs.fast_code_sister(ns, "t")
    assert ns.calls["litellm"][0][1]["timeout"] == 3.5


def test_timeout_param_is_ignored():
    ns = _ns(litellm={"ok": True, "code": "c"})
    fcs.fast_code_sister(ns, "t", timeout=99)
    assert ns.calls["litellm"][0][1]["timeout"] == 12.0


def test_bad_timeout_env_is_caught_as_litellm_failure(monkeypatch):
    monkeypatch.setenv("GAMA_FAST_CODE_TIMEOUT", "abc")
    ns = _ns(litellm={"ok": True, "code": "c"}, stream={"message": {"content": "fb"}})
    r = fcs.fast_code_sister(ns, "t")
    assert not ns.calls["litellm"]  # float() raised before the call
    assert r["provider"] == "llm" and r["say"] == "fb"


# ---------- llm_chat_stream fallback ----------
def test_litellm_failure_falls_to_llm_stream():
    ns = _ns(litellm={"ok": False, "err": "boom"},
             stream={"message": {"content": " ```x``` "}, "via": "qwen"})
    r = fcs.fast_code_sister(ns, "t")
    assert r["engine"] == "llm:qwen" and r["provider"] == "llm"
    assert r["say"] == "```x```" and r["fastpath"] == "fast_code"
    assert r["steps"] == 0 and r["trajectory"] == [] and "litellm_ms" not in r
    msgs, k = ns.calls["stream"][0]
    assert msgs[0]["role"] == "system" and msgs[1] == {"role": "user", "content": "t"}
    assert k["timeout"] == 25
    assert any("FAST_CODE_LITELLM_V1 fallback=qwen err=boom" in lg[0] for lg in ns.logs)


def test_llm_stream_default_via_and_truncation():
    ns = _ns(litellm=RuntimeError("x" * 500), stream={"message": {"content": "y" * 7000}})
    r = fcs.fast_code_sister(ns, "t")
    assert r["engine"] == "llm:deepseek" and len(r["say"]) == 6000
    # exception message truncated to 160 chars, logged at 140
    assert ("err=" + "x" * 140 + " ms=") in ns.logs[0][0]


def test_llm_stream_callbacks_emit_events():
    def stream(msgs, on_content=None, on_reason=None, **k):
        on_content("a")
        on_reason("b")
        return {"message": {"content": "done"}}

    ns = _ns(litellm={"ok": False}, stream=stream)
    fcs.fast_code_sister(ns, "t")
    assert ns.events == [{"type": "gama_text", "text": "a"}, {"type": "gama_reason", "text": "b"}]


def test_litellm_ok_without_code_falls_through():
    ns = _ns(litellm={"ok": True, "code": ""}, stream={"message": {"content": "q"}})
    assert fcs.fast_code_sister(ns, "t")["provider"] == "llm"


def test_litellm_non_dict_result_falls_through():
    ns = _ns(litellm="garbage", stream={"message": {"content": "q"}})
    assert fcs.fast_code_sister(ns, "t")["say"] == "q"


def test_llm_stream_empty_after_strip_goes_to_sister():
    ns = _ns(litellm={"ok": False}, stream={"message": {"content": "  "}},
             sister={"ok": True, "out": "s"})
    assert fcs.fast_code_sister(ns, "t")["provider"] == "sister:qwen"


def test_llm_stream_exception_goes_to_sister():
    ns = _ns(litellm={"ok": False}, stream=ValueError("no"), sister={"ok": True, "out": "s"})
    assert fcs.fast_code_sister(ns, "t")["engine"] == "sister:qwen"


def test_llm_stream_missing_message_goes_to_sister():
    ns = _ns(litellm={"ok": False}, stream={"message": None}, sister={"ok": True, "out": "s"})
    assert fcs.fast_code_sister(ns, "t")["say"] == "s"


# ---------- sister fallback ----------
@pytest.mark.parametrize("prefer,exp", [("qwen", "qwen"), ("opencode", "opencode"),
                                        ("claude", "claude"), ("other", "other"),
                                        ("", "qwen"), (None, "qwen")])
def test_sister_prefer_values(prefer, exp):
    ns = _ns(litellm={"ok": False, "err": "E"}, sister={"ok": True, "out": " code ", "tried": ["a"]})
    r = fcs.fast_code_sister(ns, "t", prefer=prefer)
    assert ns.calls["sister"][0] == ("t", {"prefer": exp, "kind": "kod"})
    assert r["say"] == "code" and r["sister_tried"] == ["a"] and r["litellm_err"] == "E"
    assert r["provider"] == r["engine"]
    # engine uses the raw prefer when sister reports none
    assert r["engine"] == "sister:%s" % prefer


def test_sister_engine_from_result_and_truncation():
    ns = _ns(litellm={"ok": False}, sister={"ok": True, "out": "z" * 7000, "engine": "oc"})
    r = fcs.fast_code_sister(ns, "t")
    assert r["engine"] == "sister:oc" and len(r["say"]) == 6000
    assert r["litellm_err"] == "" and r["sister_tried"] is None
    assert r["steps"] == 0 and r["trajectory"] == [] and r["fastpath"] == "fast_code"


@pytest.mark.parametrize("res", [None, "str", {"ok": False, "out": "x"}, {"ok": True, "out": ""},
                                 {"ok": True, "out": "  "}, {"ok": True}])
def test_sister_unusable_results_return_none(res):
    ns = _ns(litellm={"ok": False}, sister=res)
    assert fcs.fast_code_sister(ns, "t") is None


def test_sister_exception_returns_none():
    ns = _ns(litellm={"ok": False}, sister=RuntimeError("down"))
    assert fcs.fast_code_sister(ns, "t") is None


def test_fallback_timeout_below_60_skips_sister(monkeypatch):
    monkeypatch.setenv("GAMA_FAST_CODE_FALLBACK_TIMEOUT", "20")
    ns = _ns(litellm={"ok": False}, sister={"ok": True, "out": "s"})
    assert fcs.fast_code_sister(ns, "t") is None
    assert not ns.calls["sister"]
    assert any("ORPHAN_SISTER_V1: preskocena" in lg[0] and lg[1:] == ("warn",) for lg in ns.logs)


def test_fallback_timeout_default_20_skips_sister(monkeypatch):
    monkeypatch.delenv("GAMA_FAST_CODE_FALLBACK_TIMEOUT")
    ns = _ns(litellm={"ok": False}, sister={"ok": True, "out": "s"})
    assert fcs.fast_code_sister(ns, "t") is None and not ns.calls["sister"]


@pytest.mark.parametrize("val", ["", "zzz"])
def test_fallback_timeout_empty_or_invalid_defaults_20(monkeypatch, val):
    monkeypatch.setenv("GAMA_FAST_CODE_FALLBACK_TIMEOUT", val)
    ns = _ns(litellm={"ok": False}, sister={"ok": True, "out": "s"})
    assert fcs.fast_code_sister(ns, "t") is None and not ns.calls["sister"]


def test_sister_still_running_is_orphaned():
    class FakeThread:
        def __init__(self, target=None, daemon=None):
            self.target = target

        def start(self):
            pass

        def join(self, t=None):
            pass

        def is_alive(self):
            return True

    ns = _ns(litellm={"ok": False}, sister={"ok": True, "out": "s"})
    ns.threading = types.SimpleNamespace(Thread=FakeThread)
    assert fcs.fast_code_sister(ns, "t") is None
    assert any("jos radi poslije 60s" in lg[0] and lg[1:] == ("warn",) for lg in ns.logs)


def test_sister_thread_is_daemon_and_joined_with_timeout(monkeypatch):
    monkeypatch.setenv("GAMA_FAST_CODE_FALLBACK_TIMEOUT", "75")
    seen = {}

    class FakeThread(_threading.Thread):
        def __init__(self, target=None, daemon=None):
            seen["daemon"] = daemon
            super().__init__(target=target, daemon=daemon)

        def join(self, t=None):
            seen["join"] = t
            super().join(t)

    ns = _ns(litellm={"ok": False}, sister={"ok": True, "out": "s"})
    ns.threading = types.SimpleNamespace(Thread=FakeThread)
    assert fcs.fast_code_sister(ns, "t")["say"] == "s"
    assert seen == {"daemon": True, "join": 75.0}


def test_log_failure_is_swallowed():
    ns = _ns(litellm={"ok": False}, stream={"message": {"content": "q"}})

    def bad_log(*a):
        raise RuntimeError("log")

    ns.log = bad_log
    assert fcs.fast_code_sister(ns, "t")["say"] == "q"


def test_strip_code_fence_used_on_stream_output():
    seen = []

    def strip(s):
        seen.append(s)
        return "stripped"

    ns = _ns(litellm={"ok": False}, stream={"message": {"content": "raw"}}, strip=strip)
    assert fcs.fast_code_sister(ns, "t")["say"] == "stripped" and seen == ["raw"]


# ---------- harness wrapper ----------
def test_wrapper_defaults_and_live_harness(monkeypatch):
    seen = {}

    def core(h, text, prefer=None, timeout=None):
        seen.update(h=h, text=text, prefer=prefer, timeout=timeout)
        return {"core": 1}

    monkeypatch.setattr(g, "_fast_code_sister_core", core)
    assert g._fast_code_sister("hi") == {"core": 1}
    assert seen == {"h": g, "text": "hi", "prefer": "qwen", "timeout": 12}


def test_wrapper_forwards_keywords(monkeypatch):
    seen = {}

    def core(h, text, prefer=None, timeout=None):
        seen.update(p=prefer, t=timeout)
        return "x"

    monkeypatch.setattr(g, "_fast_code_sister_core", core)
    assert g._fast_code_sister("hi", prefer="claude", timeout=5) == "x"
    assert seen == {"p": "claude", "t": 5}


def test_wrapper_empty_text_real_core():
    assert g._fast_code_sister("") is None
