"""Offline characterization tests for gama_try_fast_explain.try_fast_explain and the harness wrapper."""
import os as _os
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_explain import try_fast_explain  # noqa: E402

Q = "Kako radi TCP handshake"


class CV:
    def __init__(self, v=""):
        self.v = v

    def get(self):
        return self.v


class Env:
    def __init__(self):
        self.logs = []
        self.events = []
        self.stream_calls = []
        self.chat_calls = []
        self.ms_calls = []
        self.hist_calls = []
        self.gloss_calls = []
        self.off = False
        self.ms_reply = None
        self.ms_exc = None
        self.hist = []
        self.hist_exc = None
        self.glossary = ""
        self.stream_reply = {"message": {"content": "odgovor"}}
        self.stream_exc = None
        self.stream_emit = None  # text pushed via on_content
        self.chat_reply = {"message": {"content": "chat odgovor"}}
        self.chat_exc = None
        self.emit_exc = None
        self.sid_var = ""


def make_h(env=None, **over):
    env = env or Env()

    def emit_event(ev):
        if env.emit_exc:
            raise env.emit_exc
        env.events.append(ev)

    def llm_chat_stream(msgs, **kw):
        env.stream_calls.append((msgs, kw))
        if env.stream_emit is not None and kw.get("on_content"):
            kw["on_content"](env.stream_emit)
        if env.stream_exc:
            raise env.stream_exc
        return env.stream_reply

    def llm_chat(msgs, **kw):
        env.chat_calls.append((msgs, kw))
        if env.chat_exc:
            raise env.chat_exc
        return env.chat_reply

    def ms_recall(t, sid=""):
        env.ms_calls.append((t, sid))
        if env.ms_exc:
            raise env.ms_exc
        return env.ms_reply

    def hist_for_model(sid, keep=None, max_chars=0):
        env.hist_calls.append((sid, keep, max_chars))
        if env.hist_exc:
            raise env.hist_exc
        return list(env.hist)

    def glossary_for(t):
        env.gloss_calls.append(t)
        return env.glossary

    ns = dict(
        _CUR_SID_V=CV(env.sid_var),
        _fastpath_off=lambda: env.off,
        _glossary_for=glossary_for,
        _hist_for_model=hist_for_model,
        _ms_recall_answer=ms_recall,
        _re=re,
        _sane_model=lambda m: "sane:" + m,
        _truncate=lambda s, n=100: s[:n],
        emit_event=emit_event,
        llm_chat=llm_chat,
        llm_chat_stream=llm_chat_stream,
        log=lambda m: env.logs.append(m),
        os=_os,
    )
    ns.update(over)
    return types.SimpleNamespace(**ns), env


@pytest.fixture(autouse=True)
def _no_model_env(monkeypatch):
    monkeypatch.delenv("GAMA_EXPLAIN_MODEL", raising=False)


def run(text=Q, sid=None, **over):
    h, env = make_h(**over)
    return try_fast_explain(h, text, sid=sid), env


# ---------- gates ----------

def test_fastpath_off_returns_none():
    h, env = make_h()
    env.off = True
    assert try_fast_explain(h, Q) is None
    assert not env.stream_calls and not env.chat_calls


@pytest.mark.parametrize("text", [None, "", "   ", "kako", "x" * 5])
def test_too_short_or_empty(text):
    r, env = run(text)
    assert r is None and not env.stream_calls


def test_too_long():
    r, env = run("Kako " + "a" * 300)
    assert r is None and not env.stream_calls


def test_length_boundaries():
    r, _ = run("Kako x")  # 6 chars
    assert r is not None
    r, _ = run("Kako " + "a" * 295)  # 300 chars
    assert r is not None
    r, _ = run("Kako " + "a" * 296)  # 301 chars
    assert r is None


@pytest.mark.parametrize("text", [
    "kako radi ranije spomenuti servis",
    "Kako se zovem ja",
    "Objasni sta si rekao si maloprije",
    "Kako je bio sastanak",
    "Objasni moj problem",
    "Kako radi taj sistem",
    "Sta je onaj protokol",
    "Kako su dogovorili cijenu",
])
def test_context_reference_returns_none(text):
    r, env = run(text)
    assert r is None and not env.stream_calls and not env.ms_calls


@pytest.mark.parametrize("text", [
    "Zdravo kako si danas",
    "Pokreni kako radi nesto",
    "Hvala puno na svemu",
    "Reci mi nesto o TCP",
])
def test_no_explain_prefix_returns_none(text):
    r, env = run(text)
    assert r is None and not env.stream_calls


