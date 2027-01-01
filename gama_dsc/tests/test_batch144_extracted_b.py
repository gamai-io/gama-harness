"""Batch 144 group B: extracted functions -> gama_core packages (fake harness, no network/DB/mail)."""
import ast
import contextvars
import hashlib
import importlib
import inspect
import json as _json
import os
import re
import sys
import threading
import types
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = ROOT / "gama_harness.py"

SPECS = [
    ("_running_del", "gama_core.runtime.running_del"),
    ("_running_has", "gama_core.runtime.running_has"),
    ("_safe_mode_on", "gama_core.security.safe_mode_on"),
    ("_sandbox_level", "gama_core.security.sandbox_level"),
    ("_selfrev_set", "gama_core.validation.selfrev_set"),
    ("_selfrev_take", "gama_core.validation.selfrev_take"),
    ("_sess_meta_load", "gama_core.sessions.sess_meta_load"),
    ("_sess_msgs", "gama_core.sessions.sess_msgs"),
    ("_sess_store_mod", "gama_core.sessions.sess_store_mod"),
    ("_sid_owner_hash", "gama_core.sessions.sid_owner_hash"),
    ("_sig_tokens", "gama_core.text.sig_tokens"),
    ("_stop_flag_clear", "gama_core.runtime.stop_flag_clear"),
    ("_stream_ticket_ttl", "gama_core.runtime.stream_ticket_ttl"),
    ("_streamed_sid_get", "gama_core.runtime.streamed_sid_get"),
    ("_streamed_sid_reset", "gama_core.runtime.streamed_sid_reset"),
    ("_strip_count_annotation", "gama_core.text.strip_count_annotation"),
    ("_tool_canon", "gama_core.tools.tool_canon"),
    ("_toolset_current", "gama_core.tools.toolset_current"),
    ("_toolset_reset", "gama_core.tools.toolset_reset"),
    ("_turn_allows", "gama_core.agent.turn_allows"),
    ("_turn_route", "gama_core.agent.turn_route"),
    ("_wa_headers", "gama_core.integrations.wa_headers"),
    ("_work_notes_get", "gama_core.memory.work_notes_get"),
    ("_work_notes_reset", "gama_core.memory.work_notes_reset"),
    ("resolve_model", "gama_core.llm.resolve_model"),
]

NODEF = object()
PARAMS = {
    "_running_del": [("sid", NODEF)],
    "_running_has": [("sid", NODEF)],
    "_safe_mode_on": [],
    "_sandbox_level": [],
    "_selfrev_set": [("sid", NODEF), ("text", NODEF)],
    "_selfrev_take": [("sid", NODEF)],
    "_sess_meta_load": [],
    "_sess_msgs": [("sid", NODEF)],
    "_sess_store_mod": [],
    "_sid_owner_hash": [("token", NODEF), ("sid", NODEF)],
    "_sig_tokens": [("s", NODEF)],
    "_stop_flag_clear": [("sid", NODEF)],
    "_stream_ticket_ttl": [],
    "_streamed_sid_get": [("sid", NODEF)],
    "_streamed_sid_reset": [("sid", NODEF)],
    "_strip_count_annotation": [("say", NODEF), ("n", None)],
    "_tool_canon": [("name", NODEF)],
    "_toolset_current": [],
    "_toolset_reset": [("token", None), ("prev", None)],
    "_turn_allows": [("kind", NODEF), ("text", NODEF)],
    "_turn_route": [("text", NODEF)],
    "_wa_headers": [],
    "_work_notes_get": [("sid", NODEF)],
    "_work_notes_reset": [("sid", NODEF)],
    "resolve_model": [("mid", NODEF)],
}

_TREE = ast.parse(HARNESS_SRC.read_text(encoding="utf-8"))
_TOP_DEFS = {n.name: n for n in _TREE.body if isinstance(n, ast.FunctionDef)}


def _core(name):
    return getattr(importlib.import_module(dict(SPECS)[name]), name)


def H(**kw):
    return types.SimpleNamespace(**kw)


def ENV(**kw):
    return types.SimpleNamespace(environ=dict(kw))


# ---------------------------------------------------------------- wrappers / signature

