"""Batch 141 group B: extracted functions -> gama_core packages (fake harness, no network/DB/mail)."""
import ast
import contextvars
import importlib
import inspect
import json as _json
import os
import re
import sys
import threading
import types
from collections import deque
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = ROOT / "gama_harness.py"

SPECS = [
    ("_is_ref_question", "gama_core.text.is_ref_question"),
    ("_lang_of_text", "gama_core.text.lang_of_text"),
    ("_nt4_json_load", "gama_core.tools.nt4_json_load"),
    ("_nt5_docx_template", "gama_core.tools.nt5_docx_template"),
    ("_nt6_ev_view", "gama_core.tools.nt6_ev_view"),
    ("_nt6_pdf_str", "gama_core.tools.nt6_pdf_str"),
    ("_orchestrate_intent", "gama_core.agent.orchestrate_intent"),
    ("_owner_token_ok", "gama_core.security.owner_token_ok"),
    ("_p2_load_tools_schema", "gama_core.agent.p2_load_tools_schema"),
    ("_plan_current", "gama_core.agent.plan_current"),
    ("_plugin_hot_reload_interval", "gama_core.plugins.plugin_hot_reload_interval"),
    ("_ponuda_context_req", "gama_core.business.ponuda_context_req"),
    ("_ponuda_hist_key", "gama_core.business.ponuda_hist_key"),
    ("_ponuda_words", "gama_core.business.ponuda_words"),
    ("_push_notify_async", "gama_core.integrations.push_notify_async"),
    ("_req_fallback_set", "gama_core.llm.req_fallback_set"),
    ("_sane_model", "gama_core.llm.sane_model"),
    ("_sc_load_facts", "gama_core.sessions.sc_load_facts"),
    ("_sc_rows", "gama_core.sessions.sc_rows"),
    ("_sess_deque", "gama_core.sessions.sess_deque"),
    ("_sid_last_dir_get", "gama_core.sessions.sid_last_dir_get"),
    ("_sid_worktree_meta", "gama_core.sessions.sid_worktree_meta"),
    ("_sse_seq_assign", "gama_core.runtime.sse_seq_assign"),
    ("_start_hang_watchdog", "gama_core.runtime.start_hang_watchdog"),
    ("_stop_file", "gama_core.runtime.stop_file"),
    ("_stream_register", "gama_core.runtime.stream_register"),
    ("_tail_ensure", "gama_core.sessions.tail_ensure"),
    ("_titles_list", "gama_core.sessions.titles_list"),
    ("_tool_limit_n", "gama_core.tools.tool_limit_n"),
    ("_tool_search_core_schema", "gama_core.tools.tool_search_core_schema"),
]

# functions that read no harness attribute -> no eager AttributeError
NO_EAGER_ATTR = {"_nt6_pdf_str", "_p2_load_tools_schema", "_ponuda_hist_key",
                 "_sc_rows", "_titles_list", "_tool_search_core_schema"}

_SRC = HARNESS_SRC.read_text(encoding="utf-8")
_TREE = ast.parse(_SRC)


def _wrapper_def(name):
    for n in _TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    return None


def _core(name, mod):
    return getattr(importlib.import_module(mod), name)


def C(name):
    return _core(name, dict(SPECS)[name])


def H(**kw):
    return types.SimpleNamespace(**kw)


# ---------- import / wrapper forwarding ----------

def test_spec_count():
    assert len(SPECS) == 30


@pytest.mark.parametrize("name,mod", SPECS)
def test_package_function_importable_and_takes_harness(name, mod):
    assert list(inspect.signature(_core(name, mod)).parameters)[0] == "harness"


ALIAS_OVERRIDES = {"_nt5_docx_template": "_nt5_docx_template_wrapped"}


@pytest.mark.parametrize("name,mod", SPECS)
def test_harness_imports_core_alias(name, mod):
    alias = ALIAS_OVERRIDES.get(name, name + "_core")
    assert "from %s import %s as %s" % (mod, name, alias) in _SRC


@pytest.mark.parametrize("name,mod", SPECS)
def test_wrapper_forwards_harness_module(name, mod):
    node = _wrapper_def(name)
    assert node is not None
    seg = ast.get_source_segment(_SRC, node)
    marker = object()
    calls = []

    def rec(h, *a, **k):
        calls.append((h, a, k))
        return "RET"

    ns = {"__name__": "fakeh", "sys": types.SimpleNamespace(modules={"fakeh": marker}),
          ALIAS_OVERRIDES.get(name, name + "_core"): rec}
    exec(compile(seg, "<wrapper>", "exec"), ns)
    wparams = list(inspect.signature(ns[name]).parameters.values())
    args = [1] * len([p for p in wparams if p.default is p.empty])
    assert ns[name](*args) == "RET"
    assert calls[0][0] is marker
    core_sig = inspect.signature(_core(name, mod))
    for p in wparams:
        assert p.name in core_sig.parameters
        if p.default is not p.empty:
            assert core_sig.parameters[p.name].default == p.default