@pytest.mark.parametrize("prefix", [
    "kako", "zasto", "zašto", "objasni", "objasnji", "objašnji",
    "sta je", "šta je", "kakav", "kakva", "koji je",
])
def test_prefixes_accepted(prefix):
    r, env = run(prefix + " TCP handshake")
    assert r is not None and r["engine"] == "explain"


def test_prefix_case_insensitive():
    r, _ = run("KAKO RADI TCP")
    assert r is not None


@pytest.mark.parametrize("text", [
    "Objasni kako radi fajl sistem",
    "Kako popraviti ovo, popravi",
    "Objasni sta radi .py skripta",
    "Kako radi /etc/passwd",
    "Kako ide cijena artikla",
    "Kako radi web_search alat",
    "Objasni sql upit",
    "Kako koristi neki alat",
    "Kako radi memorija",
    "Kako napraviti kupac",
])
def test_tool_keywords_block(text):
    r, env = run(text)
    assert r is None and not env.stream_calls


def test_url_stripped_before_tool_check():
    r, _ = run("Objasni PACELC izvor https://cs.umd.edu/~abadi/papers/abadi-pacelc.pdf")
    assert r is not None


def test_bare_domain_path_stripped():
    r, _ = run("Objasni PACELC izvor cs.umd.edu/~abadi/papers/abadi-pacelc.pdf")
    assert r is not None


def test_multi_question_without_general_returns_none():
    r, env = run("Kako radi TCP? Kako radi UDP?")
    assert r is None and not env.stream_calls


def test_multi_question_numbered_without_general_none():
    r, _ = run("Opisi 1) TCP 2) UDP")
    assert r is None


def test_general_multi_question_passes():
    r, env = run("Koji je glavni grad Francuske? Koji je glavni grad Italije?")
    assert r is not None and r["fastpath"] == "explain"


def test_general_with_commas_becomes_multi_and_bypasses_prefix():
    r, _ = run("Glavni grad Hrvatske, Srbije, Slovenije")
    assert r is not None


def test_general_with_one_qmark_no_prefix_passes():
    r, _ = run("Glavni grad Hrvatske?")
    assert r is not None


def test_general_without_commas_or_qmark_needs_prefix():
    r, _ = run("Glavni grad Hrvatske")
    assert r is None


def test_general_with_prefix_and_not_multi_passes():
    r, _ = run("Objasni definiciju entropije")
    assert r is not None


# ---------- MS recall ----------

def test_ms_recall_short_circuits():
    h, env = make_h()
    env.ms_reply = {"ok": True, "say": "iz memorije"}
    r = try_fast_explain(h, Q, sid="s1")
    assert r == {"ok": True, "say": "iz memorije"}
    assert env.ms_calls == [(Q, "s1")]
    assert env.logs and env.logs[0].startswith("EXPLAIN_MS_RECALL_V1: ")
    assert not env.stream_calls and not env.chat_calls


def test_ms_recall_log_truncates():
    h, env = make_h()
    env.ms_reply = "x"
    t = "Kako " + "a" * 200
    try_fast_explain(h, t)
    assert env.logs[0] == "EXPLAIN_MS_RECALL_V1: " + t[:60]


def test_ms_recall_sid_from_contextvar():
    h, env = make_h()
    h._CUR_SID_V = CV("ctx-sid")
    try_fast_explain(h, Q)
    assert env.ms_calls == [(Q, "ctx-sid")]


def test_ms_recall_sid_explicit_empty_string_kept():
    h, env = make_h()
    h._CUR_SID_V = CV("ctx-sid")
    try_fast_explain(h, Q, sid="")
    assert env.ms_calls == [(Q, "")]


def test_ms_recall_exception_ignored():
    h, env = make_h()
    env.ms_exc = RuntimeError("boom")
    r = try_fast_explain(h, Q)
    assert r["say"] == "odgovor"


def test_ms_recall_falsy_continues():
    h, env = make_h()
    env.ms_reply = ""
    assert try_fast_explain(h, Q)["engine"] == "explain"


def test_ms_recall_gets_stripped_text():
    h, env = make_h()
    try_fast_explain(h, "   " + Q + "  ")
    assert env.ms_calls[0][0] == Q


def test_ms_recall_sid_none_and_empty_ctx():
    h, env = make_h()
    try_fast_explain(h, Q)
    assert env.ms_calls == [(Q, "")]


# ---------- prompt building ----------

