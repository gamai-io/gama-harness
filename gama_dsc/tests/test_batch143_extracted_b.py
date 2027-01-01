"""Batch 143 group B: extracted functions -> gama_core packages (fake harness, no network/DB/mail)."""
import ast
import hashlib
import importlib
import inspect
import json as _json
import os
import re
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = ROOT / "gama_harness.py"

SPECS = [
    ("_core_eligible", "gama_core.agent.core_eligible"),
    ("_deadline_clear", "gama_core.runtime.deadline_clear"),
    ("_deferred_query_norm", "gama_core.text.deferred_query_norm"),
    ("_dev_have", "gama_core.tools.dev_have"),
    ("_ev_can_repair", "gama_core.validation.ev_can_repair"),
    ("_ev_has_edits", "gama_core.validation.ev_has_edits"),
    ("_eyes_secret", "gama_core.media.eyes_secret"),
    ("_fastio_shell_cached", "gama_core.runtime.fastio_shell_cached"),
    ("_fastio_shell_store", "gama_core.runtime.fastio_shell_store"),
    ("_fastpath_explicit_off", "gama_core.fastpath.fastpath_explicit_off"),
    ("_fc_check_write", "gama_core.validation.fc_check_write"),
    ("_fc_note_read", "gama_core.validation.fc_note_read"),
    ("_fc_note_write", "gama_core.validation.fc_note_write"),
    ("_file_sha16", "gama_core.storage.file_sha16"),
    ("_fleet_most_tok", "gama_core.integrations.fleet_most_tok"),
    ("_freeze_clear", "gama_core.runtime.freeze_clear"),
    ("_helper_available", "gama_core.tools.helper_available"),
    ("_intent_kind", "gama_core.agent.intent_kind"),
    ("_is_memory_write_intent", "gama_core.agent.is_memory_write_intent"),
    ("_is_pdf_file", "gama_core.media.is_pdf_file"),
    ("_is_sysfact", "gama_core.sessions.is_sysfact"),
    ("_journal_reset", "gama_core.storage.journal_reset"),
    ("_jr_path", "gama_core.storage.jr_path"),
    ("_language_lock_for", "gama_core.sessions.language_lock_for"),
    ("_last_test_set", "gama_core.sessions.last_test_set"),
    ("_mark_dead", "gama_core.runtime.mark_dead"),
    ("_mcp_cache_read", "gama_core.mcp.mcp_cache_read"),
    ("_mem_root", "gama_core.memory.mem_root"),
    ("_model_canonical", "gama_core.llm.model_canonical"),
    ("_model_fallback_mark", "gama_core.llm.model_fallback_mark"),
]

NODEF = object()
PARAMS = {
    "_core_eligible": [("text", NODEF)],
    "_deadline_clear": [("sid", NODEF)],
    "_deferred_query_norm": [("q", NODEF)],
    "_dev_have": [("name", NODEF)],
    "_ev_can_repair": [("sid", NODEF), ("n", 1)],
    "_ev_has_edits": [("sid", NODEF)],
    "_eyes_secret": [],
    "_fastio_shell_cached": [("cmd", NODEF), ("cwd", None)],
    "_fastio_shell_store": [("cmd", NODEF), ("out", NODEF), ("cwd", None)],
    "_fastpath_explicit_off": [],
    "_fc_check_write": [("sid", NODEF), ("path", NODEF), ("new_sha", None)],
    "_fc_note_read": [("sid", NODEF), ("path", NODEF), ("sha", None)],
    "_fc_note_write": [("sid", NODEF), ("path", NODEF), ("sha", None)],
    "_file_sha16": [("path", NODEF)],
    "_fleet_most_tok": [],
    "_freeze_clear": [("sid", NODEF)],
    "_helper_available": [],
    "_intent_kind": [("sid", None)],
    "_is_memory_write_intent": [("text", NODEF)],
    "_is_pdf_file": [("path", NODEF)],
    "_is_sysfact": [("text", NODEF)],
    "_journal_reset": [],
    "_jr_path": [("sid", NODEF)],
    "_language_lock_for": [("text", None), ("sid", None)],
    "_last_test_set": [("sid", NODEF), ("cmd", NODEF), ("ok", NODEF), ("rc", None)],
    "_mark_dead": [("tag", NODEF), ("ttl", 900)],
    "_mcp_cache_read": [],
    "_mem_root": [],
    "_model_canonical": [],
    "_model_fallback_mark": [("orig", NODEF), ("actual", None)],
}

