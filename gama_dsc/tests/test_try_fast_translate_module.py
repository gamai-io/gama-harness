"""Offline characterization tests for gama_try_fast_translate.try_fast_translate (no network)."""
import os
import re
import sys
import types
import unicodedata

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_try_fast_translate import try_fast_translate  # noqa: E402


def _fold(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


LANG_MAP = {"engleski": "en", "english": "en", "njemacki": "de", "german": "de",
            "hrvatski": "hr", "croatian": "hr", "nepoznat": None}
LANG_RE = re.compile(r"\b(?:na|to|u|into)\s+(" + "|".join(LANG_MAP) + r")\b")


class FakeResp:
    def __init__(self, data=None, exc=None):
        self._data, self._exc = data, exc

    def json(self):
        if self._exc:
            raise self._exc
        return self._data


class FakeRequests:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.calls = resp, exc, []

    def post(self, url, data=None, timeout=None):
        self.calls.append((url, data, timeout))
        if self.exc:
            raise self.exc
        return self.resp


def make_h(mcp_names=("gama_translate",), mcp_result=None, mcp_exc=None, req=None,
           llm_result=None, llm_exc=None, off=False):
    h = types.SimpleNamespace()
    h.MCP_NAMES = set(mcp_names)
    h._TR_LANG = dict(LANG_MAP)
    h._TR_LANG_RE = LANG_RE
    h._fastpath_off = lambda: off
    h._folda = _fold
    h._re = re
    h.logs = []
    h.mcp_calls = []
    h.llm_calls = []
    h.requests = req or FakeRequests(exc=RuntimeError("net down"))

    def mcp_call(name, args):
        h.mcp_calls.append((name, args))
        if mcp_exc:
            raise mcp_exc
        return mcp_result

    def llm_chat(msgs, timeout=None):
        h.llm_calls.append((msgs, timeout))
        if llm_exc:
            raise llm_exc
        return llm_result if llm_result is not None else {"ok": False}

    h.mcp_call = mcp_call
    h.llm_chat = llm_chat
    h.log = lambda msg, *a, **k: h.logs.append(msg)
    return h


# ---- gating / None paths ----

def test_fastpath_off_returns_none_without_calls():
    h = make_h(off=True, mcp_result={"ok": True, "prevod": "x"})
    assert try_fast_translate(h, "prevedi dobar dan na engleski") is None
    assert h.mcp_calls == [] and h.llm_calls == []


@pytest.mark.parametrize("text", [None, "", "   ", "x" * 6001])
def test_empty_or_too_long_returns_none(text):
    h = make_h(mcp_result={"ok": True, "prevod": "x"})
    assert try_fast_translate(h, text) is None
    assert h.mcp_calls == []


def test_no_translate_keyword_returns_none():
    h = make_h(mcp_result={"ok": True, "prevod": "x"})
    assert try_fast_translate(h, "dobar dan na engleski") is None
    assert h.mcp_calls == []


def test_no_language_returns_none():
    h = make_h(mcp_result={"ok": True, "prevod": "x"})
    assert try_fast_translate(h, "prevedi dobar dan") is None
    assert h.mcp_calls == []


def test_language_without_code_returns_none():
    h = make_h(mcp_result={"ok": True, "prevod": "x"})
    assert try_fast_translate(h, "prevedi dobar dan na nepoznat") is None
    assert h.mcp_calls == []


def test_empty_source_returns_none():
    h = make_h(mcp_result={"ok": True, "prevod": "x"})
    assert try_fast_translate(h, "prevedi na engleski") is None
    assert h.mcp_calls == []


def test_all_backends_fail_returns_none():
    h = make_h(mcp_result={"ok": False}, llm_result={"ok": False})
    assert try_fast_translate(h, "prevedi dobar dan na engleski") is None
    assert len(h.mcp_calls) == 1 and len(h.llm_calls) == 1


# ---- MCP backend ----

def test_mcp_success_prevod():
    h = make_h(mcp_result={"ok": True, "prevod": "  good day  "})
    r = try_fast_translate(h, "prevedi dobar dan na engleski")
    assert r == {"ok": True, "say": "good day", "engine": "translate",
                 "via": "mcp:gama_translate", "to": "en"}
    assert h.mcp_calls == [("gama_translate", {"text": "dobar dan", "to": "en"})]
    assert h.requests.calls == [] and h.llm_calls == []


def test_mcp_success_text_key():
    h = make_h(mcp_result={"ok": True, "text": "good day"})
    assert try_fast_translate(h, "prevedi dobar dan na engleski")["say"] == "good day"


def test_mcp_success_nested_result():
    h = make_h(mcp_result={"ok": True, "result": {"prevod": "guten Tag"}})
    r = try_fast_translate(h, "translate dobar dan to german")
    assert r["say"] == "guten Tag" and r["to"] == "de" and r["via"] == "mcp:gama_translate"


def test_mcp_nested_result_text_key():
    h = make_h(mcp_result={"ok": True, "result": {"text": "hallo"}})
    assert try_fast_translate(h, "translate dobar dan to german")["say"] == "hallo"


def test_mcp_ok_but_empty_falls_through_to_requests():
    req = FakeRequests(FakeResp({"ok": True, "prevod": "good day"}))
    h = make_h(mcp_result={"ok": True}, req=req)
    r = try_fast_translate(h, "prevedi dobar dan na engleski")
    assert r["via"] == "gamai:/prog/translate"


def test_mcp_not_in_names_skipped():
    req = FakeRequests(FakeResp({"ok": True, "prevod": "good day"}))
    h = make_h(mcp_names=(), mcp_result={"ok": True, "prevod": "mcp"}, req=req)
    r = try_fast_translate(h, "prevedi dobar dan na engleski")
    assert h.mcp_calls == [] and r["via"] == "gamai:/prog/translate"


def test_mcp_non_dict_result_falls_through():
    req = FakeRequests(FakeResp({"ok": True, "prevod": "rq"}))
    h = make_h(mcp_result="garbage", req=req)
    assert try_fast_translate(h, "prevedi dobar dan na engleski")["say"] == "rq"


def test_mcp_exception_falls_through_to_requests():
    req = FakeRequests(FakeResp({"ok": True, "prevod": "rq"}))
    h = make_h(mcp_exc=RuntimeError("boom"), req=req)
    r = try_fast_translate(h, "prevedi dobar dan na engleski")
    assert r["via"] == "gamai:/prog/translate" and h.logs == []


# ---- requests fallback ----

def test_requests_success_shape_and_call_args():
    req = FakeRequests(FakeResp({"ok": True, "prevod": " good day "}))
    h = make_h(mcp_names=(), req=req)
    r = try_fast_translate(h, "Translate: dobar dan into english")
    assert r == {"ok": True, "say": "good day", "engine": "translate",
                 "via": "gamai:/prog/translate", "to": "en"}
    assert req.calls == [("https://gamai.io/prog/translate",
                          {"text": "dobar dan", "to": "en"}, 15)]
    assert h.llm_calls == []


@pytest.mark.parametrize("payload", [{"ok": False, "prevod": "x"}, {"ok": True},
                                     {"ok": True, "prevod": ""}, None])
def test_requests_bad_payload_falls_to_llm(payload):
    req = FakeRequests(FakeResp(payload))
    h = make_h(mcp_names=(), req=req,
               llm_result={"ok": True, "message": {"content": "llm out"}})
    r = try_fast_translate(h, "prevedi dobar dan na engleski")
    assert r["via"] == "llm" and r["say"] == "llm out"


def test_requests_post_exception_falls_to_llm():
    h = make_h(mcp_names=(), req=FakeRequests(exc=OSError("x")),
               llm_result={"ok": True, "message": {"content": "llm out"}})
    assert try_fast_translate(h, "prevedi dobar dan na engleski")["via"] == "llm"


def test_requests_json_exception_falls_to_llm():
    req = FakeRequests(FakeResp(exc=ValueError("bad json")))
    h = make_h(mcp_names=(), req=req,
               llm_result={"ok": True, "message": {"content": "llm out"}})
    assert try_fast_translate(h, "prevedi dobar dan na engleski")["via"] == "llm"


# ---- LLM fallback ----

def test_llm_success_shape_and_prompt():
    h = make_h(mcp_names=(), llm_result={"ok": True, "message": {"content": "  Guten Tag \n"}})
    r = try_fast_translate(h, "prevedi dobar dan na njemacki")
    assert r == {"ok": True, "say": "Guten Tag", "engine": "translate", "via": "llm", "to": "de"}
    msgs, timeout = h.llm_calls[0]
    assert timeout == 30
    assert msgs[0]["role"] == "system" and msgs[0]["content"].endswith("Ciljni jezik: de.")
    assert msgs[1] == {"role": "user", "content": "dobar dan"}


@pytest.mark.parametrize("res", [{"ok": True, "message": {"content": "  "}},
                                 {"ok": True, "message": None},
                                 {"ok": True}, {"ok": False}])
def test_llm_empty_or_not_ok_returns_none(res):
    h = make_h(mcp_names=(), llm_result=res)
    assert try_fast_translate(h, "prevedi dobar dan na engleski") is None


def test_llm_exception_returns_none_no_log():
    h = make_h(mcp_names=(), llm_exc=RuntimeError("x"))
    assert try_fast_translate(h, "prevedi dobar dan na engleski") is None
    assert h.logs == []


# ---- parsing / detection ----

def test_language_before_text_and_quote_stripping():
    h = make_h(mcp_result={"ok": True, "prevod": "ok"})
    try_fast_translate(h, 'prevedi na engleski: "dobar dan"')
    assert h.mcp_calls[0][1] == {"text": "dobar dan", "to": "en"}


def test_diacritics_keyword_and_lang_folded():
    h = make_h(mcp_result={"ok": True, "prevod": "ok"})
    try_fast_translate(h, "Prevedi: dobar dan na NJEMAČKI")
    assert h.mcp_calls[0][1]["to"] == "de"


@pytest.mark.parametrize("text,lang", [("translate hello to english", "en"),
                                       ("prevesti hello na hrvatski", "hr"),
                                       ("prevedi hello na german", "de")])
def test_target_languages(text, lang):
    h = make_h(mcp_result={"ok": True, "prevod": "ok"})
    assert try_fast_translate(h, text)["to"] == lang


# ---- outer exception handling / logging ----

def test_outer_exception_logged_and_none():
    h = make_h()

    def bad_fold(s):
        raise RuntimeError("fold exploded" + "!" * 300)

    h._folda = bad_fold
    assert try_fast_translate(h, "prevedi dobar dan na engleski") is None
    assert len(h.logs) == 1
    assert h.logs[0].startswith("try_fast_translate greska: fold exploded")
    assert len(h.logs[0]) <= len("try_fast_translate greska: ") + 120


def test_missing_harness_attr_raises():
    with pytest.raises(AttributeError):
        try_fast_translate(types.SimpleNamespace(), "prevedi x na engleski")


# ---- harness wrapper ----

def test_harness_wrapper_forwards_live_module(monkeypatch):
    import gama_try_fast_translate as mod
    seen = {}

    def fake_core(harness, text):
        seen["h"], seen["t"] = harness, text
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(mod, "try_fast_translate", fake_core)
    try:
        import gama_harness as gh
    except Exception as e:  # harness import may need heavy env
        pytest.skip("gama_harness not importable offline: %r" % (e,))
    wrapper = gh.try_fast_translate
    if getattr(wrapper, "__name__", "") != "try_fast_translate":
        pytest.skip("external profile overrides try_fast_translate")
    # wrapper bound the core at import time; verify via its own global instead
    monkeypatch.setattr(gh, "try_fast_translate_core", fake_core)
    assert wrapper("prevedi x na engleski") == {"ok": True, "sentinel": 1}
    assert seen["h"] is sys.modules[gh.__name__] and seen["t"] == "prevedi x na engleski"