@pytest.mark.parametrize("name,mod", SPECS)
def test_package_function_exists_and_signature(name, mod):
    fn = getattr(importlib.import_module(mod), name)
    sig = list(inspect.signature(fn).parameters.values())
    assert sig[0].name == "harness"
    exp = PARAMS[name]
    assert [p.name for p in sig[1:]] == [e[0] for e in exp]
    for p, (_, d) in zip(sig[1:], exp):
        if d is NODEF:
            assert p.default is inspect.Parameter.empty
        else:
            assert p.default == d


@pytest.mark.parametrize("name,mod", SPECS)
def test_harness_wrapper_forwards_module(name, mod):
    fdef = _TOP_DEFS.get(name)
    assert fdef is not None, "wrapper %s missing in harness" % name
    imports = [n for n in _TREE.body if isinstance(n, ast.ImportFrom) and n.module == mod]
    assert any(a.name == name and a.asname == name + "_core" for n in imports for a in n.names)
    body = [s for s in fdef.body if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))]
    assert len(body) == 1 and isinstance(body[0], ast.Return)
    call = body[0].value
    assert isinstance(call, ast.Call) and call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    a = fdef.args.args
    wdefs = {x.arg: ast.literal_eval(d) for x, d in zip(a[len(a) - len(fdef.args.defaults):], fdef.args.defaults)}
    assert wdefs == {k: d for k, d in PARAMS[name] if d is not NODEF}
    assert [x.arg for x in a] == [k for k, _ in PARAMS[name]]


# ---------------------------------------------------------------- eager AttributeError on bad harness

@pytest.mark.parametrize("name,args", [
    ("_running_del", ("s",)), ("_running_has", ("s",)), ("_safe_mode_on", ()),
    ("_sandbox_level", ()), ("_selfrev_set", ("s", "t")), ("_selfrev_take", ("s",)),
    ("_sess_meta_load", ()), ("_sess_msgs", ("s",)), ("_sig_tokens", ("x",)),
    ("_stop_flag_clear", ("s",)), ("_stream_ticket_ttl", ()), ("_streamed_sid_get", ("s",)),
    ("_streamed_sid_reset", ("s",)), ("_strip_count_annotation", ("x",)),
    ("_tool_canon", ("x",)), ("_toolset_current", ()), ("_toolset_reset", ()),
    ("_wa_headers", ()), ("_work_notes_get", ("s",)), ("_work_notes_reset", ("s",)),
    ("resolve_model", ("a/b",)),
])
def test_bad_harness_raises_attribute_error(name, args):
    with pytest.raises(AttributeError):
        _core(name)(H(), *args)


@pytest.mark.parametrize("name,args", [
    ("_sess_store_mod", ()), ("_sid_owner_hash", ("t", "s")),
    ("_turn_allows", ("k", "t")), ("_turn_route", ("t",)),
])
def test_harness_unused_ok_with_empty_namespace(name, args):
    _core(name)(H(), *args)  # harness attrs never read


# ---------------------------------------------------------------- running set

def _running_h(items=()):
    return H(_RUNNING_LOCK=threading.Lock(), _RUNNING_SIDS=set(items))


def test_running_has_and_del():
    h = _running_h(["a", ""])
    assert _core("_running_has")(h, "a") is True
    assert _core("_running_has")(h, "b") is False
    assert _core("_running_has")(h, None) is True  # None -> ""
    _core("_running_del")(h, "a")
    assert "a" not in h._RUNNING_SIDS
    _core("_running_del")(h, "zzz")
    _core("_running_del")(h, None)
    assert h._RUNNING_SIDS == set()


def test_running_bad_lock_swallowed():
    h = H(_RUNNING_LOCK=None, _RUNNING_SIDS={"a"})
    assert _core("_running_has")(h, "a") is False
    assert _core("_running_del")(h, "a") is None
    assert h._RUNNING_SIDS == {"a"}


# ---------------------------------------------------------------- security

@pytest.mark.parametrize("v,exp", [("1", True), ("TRUE", True), (" on ", True), ("Yes", True),
                                   ("0", False), ("", False), ("off", False), ("2", False)])
def test_safe_mode_on(v, exp):
    assert _core("_safe_mode_on")(H(os=ENV(GAMA_SAFE_MODE=v))) is exp