_TREE = ast.parse(HARNESS_SRC.read_text(encoding="utf-8"))
_TOP_DEFS = {n.name: n for n in _TREE.body if isinstance(n, ast.FunctionDef)}


def _core(name):
    return getattr(importlib.import_module(dict(SPECS)[name]), name)


def H(**kw):
    return types.SimpleNamespace(**kw)


def _fake_mod(monkeypatch, name, **attrs):
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    monkeypatch.setitem(sys.modules, name, m)
    return m


def _break_mod(monkeypatch, name):
    monkeypatch.setitem(sys.modules, name, None)  # import -> ImportError


def _boom(*a, **k):
    raise RuntimeError("boom")


# ------------------------------------------------------------ wrappers / signature

@pytest.mark.parametrize("name,mod", SPECS)
def test_package_function_exists_and_signature(name, mod):
    fn = getattr(importlib.import_module(mod), name)
    sig = list(inspect.signature(fn).parameters.values())
    assert sig[0].name == "harness"
    rest = sig[1:]
    exp = PARAMS[name]
    assert [p.name for p in rest] == [e[0] for e in exp]
    for p, (_, d) in zip(rest, exp):
        if d is NODEF:
            assert p.default is inspect.Parameter.empty
        else:
            assert p.default == d


@pytest.mark.parametrize("name,mod", SPECS)
def test_harness_wrapper_forwards_module(name, mod):
    fdef = _TOP_DEFS.get(name)
    assert fdef is not None
    imports = [n for n in _TREE.body if isinstance(n, ast.ImportFrom) and n.module == mod]
    assert any(a.name == name and a.asname == name + "_core" for n in imports for a in n.names)
    body = [s for s in fdef.body if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))]
    assert len(body) == 1 and isinstance(body[0], ast.Return)
    call = body[0].value
    assert isinstance(call, ast.Call) and call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    nd = len(fdef.args.defaults)
    wdefs = {a.arg: ast.literal_eval(d) for a, d in zip(fdef.args.args[len(fdef.args.args) - nd:], fdef.args.defaults)}
    assert wdefs == {k: d for k, d in PARAMS[name] if d is not NODEF}
    assert [a.arg for a in fdef.args.args] == [k for k, _ in PARAMS[name]]


# ------------------------------------------------------------ _core_eligible

_CORE_RE = re.compile(r"(pdf|mail|git|mcp)", re.I)


@pytest.mark.parametrize("text,exp", [
    ("hello there", True), ("", False), ("   ", False), (None, False),
    ("send mail now", False), ("open PDF", False), ("kakvo je vrijeme", True),
])
def test_core_eligible(text, exp):
    assert _core("_core_eligible")(H(_CORE_EXCLUDE_RE=_CORE_RE), text) is exp


def test_core_eligible_bad_harness():
    with pytest.raises(AttributeError):
        _core("_core_eligible")(H(), "x")


# ------------------------------------------------------------ _deadline_clear / _freeze_clear

def test_deadline_clear():
    d = {"s1": 1, "": 2}
    h = H(_DEADLINE_HIT=d, _DEADLINE_LOCK=threading.Lock())
    f = _core("_deadline_clear")
    assert f(h, "s1") is None and "s1" not in d
    f(h, None)
    assert d == {}
    f(h, "missing")


def test_deadline_clear_errors():
    with pytest.raises(AttributeError):
        _core("_deadline_clear")(H(), "s")
    _core("_deadline_clear")(H(_DEADLINE_HIT={}, _DEADLINE_LOCK=None), "s")


def test_freeze_clear():
    d = {"s1": 1, "": 2}
    h = H(_FROZEN=d, _FROZEN_LOCK=threading.Lock())
    f = _core("_freeze_clear")
    f(h, "s1")
    assert d == {"": 2}
    f(h, None)
    assert d == {}
    with pytest.raises(AttributeError):
        f(H(_FROZEN={}), "s")
    f(H(_FROZEN={}, _FROZEN_LOCK=object()), "s")


# ------------------------------------------------------------ _deferred_query_norm