def test_system_prompt_and_user_message_no_history():
    r, env = run()
    msgs, kw = env.stream_calls[0]
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"] == ("Odgovori direktno i kratko, bez alata i bez najave koraka. "
                                  "Ako ne znas, reci 'ne znam'.")
    assert msgs[-1] == {"role": "user", "content": Q}
    assert len(msgs) == 2
    assert env.hist_calls == []  # no sid -> no history lookup


def test_glossary_appended_to_system():
    h, env = make_h()
    env.glossary = " [GLOSAR: TCP=...]"
    try_fast_explain(h, Q)
    assert env.gloss_calls == [Q]
    assert env.stream_calls[0][0][0]["content"].endswith(" [GLOSAR: TCP=...]")


def test_history_injected_with_explicit_sid():
    h, env = make_h()
    env.hist = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]
    try_fast_explain(h, Q, sid="S9")
    assert env.hist_calls == [("S9", None, 4000)]
    msgs = env.stream_calls[0][0]
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert msgs[-1]["content"] == Q


def test_history_injected_from_contextvar():
    h, env = make_h()
    h._CUR_SID_V = CV(123)
    env.hist = [{"role": "user", "content": "a"}]
    try_fast_explain(h, Q)
    assert env.hist_calls == [("123", None, 4000)]
    assert len(env.stream_calls[0][0]) == 3


def test_history_empty_not_added():
    h, env = make_h()
    env.hist = []
    try_fast_explain(h, Q, sid="S")
    assert len(env.stream_calls[0][0]) == 2


def test_history_exception_ignored():
    h, env = make_h()
    env.hist_exc = RuntimeError("x")
    r = try_fast_explain(h, Q, sid="S")
    assert r["say"] == "odgovor"
    assert len(env.stream_calls[0][0]) == 2


def test_history_skipped_for_empty_sid():
    h, env = make_h()
    try_fast_explain(h, Q, sid="")
    assert env.hist_calls == []


def test_glossary_exception_returns_none():
    h, env = make_h()

    def bad(t):
        raise RuntimeError("g")
    h._glossary_for = bad
    assert try_fast_explain(h, Q) is None
    assert not env.stream_calls


# ---------- model / LLM calls ----------

def test_default_model_and_stream_kwargs():
    r, env = run()
    msgs, kw = env.stream_calls[0]
    assert kw["tools"] is None and kw["timeout"] == 45 and kw["temperature"] == 0.3
    assert kw["model"] == "sane:deepseek/deepseek-flash"
    assert callable(kw["on_content"]) and callable(kw["on_reason"])
    assert env.chat_calls == []


def test_model_from_env(monkeypatch):
    monkeypatch.setenv("GAMA_EXPLAIN_MODEL", "foo/bar")
    r, env = run()
    assert env.stream_calls[0][1]["model"] == "sane:foo/bar"


def test_model_env_empty_falls_back(monkeypatch):
    monkeypatch.setenv("GAMA_EXPLAIN_MODEL", "")
    r, env = run()
    assert env.stream_calls[0][1]["model"] == "sane:deepseek/deepseek-flash"


def test_on_reason_emits_event():
    h, env = make_h()
    try_fast_explain(h, Q)
    env.stream_calls[0][1]["on_reason"]("why")
    assert env.events == [{"type": "gama_reason", "text": "why"}]


def test_on_content_emits_event():
    h, env = make_h()
    env.stream_emit = "chunk"
    try_fast_explain(h, Q)
    assert {"type": "gama_text", "text": "chunk"} in env.events


def test_on_content_emit_error_swallowed():
    h, env = make_h()
    env.stream_emit = "chunk"
    env.emit_exc = RuntimeError("emit")
    r = try_fast_explain(h, Q)
    assert r["say"] == "odgovor"


def test_stream_success_result_shape():
    r, env = run()
    assert r == {"ok": True, "say": "odgovor", "steps": 1, "engine": "explain", "fastpath": "explain",
                 "trajectory": [{"tool": "llm_explain", "ok": True}]}
    assert env.events == []
    assert env.chat_calls == []


def test_say_is_stripped():
    h, env = make_h()
    env.stream_reply = {"message": {"content": "  hej \n"}}
    assert try_fast_explain(h, Q)["say"] == "hej"


def test_non_string_content_coerced():
    h, env = make_h()
    env.stream_reply = {"message": {"content": 42}}
    assert try_fast_explain(h, Q)["say"] == "42"


def test_stream_error_falls_back_to_chat():
    h, env = make_h()
    env.stream_exc = RuntimeError("stream down")
    r = try_fast_explain(h, Q)
    assert r["say"] == "chat odgovor"
    assert len(env.chat_calls) == 1
    msgs, kw = env.chat_calls[0]
    assert kw == {"tools": None, "timeout": 45, "temperature": 0.3, "model": "sane:deepseek/deepseek-flash"}
    assert msgs[-1] == {"role": "user", "content": Q}