def test_safe_mode_unset_and_broken_env():
    assert _core("_safe_mode_on")(H(os=ENV())) is False
    assert _core("_safe_mode_on")(H(os=types.SimpleNamespace(environ=None))) is False


LEVELS = ("off", "workspace", "strict")


@pytest.mark.parametrize("v,exp", [("strict", "strict"), (" OFF ", "off"), ("bogus", "workspace"), ("", "workspace")])
def test_sandbox_level(v, exp):
    h = H(_SANDBOX_LEVELS=LEVELS, os=ENV(GAMA_SANDBOX_LEVEL=v))
    assert _core("_sandbox_level")(h) == exp


def test_sandbox_level_default_and_error():
    assert _core("_sandbox_level")(H(_SANDBOX_LEVELS=LEVELS, os=ENV())) == "workspace"
    h = H(_SANDBOX_LEVELS=LEVELS, os=types.SimpleNamespace(environ=None))
    assert _core("_sandbox_level")(h) == "workspace"


# ---------------------------------------------------------------- selfrev

def test_selfrev_set_take():
    h = H(_SELFREV={}, _SELFREV_LOCK=threading.Lock())
    _core("_selfrev_set")(h, "s1", "hello")
    assert h._SELFREV == {"s1": "hello"}
    assert _core("_selfrev_take")(h, "s1") == "hello"
    assert _core("_selfrev_take")(h, "s1") == ""
    _core("_selfrev_set")(h, None, None)
    assert h._SELFREV == {"": ""}
    _core("_selfrev_set")(h, "s", 123)
    assert h._SELFREV["s"] == "123"


def test_selfrev_errors_swallowed():
    h = H(_SELFREV={}, _SELFREV_LOCK=None)
    assert _core("_selfrev_set")(h, "s", "t") is None
    assert _core("_selfrev_take")(h, "s") == ""


# ---------------------------------------------------------------- sessions

def test_sess_meta_load(tmp_path):
    f = tmp_path / "meta.json"
    f.write_text(_json.dumps({"a": {"t": 1}}), encoding="utf-8")
    meta = {"old": 1}
    h = H(SESS_META=meta, SESS_META_FILE=str(f), json=_json, os=os)
    _core("_sess_meta_load")(h)
    assert meta == {"old": 1, "a": {"t": 1}}


def test_sess_meta_load_missing_corrupt_null(tmp_path):
    meta = {}
    h = H(SESS_META=meta, SESS_META_FILE=str(tmp_path / "nope.json"), json=_json, os=os)
    _core("_sess_meta_load")(h)
    assert meta == {}
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    h.SESS_META_FILE = str(bad)
    _core("_sess_meta_load")(h)
    assert meta == {}
    nul = tmp_path / "null.json"
    nul.write_text("null", encoding="utf-8")
    h.SESS_META_FILE = str(nul)
    _core("_sess_meta_load")(h)
    assert meta == {}


def test_sess_msgs_copies_and_filters():
    orig = {"role": "user", "content": "x"}
    h = H(SESSIONS={"s": [orig, "junk", None, {"role": "a"}]}, SESSIONS_LOCK=threading.Lock())
    out = _core("_sess_msgs")(h, "s")
    assert out == [orig, {"role": "a"}]
    out[0]["content"] = "changed"
    assert orig["content"] == "x"
    assert _core("_sess_msgs")(h, "missing") == []


def test_sess_msgs_error_swallowed():
    h = H(SESSIONS={"s": [{"a": 1}]}, SESSIONS_LOCK=None)
    assert _core("_sess_msgs")(h, "s") == []


def test_sess_store_mod_import_or_none(monkeypatch):
    fake = types.ModuleType("gama_session_store")
    monkeypatch.setitem(sys.modules, "gama_session_store", fake)
    assert _core("_sess_store_mod")(H()) is fake
    monkeypatch.setitem(sys.modules, "gama_session_store", None)
    assert _core("_sess_store_mod")(H()) is None


def test_sid_owner_hash():
    f = _core("_sid_owner_hash")
    exp = hashlib.sha256(b"gama-sid|sid1|tok").hexdigest()
    assert f(H(), "tok", "sid1") == exp
    assert f(H(), None, None) == hashlib.sha256(b"gama-sid||").hexdigest()
    assert f(H(), "a", "b") != f(H(), "b", "a")