def test_signature_defaults():
    def P(n):
        return inspect.signature(C(n)).parameters
    assert P("_lang_of_text")["text"].default is None
    assert P("_lang_of_text")["sid"].default is None
    assert P("_owner_token_ok")["tok"].default is None
    assert P("_plan_current")["sid"].default == ""
    assert P("_push_notify_async")["body"].default == ""
    assert P("_push_notify_async")["tag"].default == "gamacode"
    assert P("_push_notify_async")["url"].default == "/ui"
    assert P("_stop_file")["sid"].default is None
    assert P("_stream_register")["sid"].default == ""


@pytest.mark.parametrize("name", [s[0] for s in SPECS if s[0] not in NO_EAGER_ATTR])
def test_bad_harness_eager_attribute_error(name):
    fn = C(name)
    nreq = len([p for p in list(inspect.signature(fn).parameters.values())[1:]
                if p.default is p.empty])
    with pytest.raises(AttributeError):
        fn(H(), *([None] * nreq))


@pytest.mark.parametrize("name", sorted(NO_EAGER_ATTR))
def test_no_attr_functions_accept_empty_harness(name):
    fn = C(name)
    nreq = len([p for p in list(inspect.signature(fn).parameters.values())[1:]
                if p.default is p.empty])
    fn(H(), *([{}] * nreq))


# ---------- _is_ref_question ----------

def _refh():
    return H(_REF_Q_RE=re.compile(r"^(sta|šta) je (to|ono)\b", re.I),
             _REF_Q_SHORT_RE=re.compile(r"^a to\??$", re.I))


def test_is_ref_question_match_long_regex():
    assert C("_is_ref_question")(_refh(), "Sta je to?") is True


def test_is_ref_question_short_regex():
    assert C("_is_ref_question")(_refh(), "  a to?  ") is True


def test_is_ref_question_no_match():
    assert C("_is_ref_question")(_refh(), "napravi mi ponudu") is False


def test_is_ref_question_none_and_empty():
    assert C("_is_ref_question")(_refh(), None) is False
    assert C("_is_ref_question")(_refh(), "") is False


def test_is_ref_question_length_boundary():
    h = H(_REF_Q_RE=re.compile(r".*"), _REF_Q_SHORT_RE=re.compile(r"$^"))
    assert C("_is_ref_question")(h, "x" * 70) is True
    assert C("_is_ref_question")(h, "x" * 71) is False


def test_is_ref_question_regex_error_false():
    class Bad:
        def match(self, s):
            raise RuntimeError("x")
    h = H(_REF_Q_RE=Bad(), _REF_Q_SHORT_RE=Bad())
    assert C("_is_ref_question")(h, "abc") is False


# ---------- _lang_of_text ----------

def _fake_lang(monkeypatch, fn):
    mod = types.ModuleType("gama_lang")
    mod.detect = fn
    monkeypatch.setitem(sys.modules, "gama_lang", mod)


def test_lang_of_text_uses_detect(monkeypatch):
    seen = {}

    def detect(t, sid=""):
        seen["a"] = (t, sid)
        return {"lang": "en"}
    _fake_lang(monkeypatch, detect)
    cv = contextvars.ContextVar("x", default="S1")
    h = H(_CUR_SID_V=cv, _cur_user=lambda: "from user")
    assert C("_lang_of_text")(h, text="hello") == "en"
    assert seen["a"] == ("hello", "S1")


def test_lang_of_text_default_from_cur_user_and_sid(monkeypatch):
    seen = {}
    _fake_lang(monkeypatch, lambda t, sid="": seen.update(a=(t, sid)) or {"lang": "de"})
    cv = contextvars.ContextVar("y", default="")
    h = H(_CUR_SID_V=cv, _cur_user=lambda: "cur")
    assert C("_lang_of_text")(h, sid="zz") == "de"
    assert seen["a"] == ("cur", "zz")


def test_lang_of_text_empty_lang_defaults_bs(monkeypatch):
    _fake_lang(monkeypatch, lambda t, sid="": {"lang": ""})
    h = H(_CUR_SID_V=contextvars.ContextVar("z", default=""), _cur_user=lambda: "")
    assert C("_lang_of_text")(h, text="a") == "bs"


def test_lang_of_text_detect_error_bs(monkeypatch):
    def boom(t, sid=""):
        raise RuntimeError
    _fake_lang(monkeypatch, boom)
    h = H(_CUR_SID_V=contextvars.ContextVar("w", default=""), _cur_user=lambda: "")
    assert C("_lang_of_text")(h, text="a") == "bs"


# ---------- _nt4_json_load ----------