def test_stream_and_chat_error_returns_none():
    h, env = make_h()
    env.stream_exc = RuntimeError("s")
    env.chat_exc = RuntimeError("c")
    assert try_fast_explain(h, Q) is None


def test_chat_fallback_with_env_model(monkeypatch):
    monkeypatch.setenv("GAMA_EXPLAIN_MODEL", "m/x")
    h, env = make_h()
    env.stream_exc = RuntimeError("s")
    try_fast_explain(h, Q)
    assert env.chat_calls[0][1]["model"] == "sane:m/x"


@pytest.mark.parametrize("reply", [
    None, {}, {"message": None}, {"message": {}}, {"message": {"content": None}},
    {"message": {"content": ""}}, {"message": {"content": "  \n "}},
])
def test_empty_reply_returns_none(reply):
    h, env = make_h()
    env.stream_reply = reply
    assert try_fast_explain(h, Q) is None
    assert env.events == []  # nothing streamed -> no reset


def test_empty_reply_after_streaming_emits_reset():
    h, env = make_h()
    env.stream_emit = "partial"
    env.stream_reply = {"message": {"content": ""}}
    assert try_fast_explain(h, Q) is None
    assert env.events[-1] == {"type": "gama_reset"}
    assert env.events[0] == {"type": "gama_text", "text": "partial"}


def test_empty_reply_reset_emit_error_swallowed():
    h, env = make_h()
    env.stream_emit = "partial"
    env.stream_reply = None
    env.emit_exc = RuntimeError("e")
    assert try_fast_explain(h, Q) is None


def test_stream_partial_then_error_then_chat_success_no_reset():
    h, env = make_h()
    env.stream_emit = "part"
    env.stream_exc = RuntimeError("s")
    r = try_fast_explain(h, Q)
    assert r["say"] == "chat odgovor"
    assert {"type": "gama_reset"} not in env.events


def test_chat_fallback_empty_returns_none():
    h, env = make_h()
    env.stream_exc = RuntimeError("s")
    env.chat_reply = {"message": {"content": ""}}
    assert try_fast_explain(h, Q) is None


def test_chat_fallback_empty_after_partial_stream_resets():
    h, env = make_h()
    env.stream_emit = "part"
    env.stream_exc = RuntimeError("s")
    env.chat_reply = None
    assert try_fast_explain(h, Q) is None
    assert env.events[-1] == {"type": "gama_reset"}


def test_missing_dependency_raises_before_try():
    h, env = make_h()
    del h.llm_chat
    with pytest.raises(AttributeError):
        try_fast_explain(h, Q)


def test_truncate_not_called_when_no_ms_hit():
    calls = []
    h, env = make_h(_truncate=lambda s, n=0: calls.append(s) or s)
    try_fast_explain(h, Q)
    assert calls == []


def test_truncate_called_with_60_on_ms_hit():
    seen = []
    h, env = make_h(_truncate=lambda s, n=0: seen.append((s, n)) or s)
    env.ms_reply = "hit"
    try_fast_explain(h, Q)
    assert seen == [(Q, 60)]


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_explain import try_fast_explain as try_fast_explain_core" in src
    assert ("def try_fast_explain(text, sid=None):\n"
            "    return try_fast_explain_core(sys.modules[__name__], text, sid=sid)") in src


def _wrapper_module(env):
    h, _ = make_h(env)
    mod = types.ModuleType("fake_harness_explain")
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_explain_core = try_fast_explain
    exec("def try_fast_explain(text, sid=None):\n"
         "    return try_fast_explain_core(sys.modules[__name__], text, sid=sid)\n", mod.__dict__)
    sys.modules[mod.__name__] = mod
    return mod


def test_wrapper_default_and_keyword_sid():
    env = Env()
    mod = _wrapper_module(env)
    try:
        r = mod.try_fast_explain(Q)
        assert r["fastpath"] == "explain"
        assert env.ms_calls[-1] == (Q, "")
        mod.try_fast_explain(Q, sid="abc")
        assert env.ms_calls[-1] == (Q, "abc")
        assert env.hist_calls[-1][0] == "abc"
        mod.try_fast_explain(Q, "pos")
        assert env.ms_calls[-1] == (Q, "pos")
        assert mod.try_fast_explain("zdravo svijete") is None
        mod._fastpath_off = lambda: True
        assert mod.try_fast_explain(Q) is None
    finally:
        sys.modules.pop(mod.__name__, None)