# ---------------------------------------------------------------- text

def _fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def test_sig_tokens():
    h = H(_CLAIM_STOP={"this", "that"}, _folda=_fold, _re=re)
    f = _core("_sig_tokens")
    assert f(h, "This is the Racun 2024 ab abc") == ["racun", "2024"]
    assert f(h, "") == []
    assert f(h, None) == []
    assert f(h, "THAT thing") == ["thing"]


def test_sig_tokens_error_swallowed():
    h = H(_CLAIM_STOP=set(), _folda=lambda s: 1 / 0, _re=re)
    assert _core("_sig_tokens")(h, "abcdef") == []


def test_strip_count_annotation():
    f = _core("_strip_count_annotation")
    h = H(_re=re)
    assert f(h, "Zdravo svijete (20 riječi)") == "Zdravo svijete"
    assert f(h, "Hello there 20 words.") == "Hello there"
    assert f(h, "Hello there [exactly 5 words]", n=5) == "Hello there"
    assert f(h, "Hello there (20 words)", n=5) == "Hello there (20 words)"
    assert f(h, "plain text") == "plain text"
    assert f(h, None) == ""
    assert f(h, "(20 riječi)") == "(20 riječi)"
    assert f(h, "ok Tačno 7 reči") == "ok"


# ---------------------------------------------------------------- stop flags / streamed / ttl

def test_stop_flag_clear():
    h = H(_STOP_FLAGS={"a": 1, "b": 2}, _STOP_FLAGS_LOCK=threading.Lock())
    f = _core("_stop_flag_clear")
    f(h, " a ")
    assert h._STOP_FLAGS == {"b": 2}
    f(h, "")
    f(h, None)
    f(h, "zz")
    assert h._STOP_FLAGS == {"b": 2}


def test_stop_flag_clear_bad_lock_raises():
    h = H(_STOP_FLAGS={"a": 1}, _STOP_FLAGS_LOCK=None)
    with pytest.raises(Exception):
        _core("_stop_flag_clear")(h, "a")
    _core("_stop_flag_clear")(h, "")  # empty returns before lock


@pytest.mark.parametrize("v,exp", [(None, 60), ("5", 10), ("10", 10), ("120", 120), ("300", 300),
                                   ("9999", 300), ("abc", 60), ("-5", 10), ("", 60)])
def test_stream_ticket_ttl(v, exp):
    env = ENV() if v is None else ENV(GAMA_STREAM_TICKET_TTL=v)
    assert _core("_stream_ticket_ttl")(H(os=env)) == exp


def test_streamed_sid_get_reset():
    h = H(_STREAMED_LOCK=threading.Lock(), _STREAMED_SIDS={"a"})
    assert _core("_streamed_sid_get")(h, "a") is True
    assert _core("_streamed_sid_get")(h, "b") is False
    _core("_streamed_sid_reset")(h, "a")
    assert _core("_streamed_sid_get")(h, "a") is False
    _core("_streamed_sid_reset")(h, "nope")
    _core("_streamed_sid_reset")(h, None)


def test_streamed_errors_swallowed():
    h = H(_STREAMED_LOCK=None, _STREAMED_SIDS={"a"})
    assert _core("_streamed_sid_get")(h, "a") is False
    assert _core("_streamed_sid_reset")(h, "a") is None
    assert h._STREAMED_SIDS == {"a"}


# ---------------------------------------------------------------- tools

def test_tool_canon():
    h = H(_TOOL_ALIAS={"sis": "canon", "x": "y"})
    f = _core("_tool_canon")
    assert f(h, "sis") == "canon"
    assert f(h, "other") == "other"
    assert f(h, "") == ""
    assert f(h, None) == ""
    assert f(h, 5) == "5"


def test_toolset_current_and_reset():
    var = contextvars.ContextVar("ts", default=None)
    h = H(_TOOLSET_V=var)
    assert _core("_toolset_current")(h) is None
    tok = var.set({"a"})
    assert _core("_toolset_current")(h) == {"a"}
    _core("_toolset_reset")(h, token=tok)
    assert _core("_toolset_current")(h) is None
    _core("_toolset_reset")(h)
    _core("_toolset_reset")(h, token="bad")
    assert _core("_toolset_reset")(h, "bad", {"x"}) is None