def test_nt4_json_load_ok(tmp_path):
    p = tmp_path / "a.json"
    p.write_text('{"k": 1}', encoding="utf-8")
    assert C("_nt4_json_load")(H(json=_json, os=os), str(p), {}) == {"k": 1}


def test_nt4_json_load_missing_default(tmp_path):
    assert C("_nt4_json_load")(H(json=_json, os=os), str(tmp_path / "no.json"), "D") == "D"


def test_nt4_json_load_null_returns_default(tmp_path):
    p = tmp_path / "n.json"
    p.write_text("null", encoding="utf-8")
    assert C("_nt4_json_load")(H(json=_json, os=os), str(p), [1]) == [1]


def test_nt4_json_load_corrupt_default(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{bad", encoding="utf-8")
    assert C("_nt4_json_load")(H(json=_json, os=os), str(p), "D") == "D"


def test_nt4_json_load_falsy_value_kept(tmp_path):
    p = tmp_path / "z.json"
    p.write_text("0", encoding="utf-8")
    assert C("_nt4_json_load")(H(json=_json, os=os), str(p), 9) == 0


# ---------- _nt5_docx_template ----------

def test_nt5_docx_template_forwards_and_cache_clear():
    calls = {}
    cleared = []

    def core(args, out, roots, sha, cache_clear_fn=None):
        calls["a"] = (args, out, roots, sha)
        cache_clear_fn()
        return "R"
    h = H(_mcp_bridge=H(cache_clear=lambda: cleared.append(1)),
          _nt5_docx_template_core=core, _nt5_out_path="OUT", _nt5_sha="SHA", _nt_in_roots="ROOTS")
    assert C("_nt5_docx_template")(h, {"x": 1}) == "R"
    assert calls["a"] == ({"x": 1}, "OUT", "ROOTS", "SHA")
    assert cleared == [1]


def test_nt5_docx_template_cache_clear_error_swallowed():
    def bad():
        raise RuntimeError

    def core(args, out, roots, sha, cache_clear_fn=None):
        cache_clear_fn()
        return "OK"
    h = H(_mcp_bridge=H(cache_clear=bad), _nt5_docx_template_core=core,
          _nt5_out_path=1, _nt5_sha=2, _nt_in_roots=3)
    assert C("_nt5_docx_template")(h, {}) == "OK"


def test_nt5_docx_template_core_error_propagates():
    def core(*a, **k):
        raise ValueError("boom")
    h = H(_mcp_bridge=H(cache_clear=lambda: None), _nt5_docx_template_core=core,
          _nt5_out_path=1, _nt5_sha=2, _nt_in_roots=3)
    with pytest.raises(ValueError):
        C("_nt5_docx_template")(h, {})


# ---------- _nt6_ev_view ----------

def _evh():
    def parse(v):
        return datetime(2026, 1, 2, 3, 4, 5) if v == "PARSE" else None
    return H(_nt6_dt_parse_ics=parse, _nt6_ics_unesc=lambda s: None if s is None else str(s).upper())


def test_nt6_ev_view_parsed():
    r = C("_nt6_ev_view")(_evh(), {"UID": "u1", "DTSTART": "PARSE", "DTEND": "PARSE",
                                   "SUMMARY": "sum", "DESCRIPTION": "d"})
    assert r == {"id": "u1", "uid": "u1", "title": "SUM", "start": "2026-01-02T03:04:05Z",
                 "end": "2026-01-02T03:04:05Z", "note": "D"}


def test_nt6_ev_view_unparsed_keeps_raw():
    r = C("_nt6_ev_view")(_evh(), {"UID": "u", "DTSTART": "raw1", "DTEND": "raw2"})
    assert r["start"] == "raw1" and r["end"] == "raw2"
    assert r["title"] is None and r["note"] is None


def test_nt6_ev_view_empty():
    r = C("_nt6_ev_view")(_evh(), {})
    assert r["id"] is None and r["start"] is None and r["end"] is None


# ---------- _nt6_pdf_str ----------

def test_nt6_pdf_str_ascii():
    assert C("_nt6_pdf_str")(H(), "abc") == "(abc)"


def test_nt6_pdf_str_none_empty():
    assert C("_nt6_pdf_str")(H(), None) == "()"


def test_nt6_pdf_str_escapes():
    assert C("_nt6_pdf_str")(H(), "a(b)c\\d") == "(a\\(b\\)c\\\\d)"


def test_nt6_pdf_str_unicode_hex():
    assert C("_nt6_pdf_str")(H(), "č") == "<FEFF010D>"


def test_nt6_pdf_str_number():
    assert C("_nt6_pdf_str")(H(), 12) == "(12)"


# ---------- _orchestrate_intent ----------

def test_orchestrate_intent_match_and_no_match():
    h = H(_ORCH_RE=re.compile(r"orkestr\w+", re.I))
    f = C("_orchestrate_intent")
    assert f(h, "molim orkestriraj ovo") is True
    assert f(h, "nesto sasvim drugo") is False


def test_orchestrate_intent_short_boundary():
    h = H(_ORCH_RE=re.compile(r".*"))
    f = C("_orchestrate_intent")
    assert f(h, "1234567") is False
    assert f(h, "12345678") is True


def test_orchestrate_intent_none_and_error():
    h = H(_ORCH_RE=re.compile(r".*"))
    assert C("_orchestrate_intent")(h, None) is False

    class Bad:
        def search(self, s):
            raise RuntimeError
    assert C("_orchestrate_intent")(H(_ORCH_RE=Bad()), "x" * 20) is False


# ---------- _owner_token_ok ----------

def _tokh(cur="", eq=None):
    import hmac
    return H(_CUR_TOKEN_V=contextvars.ContextVar("t", default=cur),
             _hmac_eq=eq or (lambda a, b: hmac.compare_digest(a, b)), os=os)


def test_owner_token_ok_match(monkeypatch):
    monkeypatch.setenv("GAMA_OWNER_TOKEN", " sekret ")
    assert C("_owner_token_ok")(_tokh(), "sekret") is True


def test_owner_token_ok_mismatch(monkeypatch):
    monkeypatch.setenv("GAMA_OWNER_TOKEN", "sekret")
    assert C("_owner_token_ok")(_tokh(), "other") is False


def test_owner_token_ok_no_owner_env(monkeypatch):
    monkeypatch.delenv("GAMA_OWNER_TOKEN", raising=False)
    assert C("_owner_token_ok")(_tokh(), "x") is False


def test_owner_token_ok_uses_context_token(monkeypatch):
    monkeypatch.setenv("GAMA_OWNER_TOKEN", "abc")
    assert C("_owner_token_ok")(_tokh(cur="abc")) is True
    assert C("_owner_token_ok")(_tokh(cur="")) is False


def test_owner_token_ok_empty_token(monkeypatch):
    monkeypatch.setenv("GAMA_OWNER_TOKEN", "abc")
    assert C("_owner_token_ok")(_tokh(cur="zzz"), "") is False


def test_owner_token_ok_eq_error_false(monkeypatch):
    monkeypatch.setenv("GAMA_OWNER_TOKEN", "abc")

    def boom(a, b):
        raise RuntimeError
    assert C("_owner_token_ok")(_tokh(eq=boom), "abc") is False


# ---------- _p2_load_tools_schema / _tool_search_core_schema ----------

def test_p2_load_tools_schema_shape():
    s = C("_p2_load_tools_schema")(H())
    assert s["type"] == "function"
    fn = s["function"]
    assert fn["name"] == "load_tools"
    assert fn["parameters"]["required"] == ["names"]
    assert fn["parameters"]["properties"]["names"]["type"] == "array"
    _json.dumps(s)


def test_p2_load_tools_schema_fresh_each_call():
    f = C("_p2_load_tools_schema")
    a, b = f(H()), f(H())
    assert a == b and a is not b


def test_tool_search_core_schema_shape():
    s = C("_tool_search_core_schema")(H())
    fn = s["function"]
    assert fn["name"] == "tool_search"
    assert fn["parameters"]["required"] == ["query"]
    assert fn["parameters"]["properties"]["k"]["type"] == "integer"
    _json.dumps(s)


# ---------- _plan_current ----------

def test_plan_current_returns_copy():
    plan = {"steps": [1]}
    h = H(_PLAN_BY_SID={"s1": plan}, _PLAN_BY_SID_LOCK=threading.Lock())
    r = C("_plan_current")(h, "s1")
    assert r == plan and r is not plan


def test_plan_current_missing_and_default():
    h = H(_PLAN_BY_SID={"": {"a": 1}}, _PLAN_BY_SID_LOCK=threading.Lock())
    assert C("_plan_current")(h, "none") is None
    assert C("_plan_current")(h) == {"a": 1}


def test_plan_current_non_dict_and_truncation():
    h = H(_PLAN_BY_SID={"s": "str", "x" * 120: {"k": 1}}, _PLAN_BY_SID_LOCK=threading.Lock())
    assert C("_plan_current")(h, "s") is None
    assert C("_plan_current")(h, "x" * 200) == {"k": 1}


def test_plan_current_lock_error_none():
    h = H(_PLAN_BY_SID={}, _PLAN_BY_SID_LOCK=object())
    assert C("_plan_current")(h, "s") is None


# ---------- _plugin_hot_reload_interval ----------

@pytest.mark.parametrize("val,exp", [("5", 5.0), ("0.5", 0.5), ("0", 2.0), ("-1", 2.0),
                                     ("nan", 2.0), ("abc", 2.0), ("", 2.0)])
def test_plugin_hot_reload_interval_values(monkeypatch, val, exp):
    monkeypatch.setenv("GAMA_PLUGIN_HOT_RELOAD_INTERVAL", val)
    assert C("_plugin_hot_reload_interval")(H(os=os)) == exp


def test_plugin_hot_reload_interval_unset(monkeypatch):
    monkeypatch.delenv("GAMA_PLUGIN_HOT_RELOAD_INTERVAL", raising=False)
    assert C("_plugin_hot_reload_interval")(H(os=os)) == 2.0


# ---------- _ponuda_context_req ----------

def _ponh():
    return H(_folda=lambda s: s, _re=re)


@pytest.mark.parametrize("txt", ["napravi za to ponudu", "Ista ponuda", "tu ponudu molim",
                                 "dodaj gore", "istom kupcu"])
def test_ponuda_context_req_true(txt):
    assert C("_ponuda_context_req")(_ponh(), txt) is True


@pytest.mark.parametrize("txt", ["nova ponuda za Firmu", "", None, "turbina"])
def test_ponuda_context_req_false(txt):
    assert C("_ponuda_context_req")(_ponh(), txt) is False


def test_ponuda_context_req_folda_error_false():
    def boom(s):
        raise RuntimeError
    assert C("_ponuda_context_req")(H(_folda=boom, _re=re), "tu") is False


# ---------- _ponuda_hist_key ----------

def test_ponuda_hist_key_num_priority():
    assert C("_ponuda_hist_key")(H(), {"num": " 12/26 ", "sha256": "s"}) == ("num", "12/26")


def test_ponuda_hist_key_sha_then_pdf():
    f = C("_ponuda_hist_key")
    assert f(H(), {"sha256": "abc", "pdf": "p"}) == ("sha", "abc")
    assert f(H(), {"pdf": "p.pdf"}) == ("sha", "p.pdf")


def test_ponuda_hist_key_ts_fallback():
    f = C("_ponuda_hist_key")
    assert f(H(), {"ts": 5}) == ("ts", "5")
    assert f(H(), {}) == ("ts", "")
    assert f(H(), {"num": None, "sha256": "  "}) == ("ts", "")


def test_ponuda_hist_key_non_dict_raises():
    with pytest.raises(AttributeError):
        C("_ponuda_hist_key")(H(), None)


# ---------- _ponuda_words ----------

def test_ponuda_words_replace():
    assert C("_ponuda_words")(H(_re=re), "dva komada i tri kutije") == "2 komada i 3 kutije"


def test_ponuda_words_case_and_diacritics():
    f = C("_ponuda_words")
    assert f(H(_re=re), "Jedan i ČETIRI i šest") == "1 i 4 i 6"


def test_ponuda_words_word_boundary():
    assert C("_ponuda_words")(H(_re=re), "petar deset") == "petar 10"


def test_ponuda_words_none_and_empty():
    f = C("_ponuda_words")
    assert f(H(_re=re), None) == ""
    assert f(H(_re=re), "") == ""


def test_ponuda_words_error_returns_input():
    class BadRe:
        def sub(self, *a, **k):
            raise RuntimeError
    assert C("_ponuda_words")(H(_re=BadRe()), "dva") == "dva"


# ---------- _push_notify_async ----------

class _FakeThreading:
    def __init__(self):
        self.started = []

    def Thread(self, target=None, args=(), daemon=None, name=None):
        outer = self

        class T:
            def start(s):
                outer.started.append((target, args, daemon, name))
        return T()


def test_push_notify_async_starts_thread():
    ft = _FakeThreading()
    sync = lambda *a: None
    h = H(_push_notify_sync=sync, _push_subs_get=lambda: [{"e": 1}], threading=ft)
    C("_push_notify_async")(h, "T", "B")
    assert ft.started == [(sync, ("T", "B", "gamacode", "/ui"), True, "webpush")]


def test_push_notify_async_custom_args():
    ft = _FakeThreading()
    h = H(_push_notify_sync=len, _push_subs_get=lambda: [1], threading=ft)
    C("_push_notify_async")(h, "T", body="b", tag="t", url="/u")
    assert ft.started[0][1] == ("T", "b", "t", "/u")


def test_push_notify_async_no_subs_no_thread():
    ft = _FakeThreading()
    h = H(_push_notify_sync=len, _push_subs_get=lambda: [], threading=ft)
    assert C("_push_notify_async")(h, "T") is None
    assert ft.started == []


def test_push_notify_async_error_swallowed():
    def boom():
        raise RuntimeError
    h = H(_push_notify_sync=len, _push_subs_get=boom, threading=_FakeThreading())
    assert C("_push_notify_async")(h, "T") is None


# ---------- _req_fallback_set ----------

def _fbh():
    return H(_REQ_FALLBACK_MODEL_V=contextvars.ContextVar("fb", default="unset"))


def test_req_fallback_set_value():
    h = _fbh()
    C("_req_fallback_set")(h, {"fallback_model": "  m/x  "})
    assert h._REQ_FALLBACK_MODEL_V.get() == "m/x"


def test_req_fallback_set_empty_and_none_body():
    h = _fbh()
    C("_req_fallback_set")(h, None)
    assert h._REQ_FALLBACK_MODEL_V.get() is None
    h2 = _fbh()
    C("_req_fallback_set")(h2, {"fallback_model": ""})
    assert h2._REQ_FALLBACK_MODEL_V.get() is None


def test_req_fallback_set_too_long_and_control():
    h = _fbh()
    C("_req_fallback_set")(h, {"fallback_model": "a" * 121})
    assert h._REQ_FALLBACK_MODEL_V.get() is None
    h2 = _fbh()
    C("_req_fallback_set")(h2, {"fallback_model": "a\x01b"})
    assert h2._REQ_FALLBACK_MODEL_V.get() is None


def test_req_fallback_set_length_boundary():
    h = _fbh()
    C("_req_fallback_set")(h, {"fallback_model": "a" * 120})
    assert h._REQ_FALLBACK_MODEL_V.get() == "a" * 120


def test_req_fallback_set_bad_body_swallowed():
    h = _fbh()
    C("_req_fallback_set")(h, 5)
    assert h._REQ_FALLBACK_MODEL_V.get() == "unset"


# ---------- _sane_model ----------

def test_sane_model_delegates(monkeypatch):
    mod = types.ModuleType("gama_model_ids")
    seen = {}
    mod.sane_model = lambda mid, has_providers=False: seen.update(a=(mid, has_providers)) or "OUT"
    monkeypatch.setitem(sys.modules, "gama_model_ids", mod)
    assert C("_sane_model")(H(PROVIDERS={"a": 1}), "m") == "OUT"
    assert seen["a"] == ("m", True)
    assert C("_sane_model")(H(PROVIDERS={}), "m") == "OUT"
    assert seen["a"] == ("m", False)


def test_sane_model_fallback_no_providers(monkeypatch):
    mod = types.ModuleType("gama_model_ids")

    def boom(*a, **k):
        raise RuntimeError
    mod.sane_model = boom
    monkeypatch.setitem(sys.modules, "gama_model_ids", mod)
    f = C("_sane_model")
    assert f(H(PROVIDERS={}), "prov/model") == "model"
    assert f(H(PROVIDERS={"p": 1}), "prov/model") == "prov/model"
    assert f(H(PROVIDERS={}), "plain") == "plain"
    assert f(H(PROVIDERS={}), None) == ""


# ---------- _sc_load_facts ----------

def test_sc_load_facts_ok(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "FACTS.json").write_text('{"a": 1}', encoding="utf-8")
    assert C("_sc_load_facts")(H(WORKDIR=str(tmp_path), json=_json, os=os)) == {"a": 1}


def test_sc_load_facts_missing(tmp_path):
    assert C("_sc_load_facts")(H(WORKDIR=str(tmp_path), json=_json, os=os)) is None


def test_sc_load_facts_non_dict_and_corrupt(tmp_path):
    (tmp_path / "config").mkdir()
    p = tmp_path / "config" / "FACTS.json"
    p.write_text("[1,2]", encoding="utf-8")
    assert C("_sc_load_facts")(H(WORKDIR=str(tmp_path), json=_json, os=os)) is None
    p.write_text("{bad", encoding="utf-8")
    assert C("_sc_load_facts")(H(WORKDIR=str(tmp_path), json=_json, os=os)) is None


# ---------- _sc_rows ----------

def test_sc_rows_direct_rows():
    assert C("_sc_rows")(H(), {"rows": [1, 2]}) == [1, 2]


def test_sc_rows_nested_result():
    assert C("_sc_rows")(H(), {"ok": True, "result": {"rows": [{"a": 1}]}}) == [{"a": 1}]


def test_sc_rows_nested_without_rows_falls_back_to_top():
    assert C("_sc_rows")(H(), {"result": {"x": 1}, "rows": [3]}) == [3]


def test_sc_rows_negative():
    f = C("_sc_rows")
    assert f(H(), None) is None
    assert f(H(), "x") is None
    assert f(H(), {"ok": False, "rows": [1]}) is None
    assert f(H(), {"rows": "notlist"}) is None
    assert f(H(), {}) is None


def test_sc_rows_empty_list():
    assert C("_sc_rows")(H(), {"rows": []}) == []


# ---------- _sess_deque ----------

def test_sess_deque_creates_and_reuses():
    h = H(HIST_MAX=3, SESSIONS={}, SESSIONS_LOCK=threading.Lock(), deque=deque)
    d = C("_sess_deque")(h, "s1")
    assert d.maxlen == 3 and h.SESSIONS["s1"] is d
    d.extend([1, 2, 3, 4])
    assert list(C("_sess_deque")(h, "s1")) == [2, 3, 4]


def test_sess_deque_default_sid():
    h = H(HIST_MAX=2, SESSIONS={}, SESSIONS_LOCK=threading.Lock(), deque=deque)
    d = C("_sess_deque")(h, "")
    assert h.SESSIONS["default"] is d
    assert C("_sess_deque")(h, None) is d


# ---------- _sid_last_dir_get ----------

def test_sid_last_dir_get_existing(tmp_path):
    h = H(_SID_LAST_DIR={"s": str(tmp_path)}, _cur_sid_now=lambda: "s", os=os)
    assert C("_sid_last_dir_get")(h) == str(tmp_path)


def test_sid_last_dir_get_missing_dir_or_sid(tmp_path):
    h = H(_SID_LAST_DIR={"s": str(tmp_path / "nope")}, _cur_sid_now=lambda: "s", os=os)
    assert C("_sid_last_dir_get")(h) is None
    h2 = H(_SID_LAST_DIR={"s": str(tmp_path)}, _cur_sid_now=lambda: None, os=os)
    assert C("_sid_last_dir_get")(h2) is None


def test_sid_last_dir_get_error_none():
    def boom():
        raise RuntimeError
    h = H(_SID_LAST_DIR={}, _cur_sid_now=boom, os=os)
    assert C("_sid_last_dir_get")(h) is None


# ---------- _sid_worktree_meta ----------

def test_sid_worktree_meta_copy_and_disk_load():
    loaded = []
    meta = {"path": "/w", "branch": "b"}
    h = H(_SID_WORKTREE={"s": meta}, _WORKTREE_LOCK=threading.Lock(),
          _wt_disk_load=lambda: loaded.append(1))
    r = C("_sid_worktree_meta")(h, "s")
    assert r == meta and r is not meta and loaded == [1]


def test_sid_worktree_meta_missing_and_non_dict():
    h = H(_SID_WORKTREE={"s": "str"}, _WORKTREE_LOCK=threading.Lock(), _wt_disk_load=lambda: None)
    assert C("_sid_worktree_meta")(h, "s") == {}
    assert C("_sid_worktree_meta")(h, "other") == {}
    assert C("_sid_worktree_meta")(h, None) == {}


def test_sid_worktree_meta_error_empty():
    def boom():
        raise RuntimeError
    h = H(_SID_WORKTREE={}, _WORKTREE_LOCK=threading.Lock(), _wt_disk_load=boom)
    assert C("_sid_worktree_meta")(h, "s") == {}


# ---------- _sse_seq_assign ----------

def test_sse_seq_assign_increments():
    h = H(_SSE_SEQ=[0], _STREAM_RING_LOCK=threading.Lock())
    a, b = {}, {}
    C("_sse_seq_assign")(h, a)
    C("_sse_seq_assign")(h, b)
    assert a["_sse_seq"] == 1 and b["_sse_seq"] == 2 and h._SSE_SEQ == [2]


def test_sse_seq_assign_existing_kept():
    h = H(_SSE_SEQ=[5], _STREAM_RING_LOCK=threading.Lock())
    d = {"_sse_seq": 99}
    C("_sse_seq_assign")(h, d)
    assert d["_sse_seq"] == 99 and h._SSE_SEQ == [5]


def test_sse_seq_assign_non_dict_noop():
    h = H(_SSE_SEQ=[5], _STREAM_RING_LOCK=threading.Lock())
    assert C("_sse_seq_assign")(h, "str") is None
    assert C("_sse_seq_assign")(h, None) is None
    assert h._SSE_SEQ == [5]


def test_sse_seq_assign_error_swallowed():
    h = H(_SSE_SEQ=None, _STREAM_RING_LOCK=threading.Lock())
    d = {}
    C("_sse_seq_assign")(h, d)
    assert "_sse_seq" not in d


# ---------- _start_hang_watchdog ----------

def test_start_hang_watchdog_starts(monkeypatch):
    monkeypatch.delenv("GAMA_WATCHDOG", raising=False)
    ft = _FakeThreading()
    loop = lambda: None
    h = H(_hang_watchdog_loop=loop, os=os, threading=ft)
    assert C("_start_hang_watchdog")(h) is True
    assert ft.started == [(loop, (), True, "hang-watchdog")]


@pytest.mark.parametrize("v", ["0", "false", "OFF", " no "])
def test_start_hang_watchdog_disabled(monkeypatch, v):
    monkeypatch.setenv("GAMA_WATCHDOG", v)
    ft = _FakeThreading()
    h = H(_hang_watchdog_loop=lambda: None, os=os, threading=ft)
    assert C("_start_hang_watchdog")(h) is False
    assert ft.started == []


def test_start_hang_watchdog_thread_error_false(monkeypatch):
    monkeypatch.delenv("GAMA_WATCHDOG", raising=False)

    class BadT:
        def Thread(self, **k):
            raise RuntimeError
    h = H(_hang_watchdog_loop=lambda: None, os=os, threading=BadT())
    assert C("_start_hang_watchdog")(h) is False


# ---------- _stop_file ----------

def _stoph(hash_fn=lambda s: "H_" + s):
    return H(STOP_PATH="/w/stop.txt", WORKDIR="/w", _stop_hash=hash_fn, os=os)


def test_stop_file_default_path():
    assert C("_stop_file")(_stoph()) == "/w/stop.txt"
    assert C("_stop_file")(_stoph(), "") == "/w/stop.txt"


def test_stop_file_per_sid():
    assert C("_stop_file")(_stoph(), "abc") == os.path.join("/w", "stop_H_abc.txt")


def test_stop_file_empty_hash_falls_back():
    assert C("_stop_file")(_stoph(lambda s: ""), "abc") == "/w/stop.txt"


def test_stop_file_hash_error_propagates():
    def boom(s):
        raise RuntimeError
    with pytest.raises(RuntimeError):
        C("_stop_file")(_stoph(boom), "abc")


# ---------- _stream_register ----------

def test_stream_register_appends_and_maps():
    q = object()
    h = H(_STREAM_LOCK=threading.Lock(), _STREAM_SID_MAP={}, _STREAM_SUBS=[])
    C("_stream_register")(h, q, "sid1")
    assert h._STREAM_SUBS == [q] and h._STREAM_SID_MAP[q] == "sid1"


def test_stream_register_default_sid_and_none():
    q = object()
    h = H(_STREAM_LOCK=threading.Lock(), _STREAM_SID_MAP={}, _STREAM_SUBS=[])
    C("_stream_register")(h, q)
    assert h._STREAM_SID_MAP[q] == ""
    q2 = object()
    C("_stream_register")(h, q2, None)
    assert h._STREAM_SID_MAP[q2] == "" and h._STREAM_SUBS == [q, q2]


def test_stream_register_unhashable_queue_still_appended():
    q = []  # unhashable -> map assignment fails, swallowed
    h = H(_STREAM_LOCK=threading.Lock(), _STREAM_SID_MAP={}, _STREAM_SUBS=[])
    C("_stream_register")(h, q, "s")
    assert h._STREAM_SUBS == [q] and h._STREAM_SID_MAP == {}


# ---------- _tail_ensure ----------

class _RealishThreading:
    """Records started threads without running anything real."""
    def __init__(self):
        self.made = []

    def Thread(self, target=None, name=None, daemon=None):
        outer = self

        class T:
            alive = False

            def start(s):
                s.alive = True
                outer.made.append((target, name, daemon))

            def is_alive(s):
                return s.alive
        return T()


def test_tail_ensure_starts_worker_once():
    th = _RealishThreading()
    w = lambda: None
    h = H(_TAIL_LOCK=threading.Lock(), _TAIL_WORKER=[None], _tail_worker=w, threading=th)
    t1 = C("_tail_ensure")(h)
    t2 = C("_tail_ensure")(h)
    assert t1 is t2 and len(th.made) == 1
    assert th.made[0] == (w, "gama-tail", True)


def test_tail_ensure_restarts_dead_worker():
    th = _RealishThreading()

    class Dead:
        def is_alive(self):
            return False
    h = H(_TAIL_LOCK=threading.Lock(), _TAIL_WORKER=[Dead()], _tail_worker=lambda: None, threading=th)
    t = C("_tail_ensure")(h)
    assert not isinstance(t, Dead) and len(th.made) == 1


# ---------- _titles_list ----------

def test_titles_list_dict_titles():
    assert C("_titles_list")(H(), {"titles": ["a", "", None, 5]}) == ["a", "5"]


def test_titles_list_dict_windows():
    o = {"windows": [{"title": "W1"}, {"title": ""}, "bad", {"title": "W2"}]}
    assert C("_titles_list")(H(), o) == ["W1", "W2"]


def test_titles_list_list_forms():
    assert C("_titles_list")(H(), [{"title": "a"}, "b", {"x": 1}, None]) == ["a", "b"]


def test_titles_list_other_types():
    f = C("_titles_list")
    assert f(H(), None) == []
    assert f(H(), "str") == []
    assert f(H(), {}) == []


# ---------- _tool_limit_n ----------

@pytest.mark.parametrize("val,exp", [("", 0), ("0", 0), ("FULL", 0), ("max", 0), ("all", 0),
                                     ("none", 0), ("off", 0), ("12", 12), (" 7 ", 7),
                                     ("-5", 0), ("abc", 0), ("3.5", 0)])
def test_tool_limit_n_values(monkeypatch, val, exp):
    monkeypatch.setenv("GAMA_TOOL_LIMIT", val)
    assert C("_tool_limit_n")(H(os=os)) == exp


def test_tool_limit_n_unset(monkeypatch):
    monkeypatch.delenv("GAMA_TOOL_LIMIT", raising=False)
    assert C("_tool_limit_n")(H(os=os)) == 0