@pytest.mark.parametrize("q,exp", [
    ("sql_query", "sql query"), ("  web_search_x ", "web search x"),
    ("already spaced_x", "already spaced_x"), ("plain", "plain"),
    ("", ""), (None, ""), (123, "123"),
])
def test_deferred_query_norm(q, exp):
    assert _core("_deferred_query_norm")(H(), q) == exp


# ------------------------------------------------------------ _dev_have

def test_dev_have():
    f = _core("_dev_have")
    assert f(H(), "sh") is True
    assert f(H(), "definitely_not_a_binary_xyz_143") is False
    assert f(H(), "") is False


def test_dev_have_which_error(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", _boom)
    assert _core("_dev_have")(H(), "sh") is False


# ------------------------------------------------------------ _ev_can_repair / _ev_has_edits

def test_ev_can_repair(monkeypatch):
    seen = []
    _fake_mod(monkeypatch, "gama_evidence", can_repair=lambda s, n: seen.append((s, n)) or False)
    f = _core("_ev_can_repair")
    assert f(H(), "s") is False
    assert seen == [("s", 1)]
    f(H(), "s", 3)
    assert seen[-1] == ("s", 3)


def test_ev_can_repair_errors_default_true(monkeypatch):
    _fake_mod(monkeypatch, "gama_evidence", can_repair=_boom)
    assert _core("_ev_can_repair")(H(), "s") is True
    _break_mod(monkeypatch, "gama_evidence")
    assert _core("_ev_can_repair")(H(), "s") is True


def test_ev_has_edits(monkeypatch):
    _fake_mod(monkeypatch, "gama_evidence", get=lambda s: {"sid": s}, has_edits=lambda e: e["sid"] == "yes")
    f = _core("_ev_has_edits")
    assert f(H(), "yes") is True
    assert f(H(), "no") is False


def test_ev_has_edits_errors_default_false(monkeypatch):
    _break_mod(monkeypatch, "gama_evidence")
    assert _core("_ev_has_edits")(H(), "s") is False
    _fake_mod(monkeypatch, "gama_evidence", get=_boom, has_edits=lambda e: True)
    assert _core("_ev_has_edits")(H(), "s") is False


# ------------------------------------------------------------ _eyes_secret

def test_eyes_secret(monkeypatch):
    eph = b"ephemeral"
    monkeypatch.delenv("GAMA_EYES_SECRET", raising=False)
    f = _core("_eyes_secret")
    assert f(H(CONFIG={}, _EYES_EPHEMERAL_SECRET=eph, os=os)) == eph
    assert f(H(CONFIG={"token": "tok"}, _EYES_EPHEMERAL_SECRET=eph, os=os)) == b"tok"
    monkeypatch.setenv("GAMA_EYES_SECRET", "envsec")
    assert f(H(CONFIG={"token": "tok"}, _EYES_EPHEMERAL_SECRET=eph, os=os)) == b"envsec"
    monkeypatch.setenv("GAMA_EYES_SECRET", "čšž")
    assert f(H(CONFIG={}, _EYES_EPHEMERAL_SECRET=eph, os=os)) == "čšž".encode("utf-8")


def test_eyes_secret_errors():
    eph = b"e"
    f = _core("_eyes_secret")
    with pytest.raises(AttributeError):
        f(H(CONFIG={}, os=os))
    assert f(H(CONFIG=None, _EYES_EPHEMERAL_SECRET=eph, os=types.SimpleNamespace(environ={}))) == eph


# ------------------------------------------------------------ _fastio_shell_*

def test_fastio_shell_cached(monkeypatch):
    calls = []
    _fake_mod(monkeypatch, "gama_fastio", shell_cached=lambda c, cwd=None: calls.append((c, cwd)) or "OUT")
    f = _core("_fastio_shell_cached")
    assert f(H(), "ls") == "OUT"
    assert f(H(), "ls", cwd="/tmp") == "OUT"
    assert calls == [("ls", None), ("ls", "/tmp")]


def test_fastio_shell_cached_errors(monkeypatch):
    _break_mod(monkeypatch, "gama_fastio")
    assert _core("_fastio_shell_cached")(H(), "ls") is None
    _fake_mod(monkeypatch, "gama_fastio", shell_cached=_boom)
    assert _core("_fastio_shell_cached")(H(), "ls") is None


def test_fastio_shell_store(monkeypatch):
    calls = []
    _fake_mod(monkeypatch, "gama_fastio", shell_store=lambda c, o, cwd=None: calls.append((c, o, cwd)))
    f = _core("_fastio_shell_store")
    assert f(H(), "ls", "out") is None
    f(H(), "ls", None, cwd="/x")
    assert calls == [("ls", "out", None), ("ls", "", "/x")]


def test_fastio_shell_store_errors(monkeypatch):
    _break_mod(monkeypatch, "gama_fastio")
    assert _core("_fastio_shell_store")(H(), "a", "b") is None
    _fake_mod(monkeypatch, "gama_fastio", shell_store=_boom)
    assert _core("_fastio_shell_store")(H(), "a", "b") is None


# ------------------------------------------------------------ _fastpath_explicit_off

def test_fastpath_explicit_off():
    f = _core("_fastpath_explicit_off")
    tl = threading.local()
    h = H(_TL_FAST=tl)
    assert f(h) is False
    tl.off = True
    assert f(h) is True
    tl.off = 1
    assert f(h) is False
    tl.off = False
    assert f(h) is False
    with pytest.raises(AttributeError):
        f(H())


# ------------------------------------------------------------ _fc_*

def _fc_h():
    return H(_fc_sid=lambda s: "sid:" + str(s), _fc_empty_check=lambda: {"empty": True})


def test_fc_check_write(monkeypatch):
    seen = []
    _fake_mod(monkeypatch, "gama_file_conflict",
              check_write=lambda s, p, new_sha=None: seen.append((s, p, new_sha)) or {"ok": 1})
    f = _core("_fc_check_write")
    assert f(_fc_h(), "a", "/p") == {"ok": 1}
    f(_fc_h(), "a", "/p", new_sha="abc")
    assert seen == [("sid:a", "/p", None), ("sid:a", "/p", "abc")]


def test_fc_check_write_fallback_and_errors(monkeypatch):
    _break_mod(monkeypatch, "gama_file_conflict")
    assert _core("_fc_check_write")(_fc_h(), "a", "/p") == {"empty": True}
    with pytest.raises(AttributeError):
        _core("_fc_check_write")(H(_fc_sid=lambda s: s), "a", "/p")
    with pytest.raises(AttributeError):
        _core("_fc_check_write")(H(_fc_empty_check=lambda: 1), "a", "/p")


def test_fc_note_read_write(monkeypatch):
    seen = []
    _fake_mod(monkeypatch, "gama_file_conflict",
              note_read=lambda s, p, sha=None: seen.append(("r", s, p, sha)) or "R",
              note_write=lambda s, p, sha=None: seen.append(("w", s, p, sha)) or "W")
    assert _core("_fc_note_read")(_fc_h(), "a", "/p") == "R"
    assert _core("_fc_note_read")(_fc_h(), "a", "/p", sha="x") == "R"
    assert _core("_fc_note_write")(_fc_h(), "b", "/q", sha="y") == "W"
    assert seen == [("r", "sid:a", "/p", None), ("r", "sid:a", "/p", "x"), ("w", "sid:b", "/q", "y")]


@pytest.mark.parametrize("name", ["_fc_note_read", "_fc_note_write"])
def test_fc_note_errors(monkeypatch, name):
    _break_mod(monkeypatch, "gama_file_conflict")
    assert _core(name)(_fc_h(), "a", "/p") is None
    with pytest.raises(AttributeError):
        _core(name)(H(), "a", "/p")
    assert _core(name)(H(_fc_sid=_boom), "a", "/p") is None


# ------------------------------------------------------------ _file_sha16

def test_file_sha16(tmp_path):
    p = tmp_path / "f.bin"
    p.write_bytes(b"hello")
    f = _core("_file_sha16")
    h = H(hashlib=hashlib)
    assert f(h, str(p)) == hashlib.sha256(b"hello").hexdigest()[:16]
    assert len(f(h, str(p))) == 16
    p.write_bytes(b"")
    assert f(h, str(p)) == hashlib.sha256(b"").hexdigest()[:16]
    assert f(h, str(tmp_path / "nope")) == ""
    assert f(h, str(tmp_path)) == ""
    with pytest.raises(AttributeError):
        f(H(), str(p))


# ------------------------------------------------------------ _fleet_most_tok

def test_fleet_most_tok(monkeypatch):
    for k in ("GAMA_MOST_TOKEN", "GAMA_HC_TOKEN", "GAMA_HARNESS_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    f = _core("_fleet_most_tok")
    assert f(H(CONFIG={}, os=os)) == ""
    assert f(H(CONFIG={"token": " t "}, os=os)) == "t"
    assert f(H(CONFIG={"hc_tok": "hc", "token": "t"}, os=os)) == "hc"
    monkeypatch.setenv("GAMA_HARNESS_TOKEN", "h3")
    assert f(H(CONFIG={"hc_tok": "hc"}, os=os)) == "h3"
    monkeypatch.setenv("GAMA_HC_TOKEN", "h2")
    assert f(H(CONFIG={}, os=os)) == "h2"
    monkeypatch.setenv("GAMA_MOST_TOKEN", "  h1 ")
    assert f(H(CONFIG={}, os=os)) == "h1"
    monkeypatch.setenv("GAMA_MOST_TOKEN", "   ")
    assert f(H(CONFIG={}, os=os)) == "h2"


def test_fleet_most_tok_bad():
    with pytest.raises(AttributeError):
        _core("_fleet_most_tok")(H(os=os))


# ------------------------------------------------------------ _helper_available

def test_helper_available(monkeypatch):
    f = _core("_helper_available")
    _fake_mod(monkeypatch, "gama_helper_client", available=lambda: 1)
    assert f(H()) is True
    _fake_mod(monkeypatch, "gama_helper_client", available=lambda: 0)
    assert f(H()) is False
    _fake_mod(monkeypatch, "gama_helper_client", available=_boom)
    assert f(H()) is False
    _break_mod(monkeypatch, "gama_helper_client")
    assert f(H()) is False


# ------------------------------------------------------------ _intent_kind

def test_intent_kind():
    f = _core("_intent_kind")
    assert f(H(_intent_get=lambda sid: {"kind": "code"}), "s") == "code"
    assert f(H(_intent_get=lambda sid: None), "s") == ""
    assert f(H(_intent_get=lambda sid: {"kind": None}), "s") == ""
    seen = []
    f(H(_intent_get=lambda sid: seen.append(sid)))
    assert seen == [None]
    assert f(H(_intent_get=_boom), "s") == ""
    with pytest.raises(AttributeError):
        f(H(), "s")


# ------------------------------------------------------------ _is_memory_write_intent / _is_sysfact

_MEM_RE = re.compile(r"^\s*(?:zapamti|zapisi|zabiljezi|memorisi|upamti)(?:\s+mi)?\b", re.I)


@pytest.mark.parametrize("t,exp", [
    ("zapamti da volim kavu", True), ("  Zapamti mi ovo", True), ("UPAMTI", True),
    ("zapamtiti", False), ("sta si zapamtio", False), ("", False), (None, False),
])
def test_is_memory_write_intent(t, exp):
    assert _core("_is_memory_write_intent")(H(_MEM_WRITE_RE=_MEM_RE), t) is exp


def test_is_memory_write_intent_errors():
    f = _core("_is_memory_write_intent")
    with pytest.raises(AttributeError):
        f(H(), "x")
    assert f(H(_MEM_WRITE_RE=None), "x") is False


_SYS_RE = re.compile(r"(?i)(ko si|identitet|\bremote\b)")


@pytest.mark.parametrize("t,exp", [
    ("ko si ti", True), ("status REMOTE", True), ("nista", False), ("", False), (None, False),
    ("ko si " + "x" * 80, False),
])
def test_is_sysfact(t, exp):
    assert _core("_is_sysfact")(H(_SYSFACT_RE=_SYS_RE), t) is exp


def test_is_sysfact_boundary_and_errors():
    f = _core("_is_sysfact")
    t80 = "ko si" + "y" * 75
    assert len(t80) == 80 and f(H(_SYSFACT_RE=_SYS_RE), t80) is True
    assert f(H(_SYSFACT_RE=_SYS_RE), t80 + "y") is False
    with pytest.raises(AttributeError):
        f(H(), "x")
    assert f(H(_SYSFACT_RE=None), "x") is False


# ------------------------------------------------------------ _is_pdf_file

def test_is_pdf_file(tmp_path):
    f = _core("_is_pdf_file")
    p = tmp_path / "a.pdf"
    p.write_bytes(b"%PDF-1.4 rest")
    assert f(H(), p) is True
    assert f(H(), str(p)) is True
    q = tmp_path / "b.txt"
    q.write_bytes(b"%PD")
    assert f(H(), str(q)) is False
    q.write_bytes(b"")
    assert f(H(), str(q)) is False
    assert f(H(), str(tmp_path / "missing")) is False
    assert f(H(), str(tmp_path)) is False


# ------------------------------------------------------------ _journal_reset

def test_journal_reset():
    j = types.SimpleNamespace(lock=threading.Lock(), items=[1, 2, 3])
    f = _core("_journal_reset")
    assert f(H(_EDIT_JOURNAL=j)) is None
    assert j.items == []
    f(H(_EDIT_JOURNAL=types.SimpleNamespace(items=[1])))
    with pytest.raises(AttributeError):
        f(H())


# ------------------------------------------------------------ _jr_path

def test_jr_path(tmp_path):
    f = _core("_jr_path")
    h = H(_JR_DIR=str(tmp_path), _re=re, os=os, _safe_sid=lambda s: s)
    assert f(h, "abc") == os.path.join(str(tmp_path), "abc.jsonl")
    assert f(h, None) == os.path.join(str(tmp_path), "anon.jsonl")
    assert f(h, "") == os.path.join(str(tmp_path), "anon.jsonl")


def test_jr_path_fallback_sanitizes(tmp_path):
    f = _core("_jr_path")
    h = H(_JR_DIR=str(tmp_path), _re=re, os=os, _safe_sid=_boom)
    assert f(h, "a/b c") == os.path.join(str(tmp_path), "a_b_c.jsonl")
    assert f(h, "../x") == os.path.join(str(tmp_path), ".._x.jsonl")
    with pytest.raises(AttributeError):
        f(H(_re=re, os=os, _safe_sid=_boom), "s")


# ------------------------------------------------------------ _language_lock_for

def test_language_lock_for(monkeypatch):
    seen = []
    _fake_mod(monkeypatch, "gama_lang", lock=lambda l: "LOCK:" + str(l))
    h = H(_lang_of_text=lambda t, sid=None: seen.append((t, sid)) or "hr")
    f = _core("_language_lock_for")
    assert f(h) == "LOCK:hr"
    assert f(h, "tekst", sid="s1") == "LOCK:hr"
    assert seen == [(None, None), ("tekst", "s1")]


def test_language_lock_for_errors(monkeypatch):
    f = _core("_language_lock_for")
    _break_mod(monkeypatch, "gama_lang")
    assert f(H(_lang_of_text=lambda t, sid=None: "en")) == ""
    _fake_mod(monkeypatch, "gama_lang", lock=lambda l: "X")
    assert f(H(_lang_of_text=_boom)) == ""
    with pytest.raises(AttributeError):
        f(H())


# ------------------------------------------------------------ _last_test_set

def test_last_test_set():
    d = {}
    h = H(_LAST_TEST=d, _LAST_TEST_LOCK=threading.Lock(), time=types.SimpleNamespace(time=lambda: 42.0))
    f = _core("_last_test_set")
    assert f(h, "s", "pytest -q", 1) is None
    assert d["s"] == {"cmd": "pytest -q", "ok": True, "rc": None, "ts": 42.0}
    f(h, None, None, 0, rc=3)
    assert d[""] == {"cmd": "", "ok": False, "rc": 3, "ts": 42.0}
    f(h, "long", "x" * 500, True)
    assert len(d["long"]["cmd"]) == 200


def test_last_test_set_errors():
    f = _core("_last_test_set")
    with pytest.raises(AttributeError):
        f(H(_LAST_TEST={}, _LAST_TEST_LOCK=threading.Lock()), "s", "c", 1)
    f(H(_LAST_TEST={}, _LAST_TEST_LOCK=None, time=time), "s", "c", 1)


# ------------------------------------------------------------ _mark_dead

def test_mark_dead():
    d = {}
    h = H(_DEAD=d, _DEAD_LOCK=threading.Lock(), time=types.SimpleNamespace(time=lambda: 100.0))
    f = _core("_mark_dead")
    assert f(h, "prov") is None
    assert d["prov"] == 1000.0
    f(h, "p2", ttl=5)
    assert d["p2"] == 105.0
    f(h, "p3", 0)
    assert d["p3"] == 100.0


def test_mark_dead_errors():
    f = _core("_mark_dead")
    with pytest.raises(AttributeError):
        f(H(_DEAD={}, _DEAD_LOCK=threading.Lock()), "t")
    f(H(_DEAD={}, _DEAD_LOCK=None, time=time), "t")
    f(H(_DEAD={}, _DEAD_LOCK=threading.Lock(), time=time), "t", ttl="bad")


# ------------------------------------------------------------ _mcp_cache_read

def test_mcp_cache_read(tmp_path):
    f = _core("_mcp_cache_read")
    p = tmp_path / "c.json"
    p.write_text(_json.dumps([{"n": 1}]))
    assert f(H(_MCP_CACHE_F=str(p), json=_json)) == [{"n": 1}]
    p.write_text("null")
    assert f(H(_MCP_CACHE_F=str(p), json=_json)) == []
    p.write_text("[]")
    assert f(H(_MCP_CACHE_F=str(p), json=_json)) == []
    p.write_text("{not json")
    assert f(H(_MCP_CACHE_F=str(p), json=_json)) == []
    assert f(H(_MCP_CACHE_F=str(tmp_path / "none"), json=_json)) == []
    with pytest.raises(AttributeError):
        f(H(json=_json))


# ------------------------------------------------------------ _mem_root

def test_mem_root(monkeypatch, tmp_path):
    f = _core("_mem_root")
    monkeypatch.setenv("GAMA_MEMORY_ROOT", str(tmp_path))
    assert f(H(_GAMA_AGENTS_DIR="/ag", os=os)) == str(tmp_path)
    monkeypatch.delenv("GAMA_MEMORY_ROOT")
    assert f(H(_GAMA_AGENTS_DIR="/ag", os=os)) == os.path.expanduser("~/.agents/memory")
    monkeypatch.setenv("GAMA_MEMORY_ROOT", "")
    assert f(H(_GAMA_AGENTS_DIR="/ag", os=os)) == os.path.expanduser("~/.agents/memory")


def test_mem_root_fallback_and_errors():
    f = _core("_mem_root")
    assert f(H(_GAMA_AGENTS_DIR="/ag", os=types.SimpleNamespace())) == "/ag/memory"
    with pytest.raises(AttributeError):
        f(H(os=os))


# ------------------------------------------------------------ _model_canonical

@pytest.mark.parametrize("cfg,exp", [
    ({}, "deepseek-flash"),
    ({"model": "m1"}, "m1"),
    ({"model": "m1", "model_canonical": " mc "}, "mc"),
    ({"model": "   "}, "deepseek-flash"),
    ({"model_canonical": "", "model": "m2"}, "m2"),
])
def test_model_canonical(cfg, exp):
    assert _core("_model_canonical")(H(CONFIG=cfg)) == exp


def test_model_canonical_errors():
    assert _core("_model_canonical")(H(CONFIG=None)) == "deepseek-flash"
    with pytest.raises(AttributeError):
        _core("_model_canonical")(H())


# ------------------------------------------------------------ _model_fallback_mark

class _Var:
    def __init__(self):
        self.v = None

    def set(self, x):
        self.v = x


def test_model_fallback_mark():
    var = _Var()
    h = H(_MODEL_FALLBACK_V=var, _model_fallback_target=lambda: "tgt")
    f = _core("_model_fallback_mark")
    assert f(h, "orig") is None
    assert var.v == {"from": "orig", "to": "tgt"}
    f(h, "a", "b")
    assert var.v == {"from": "a", "to": "b"}
    f(h, None, "")
    assert var.v == {"from": "", "to": "tgt"}


def test_model_fallback_mark_errors():
    f = _core("_model_fallback_mark")
    with pytest.raises(AttributeError):
        f(H(_MODEL_FALLBACK_V=_Var()), "o")
    with pytest.raises(AttributeError):
        f(H(_model_fallback_target=lambda: "t"), "o")
    f(H(_MODEL_FALLBACK_V=None, _model_fallback_target=lambda: "t"), "o")
    f(H(_MODEL_FALLBACK_V=_Var(), _model_fallback_target=_boom), "o")