def test_toolset_current_error_returns_none():
    class V:
        def get(self):
            raise RuntimeError("x")
    assert _core("_toolset_current")(H(_TOOLSET_V=V())) is None


# ---------------------------------------------------------------- turn (gama_turn)

def test_turn_allows_with_fake_module(monkeypatch):
    fake = types.ModuleType("gama_turn")
    seen = []
    fake.allows = lambda k, t: (seen.append((k, t)) or t == "ok")
    fake.classify = lambda t: dict(arity="single", text=t)
    monkeypatch.setitem(sys.modules, "gama_turn", fake)
    assert _core("_turn_allows")(H(), "k", "ok") is True
    assert _core("_turn_allows")(H(), "k", "no") is False
    assert _core("_turn_allows")(H(), "k", None) is False
    assert seen[-1] == ("k", "")
    assert _core("_turn_route")(H(), None) == dict(arity="single", text="")


def test_turn_unavailable_fallback(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_turn", None)
    assert _core("_turn_allows")(H(), "k", "t") is False
    r = _core("_turn_route")(H(), "t")
    assert r == dict(arity="compound", intents=[], owner=None,
                     allow_fastpath=False, reason="router_unavailable")


def test_turn_exception_fallback(monkeypatch):
    fake = types.ModuleType("gama_turn")

    def boom(*a):
        raise RuntimeError("x")
    fake.allows = boom
    fake.classify = boom
    monkeypatch.setitem(sys.modules, "gama_turn", fake)
    assert _core("_turn_allows")(H(), "k", "t") is False
    assert _core("_turn_route")(H(), "t")["reason"] == "router_unavailable"


# ---------------------------------------------------------------- wa_headers

def test_wa_headers():
    f = _core("_wa_headers")
    env = ENV()
    h = H(CONFIG={}, os=env)
    assert f(h) == {"Content-Type": "application/json"}
    env.environ["WAHA_API_KEY"] = "envkey"
    assert f(h)["X-Api-Key"] == "envkey"
    h.CONFIG = {"waha_key": "cfgkey"}
    assert f(h)["X-Api-Key"] == "cfgkey"
    h.CONFIG = {"waha_key": None}
    assert f(h)["X-Api-Key"] == "envkey"


# ---------------------------------------------------------------- work notes

def test_work_notes_get_reset():
    h = H(_WORK_NOTES_BY_SID={"s": ["a", "b"]}, _WORK_NOTES_LOCK=threading.Lock())
    got = _core("_work_notes_get")(h, "s")
    assert got == ["a", "b"]
    got.append("c")
    assert h._WORK_NOTES_BY_SID["s"] == ["a", "b"]
    assert _core("_work_notes_get")(h, "none") == []
    assert _core("_work_notes_get")(h, None) == []
    _core("_work_notes_reset")(h, "s")
    assert h._WORK_NOTES_BY_SID["s"] == []
    _core("_work_notes_reset")(h, None)
    assert h._WORK_NOTES_BY_SID[""] == []


def test_work_notes_errors_swallowed():
    h = H(_WORK_NOTES_BY_SID={}, _WORK_NOTES_LOCK=None)
    assert _core("_work_notes_get")(h, "s") == []
    assert _core("_work_notes_reset")(h, "s") is None
    assert h._WORK_NOTES_BY_SID == {}


# ---------------------------------------------------------------- resolve_model

def test_resolve_model():
    calls = []
    h = H(_models_map=lambda: dict(openai=dict(base="http://x/v1", key="ENVK")),
          _resolve_provider_key=lambda k: calls.append(k) or "resolved-" + k)
    f = _core("resolve_model")
    assert f(h, "openai/gpt-4/mini") == ("http://x/v1", "resolved-ENVK", "gpt-4/mini")
    assert calls == ["ENVK"]
    assert f(h, "unknown/m") is None
    assert f(h, "nomodel") is None
    assert f(h, "") is None
    assert f(h, None) is None


def test_resolve_model_missing_key_raises():
    h = H(_models_map=lambda: dict(p=dict(base="b")), _resolve_provider_key=lambda k: k)
    with pytest.raises(KeyError):
        _core("resolve_model")(h, "p/m")
