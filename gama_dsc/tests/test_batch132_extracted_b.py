"""Batch 132 group B: extracted helper functions (fakes/temp only)."""
import importlib
import inspect
import json
import os
import re
import sys
import tempfile
import threading
import types

import pytest

H = None


def _harness():
    global H
    if H is None:
        try:
            import gama_harness as m
            H = m
        except BaseException as e:  # pragma: no cover
            pytest.skip("gama_harness import failed: %r" % (e,))
    return H


# (name, module, wrapper args, wrapper-forwarded kwargs, wrapper defaults, eager AttributeError?)
SPECS = [
    ("_esc_finish", "gama_core.runtime.esc_finish", ({},), {"before_cost": None}, {"before_cost": None}, True),
    ("_profile", "gama_core.runtime.profile", (), {}, {}, True),
    ("_audit_last_hash", "gama_core.runtime.audit_last_hash", (), {}, {}, True),
    ("_sess_dir_update", "gama_core.sessions.sess_dir_update", ("s", "t"), {}, {}, True),
    ("_scope_text_for", "gama_core.tools.scope_text_for", ("s",), {"sid": "s"}, {"sid": ""}, True),
    ("_hook_events", "gama_core.hooks.hook_events", ({},), {}, {}, False),
    ("_mcp_scope", "gama_core.mcp.mcp_scope", ({},), {}, {}, False),
    ("_conv_mem_score", "gama_core.memory.conv_mem_score", ({}, ["a"]), {}, {}, False),
    ("_conv_mem_skip_sid", "gama_core.memory.conv_mem_skip_sid", ("s",), {}, {}, True),
    ("_ponuda_rabat_pct", "gama_core.business.ponuda_rabat_pct", ("t",), {}, {}, True),
    ("_qa_only_prompt_p1", "gama_core.agent.qa_only_prompt_p1", ("t",), {}, {}, True),
    ("_numbers_from_tools", "gama_core.validation.numbers_from_tools", ([],), {}, {}, True),
    ("_deadline_mark", "gama_core.runtime.deadline_mark", ("s",), {}, {}, True),
    ("_coding_tool_executed", "gama_core.validation.coding_tool_executed", ({},), {}, {}, True),
    ("_doc_request_explicit", "gama_core.text.doc_request_explicit", ("t",), {}, {}, True),
]
IDS = [s[0] for s in SPECS]
PKG_DEFAULTS = {"_esc_finish": {"before_cost": None}, "_scope_text_for": {"sid": ""}}


def _fake(**kw):
    return types.SimpleNamespace(**kw)


def _mod(path):
    return importlib.import_module(path)


def _fn(name):
    return getattr(_mod(dict((s[0], s[1]) for s in SPECS)[name]), name)


@pytest.mark.parametrize("name,path,args,fkw,defaults,eager", SPECS, ids=IDS)
def test_package_signature(name, path, args, fkw, defaults, eager):
    params = list(inspect.signature(getattr(_mod(path), name)).parameters.values())
    assert params[0].name == "harness"
    assert params[0].default is inspect._empty
    got = dict((p.name, p.default) for p in params if p.default is not inspect._empty)
    assert got == PKG_DEFAULTS.get(name, {})


@pytest.mark.parametrize("name,path,args,fkw,defaults,eager", SPECS, ids=IDS)
def test_wrapper_defaults_preserved(name, path, args, fkw, defaults, eager):
    w = inspect.signature(getattr(_harness(), name))
    got = dict((p.name, p.default) for p in w.parameters.values() if p.default is not inspect._empty)
    assert got == defaults
    assert "harness" not in w.parameters


@pytest.mark.parametrize("name,path,args,fkw,defaults,eager", SPECS, ids=IDS)
def test_wrapper_forwards_harness(name, path, args, fkw, defaults, eager, monkeypatch):
    h = _harness()
    alias = name + "_core"
    if not hasattr(h, alias) or getattr(getattr(h, name), "__name__", "") in ("<lambda>", "_pub_none", "_pub_false"):
        pytest.skip("%s gated under external profile" % name)
    seen = {}

    def rec(harness, *a, **k):
        seen["h"], seen["a"], seen["k"] = harness, a, k
        return "SENT"

    monkeypatch.setattr(h, alias, rec)
    assert getattr(h, name)(*args) == "SENT"
    assert seen["h"] is sys.modules[h.__name__]
    if name == "_scope_text_for":
        assert seen["a"] == () and seen["k"] == {"sid": "s"}  # wrapper promotes sid to keyword
    else:
        assert seen["a"] == args
        assert seen["k"] == fkw


@pytest.mark.parametrize("name,path,args,fkw,defaults,eager", SPECS, ids=IDS)
def test_wrapper_core_is_package_function(name, path, args, fkw, defaults, eager):
    h = _harness()
    alias = name + "_core"
    if not hasattr(h, alias):
        pytest.skip("core alias gated/absent")
    assert getattr(h, alias) is getattr(_mod(path), name)


@pytest.mark.parametrize("name,path,args,fkw,defaults,eager", SPECS, ids=IDS)
def test_bad_harness_attribute_error(name, path, args, fkw, defaults, eager):
    f = _fn(name)
    if eager:
        with pytest.raises(AttributeError):
            f(_fake(), *args)
    else:
        try:
            f(_fake(), *args)
        except AttributeError as e:  # pragma: no cover
            pytest.fail("unexpected AttributeError: %s" % e)


# ---------- _esc_finish ----------

def _esc_h(rid="r", maxc=1, maxu=0.5, used=1.0, spent=None):
    logs = []
    h = _fake(_ESC_SPENT=spent if spent is not None else {}, _esc_limits=lambda: (maxc, maxu),
              _esc_req_id=lambda: rid, _esc_used_usd=lambda: used,
              log=lambda m, lvl="info": logs.append((m, lvl)))
    return h, logs


def test_esc_finish_over_cap():
    f = _fn("_esc_finish")
    h, logs = _esc_h(used=2.0, maxu=0.5)
    out = f(h, {"a": 1}, before_cost=1.0)
    assert out["escalate_cost_usd"] == 1.0 and out["escalate_over_cap"] is True
    assert logs and logs[0][1] == "warn" and "ESCALATE_CAP_V1" in logs[0][0]


def test_esc_finish_under_cap_boundary_and_no_cap():
    f = _fn("_esc_finish")
    h, logs = _esc_h(used=1.5, maxu=0.5)
    out = f(h, {}, before_cost=1.0)
    assert out["escalate_cost_usd"] == 0.5 and "escalate_over_cap" not in out and not logs
    h, _ = _esc_h(used=9.0, maxu=0)
    assert "escalate_over_cap" not in f(h, {}, before_cost=0)


def test_esc_finish_before_from_spent_and_bad_before():
    f = _fn("_esc_finish")
    h, _ = _esc_h(rid="q", used=3.0, maxu=10, spent={"q": 2.0})
    assert f(h, {})["escalate_cost_usd"] == 1.0
    h, _ = _esc_h(rid="none", used=3.0, maxu=10)
    assert f(h, {})["escalate_cost_usd"] == 3.0
    assert f(h, {}, before_cost="junk")["escalate_cost_usd"] == 3.0
    h, _ = _esc_h(used=1.0, maxu=10)
    assert f(h, {}, before_cost=5.0)["escalate_cost_usd"] == 0.0


def test_esc_finish_non_dict_passthrough():
    h, _ = _esc_h()
    assert _fn("_esc_finish")(h, "text") == "text"
    assert _fn("_esc_finish")(h, None) is None


# ---------- _profile ----------

def _prof_h(ext=False, grant=False, owner=False, admin=False, tok=False, val=None, default="dflt",
            owner_raises=False):
    def owner_f():
        if owner_raises:
            raise RuntimeError("x")
        return owner
    return _fake(_CUR_TOKEN_V=_fake(get=lambda: "tok"), _PROFILE_V=_fake(val=val),
                 _external_profile=lambda: ext, _grant_active=lambda: grant,
                 _is_owner_token=lambda t: tok, _owner_token_ok=owner_f,
                 _profile_default=lambda: default, _token_admin_ok=lambda: admin)


def _raise(e=ValueError("x")):
    def f(*a, **k):
        raise e
    return f


def test_profile_branches():
    f = _fn("_profile")
    assert f(_prof_h(ext=True, grant=True, owner=True)) == "general"
    assert f(_prof_h(grant=True)) == "full"
    assert f(_prof_h(owner=True)) == "full"
    assert f(_prof_h(admin=True)) == "full"
    assert f(_prof_h(tok=True)) == "full"
    assert f(_prof_h(val="business")) == "business"
    assert f(_prof_h()) == "dflt"
    assert f(_prof_h(val="")) == "dflt"
    assert f(_prof_h(owner_raises=True, val="x")) == "x"


def test_profile_errors_general():
    h = _prof_h()
    h._profile_default = _raise()
    assert _fn("_profile")(h) == "general"
    h2 = _prof_h()
    h2._external_profile = _raise()
    assert _fn("_profile")(h2) == "general"


# ---------- _audit_last_hash ----------

def _audit_h(d):
    return _fake(DATA_DIR=d, json=json, os=os)


def _write_audit(d, lines):
    os.makedirs(os.path.join(d, "out"), exist_ok=True)
    with open(os.path.join(d, "out", "audit.jsonl"), "wb") as f:
        f.write(b"\n".join(lines) + b"\n")


def test_audit_last_hash_latest_valid():
    f = _fn("_audit_last_hash")
    a, b = "a" * 64, "b" * 64
    with tempfile.TemporaryDirectory() as d:
        _write_audit(d, [json.dumps({"hash": a}).encode(), json.dumps({"hash": b}).encode()])
        assert f(_audit_h(d)) == b
    with tempfile.TemporaryDirectory() as d:
        _write_audit(d, [json.dumps({"hash": a}).encode(), b"garbage", json.dumps({"hash": "short"}).encode(),
                         json.dumps({"x": 1}).encode()])
        assert f(_audit_h(d)) == a


def test_audit_last_hash_missing_or_empty_is_zero():
    f = _fn("_audit_last_hash")
    with tempfile.TemporaryDirectory() as d:
        assert f(_audit_h(d)) == "0" * 64
        _write_audit(d, [])
        assert f(_audit_h(d)) == "0" * 64
        _write_audit(d, [b"not json", json.dumps({"hash": 5}).encode()])
        assert f(_audit_h(d)) == "0" * 64


def test_audit_last_hash_large_file_tail_only():
    f = _fn("_audit_last_hash")
    a = "c" * 64
    with tempfile.TemporaryDirectory() as d:
        filler = [json.dumps({"hash": "d" * 64, "pad": "x" * 200}).encode() for _ in range(100)]
        _write_audit(d, [json.dumps({"hash": "e" * 64}).encode()] + filler + [json.dumps({"hash": a}).encode()])
        assert f(_audit_h(d)) == a


# ---------- _sess_dir_update ----------

def _sd_h():
    return _fake(_SESS_DIR={}, _re=re, os=os)


def test_sess_dir_update_file_and_dir():
    f = _fn("_sess_dir_update")
    with tempfile.TemporaryDirectory() as d:
        d = os.path.realpath(d)
        h = _sd_h()
        f(h, "s1", "edit %s/foo.py now" % d)
        assert h._SESS_DIR["s1"] == d
        sub = os.path.join(d, "sub")
        os.mkdir(sub)
        h2 = _sd_h()
        f(h2, None, "look in %s please" % sub)
        assert h2._SESS_DIR["default"] == sub


def test_sess_dir_update_noops():
    f = _fn("_sess_dir_update")
    h = _sd_h()
    assert f(h, "s", "no paths here") is None
    assert f(h, "s", None) is None
    assert f(h, "s", "/nonexistent_zz/a/b.txt") is None
    assert h._SESS_DIR == {}


# ---------- _scope_text_for ----------

def _scope_h(by=None, last=None, now=1000.0):
    return _fake(_CUR_TEXT_BY_SID=by or {}, _CUR_TEXT_LAST=last, time=_fake(time=lambda: now))


def test_scope_text_for_sid_record():
    f = _fn("_scope_text_for")
    assert f(_scope_h({"s": ("hello", 900.0)}), "s") == "hello"
    assert f(_scope_h({"s": ("hello", 600.0)}), "s") == ""
    assert f(_scope_h({"s": ("hello", 701.0)}), "s") == "hello"
    assert f(_scope_h({"s": ("hello", 700.0)}), "s") == ""


def test_scope_text_for_last_fallback():
    f = _fn("_scope_text_for")
    last = ("lasttxt", 990.0, "s")
    assert f(_scope_h(last=last), "s") == "lasttxt"
    assert f(_scope_h(last=last), "other") == ""
    assert f(_scope_h(last=last), "") == "lasttxt"
    assert f(_scope_h(last=("old", 900.0, "s")), "s") == ""
    assert f(_scope_h(), "s") == ""
    assert f(_scope_h(last=("bad",)), "s") == ""


# ---------- _hook_events ----------

def test_hook_events_with_fake_module(monkeypatch):
    f = _fn("_hook_events")
    emitted = []
    hk = types.ModuleType("gama_hooks")
    hk.EVENTS = ["a", "b"]
    hk.load_hooks = lambda: [{"n": 1}]
    hk.is_valid_event = lambda e: e in ("a", "b")
    hk.emit = lambda e, p: emitted.append((e, p)) or {"ok": True, "e": e}
    monkeypatch.setitem(sys.modules, "gama_hooks", hk)
    assert f(_fake(), None) == {"ok": True, "events": ["a", "b"], "hooks": [{"n": 1}]}
    assert f(_fake(), {"action": "emit", "event": "zz"}) == {"ok": False, "err": "unknown event: zz"}
    assert f(_fake(), {"action": "emit", "event": "a", "payload": {"k": 1}}) == {"ok": True, "e": "a"}
    assert emitted == [("a", {"k": 1})]
    assert f(_fake(), {"action": "emit", "event": "b"}) == {"ok": True, "e": "b"}
    assert emitted[-1] == ("b", {})
    assert f(_fake(), {"action": "Nope"}) == {"ok": False, "err": "unknown action: nope"}


def test_hook_events_error_swallowed(monkeypatch):
    hk = types.ModuleType("gama_hooks")
    hk.EVENTS = []
    hk.load_hooks = _raise(ValueError("boom" * 100))
    monkeypatch.setitem(sys.modules, "gama_hooks", hk)
    r = _fn("_hook_events")(_fake(), {})
    assert r["ok"] is False and r["err"].startswith("hook_events: boom") and len(r["err"]) <= 213


# ---------- _mcp_scope ----------

def test_mcp_scope_with_fake_module(monkeypatch):
    f = _fn("_mcp_scope")
    calls = []
    ms = types.ModuleType("gama_mcp_scopes")
    ms.list_scopes = lambda root: calls.append(("list", root)) or ["x"]
    ms.load = lambda root: calls.append(("load", root)) or {"pending": []}
    ms.approve = lambda root, name, scope: calls.append(("approve", root, name, scope)) or {"ok": True}
    monkeypatch.setitem(sys.modules, "gama_mcp_scopes", ms)
    assert f(_fake(), None) == {"ok": True, "scopes": ["x"]}
    assert f(_fake(), {"action": "SCOPES", "root": "/r"}) == {"ok": True, "scopes": ["x"]}
    assert f(_fake(), {"action": "pending", "root": "/r"}) == {"pending": []}
    assert f(_fake(), {"action": "approve", "name": "n"}) == {"ok": True}
    assert f(_fake(), {"action": "approve", "name": "n", "scope": "user", "root": "/q"}) == {"ok": True}
    assert calls == [("list", "."), ("list", "/r"), ("load", "/r"),
                     ("approve", ".", "n", "local"), ("approve", "/q", "n", "user")]
    assert f(_fake(), {"action": "bad"}) == {"ok": False, "err": "unknown action: bad"}


def test_mcp_scope_error_swallowed(monkeypatch):
    ms = types.ModuleType("gama_mcp_scopes")
    ms.list_scopes = _raise(OSError("denied"))
    monkeypatch.setitem(sys.modules, "gama_mcp_scopes", ms)
    assert _fn("_mcp_scope")(_fake(), {}) == {"ok": False, "err": "mcp_scope: denied"}


# ---------- _conv_mem_score ----------

def test_conv_mem_score():
    f = _fn("_conv_mem_score")
    h = _fake()
    assert f(h, {"u": "x"}, []) == 0
    assert f(h, {"u": "x"}, None) == 0
    assert f(h, {"u": "hello world", "a": ""}, ["hello"]) == 3
    assert f(h, {"u": "", "a": "hello"}, ["hello"]) == 2
    assert f(h, {"u": "hello", "a": "hello"}, ["hello"]) == 5
    assert f(h, {"u": "cat", "a": "cat"}, ["cat"]) == 3
    assert f(h, {"u": "cat", "a": ""}, ["cat"]) == 2
    assert f(h, {"u": "cat", "a": "cat"}, ["cat", "cat"]) == 3
    assert f(h, {"u": "HELLO cat", "a": None}, ["hello", "cat", "zzz"]) == 5
    assert f(h, {}, ["a"]) == 0


def test_conv_mem_score_errors_zero():
    f = _fn("_conv_mem_score")
    assert f(_fake(), None, ["a"]) == 0
    assert f(_fake(), {"u": "a"}, [None, 1]) == 0


# ---------- _conv_mem_skip_sid ----------

def _skip_h(bench=False, looks=False, bench_raises=False, looks_raises=False):
    def b(s):
        if bench_raises:
            raise RuntimeError("x")
        return bench

    def lk(s, t):
        if looks_raises:
            raise RuntimeError("x")
        return looks
    return _fake(_bench_sid_is=b, _looks_bench_sid=lk)


def test_conv_mem_skip_sid():
    f = _fn("_conv_mem_skip_sid")
    assert f(_skip_h(), "") is True
    assert f(_skip_h(), None) is True
    assert f(_skip_h(), "sub-1") is True
    assert f(_skip_h(), "web-1") is False
    assert f(_skip_h(bench=True), "web-1") is True
    assert f(_skip_h(looks=True), "web-1") is True
    assert f(_skip_h(bench_raises=True, looks_raises=True), "web-1") is False
    assert f(_skip_h(bench_raises=True, looks=True), "web-1") is True


# ---------- _ponuda_rabat_pct ----------

def _rab_h(agent_first=False):
    return _fake(_agent_first=lambda: agent_first, _re=re)


def test_ponuda_rabat_pct_parse():
    f = _fn("_ponuda_rabat_pct")
    h = _rab_h()
    assert f(h, "ponuda sa rabatom 10%") == 10.0
    assert f(h, "10% rabata") == 10.0
    assert f(h, "popust od 12,5 %") == 12.5
    assert f(h, "skonto 5") == 5.0
    assert f(h, "rabat 10") == 10.0
    assert f(h, "RABAT 20 %") == 20.0


def test_ponuda_rabat_pct_bounds_and_none():
    f = _fn("_ponuda_rabat_pct")
    h = _rab_h()
    assert f(h, "rabat 60%") == 60.0
    assert f(h, "rabat 61%") == 0.0
    assert f(h, "rabat 0%") == 0.0
    assert f(h, "bez popusta") == 0.0
    assert f(h, "") == 0.0
    assert f(h, None) == 0.0
    assert f(_rab_h(agent_first=True), "rabat 10%") is None


# ---------- _qa_only_prompt_p1 ----------

def test_qa_only_prompt_p1():
    f = _fn("_qa_only_prompt_p1")
    h = _fake(_re=re)
    assert f(h, "objasni mi razliku") is True
    assert f(h, "Dokaži da je ovo tačno") is True
    assert f(h, "analiziraj ovaj tekst i dodaj svoju provjeru") is True
    assert f(h, "objasni i popravi bug") is False
    assert f(h, "objasni pa dodaj endpoint u app.py") is False
    assert f(h, "objasni pa fix it") is False
    assert f(h, "napravi nešto") is False
    assert f(h, "") is False
    assert f(h, None) is False


# ---------- _numbers_from_tools ----------

def test_numbers_from_tools():
    f = _fn("_numbers_from_tools")
    h = _fake(_re=re, json=json)
    assert f(h, [{"out": "total 1.234,56 and 100"}, "skip", None, {"x": "12"}]) == {123456, 100}
    assert f(h, [{"n": 5, "m": 99}]) == set()
    assert f(h, []) == set()
    assert f(h, None) == set()
    assert f(h, [{"o": "1,000"}, {"o": "1.000"}]) == {1000}


def test_numbers_from_tools_errors_swallowed():
    f = _fn("_numbers_from_tools")
    h = _fake(_re=re, json=json)
    bad = {"x": object()}
    assert f(h, [bad]) == set()
    assert f(h, 5) == set()
    assert f(h, [{"a": "111"}, bad]) == {111}


# ---------- _deadline_mark ----------

def _dl_h(ttl=10.0, now=1000.0, data=None):
    return _fake(_DEADLINE_HIT=data if data is not None else {}, _DEADLINE_LOCK=threading.Lock(),
                 _DEADLINE_TTL=ttl, time=_fake(time=lambda: now))


def test_deadline_mark_basic():
    f = _fn("_deadline_mark")
    h = _dl_h()
    assert f(h, "s1") is None
    assert h._DEADLINE_HIT == {"s1": 1000.0}
    f(h, 7)
    assert h._DEADLINE_HIT["7"] == 1000.0
    for empty in ("", None, 0):
        hh = _dl_h()
        assert f(hh, empty) is None
        assert hh._DEADLINE_HIT == {}


def test_deadline_mark_prunes_old_and_caps():
    f = _fn("_deadline_mark")
    data = dict(("old%d" % i, 1.0) for i in range(1500))
    data.update(dict(("new%d" % i, 999.0) for i in range(600)))
    f(_dl_h(ttl=10.0, data=data), "fresh")
    assert len(data) == 601 and "fresh" in data and "old0" not in data and "new0" in data
    data2 = dict(("k%d" % i, 999.0) for i in range(2100))
    f(_dl_h(ttl=10.0, data=data2), "fresh")
    assert len(data2) == 2000 and "fresh" in data2 and "k0" not in data2


def test_deadline_mark_swallows_errors():
    h = _dl_h()
    h.time = _fake(time=_raise(RuntimeError("x")))
    assert _fn("_deadline_mark")(h, "s") is None
    assert h._DEADLINE_HIT == {}


# ---------- _coding_tool_executed ----------

def _code_h():
    return _fake(_CODING_MUT_TOOLS={"write_file", "edit"}, _CODING_TEST_RE=re.compile(r"pytest|npm test"), json=json)


def test_coding_tool_executed_true_cases():
    f = _fn("_coding_tool_executed")
    h = _code_h()
    assert f(h, {"trajectory": [{"tool": "Write_File", "ok": True}]}) is True
    assert f(h, {"trajectory": [{"name": "edit"}]}) is True
    assert f(h, {"trajectory": [{"tool": "bash", "args": {"cmd": "pytest -q"}}]}) is True
    assert f(h, {"trajectory": [{"tool": "run", "out": "npm test passed"}]}) is True
    assert f(h, {"trajectory": [{"tool": "shell", "result": "pytest"}]}) is True


def test_coding_tool_executed_false_cases():
    f = _fn("_coding_tool_executed")
    h = _code_h()
    assert f(h, {"trajectory": [{"tool": "write_file", "ok": False}]}) is False
    assert f(h, {"trajectory": [{"tool": "bash", "args": {"cmd": "ls"}}]}) is False
    assert f(h, {"trajectory": [{"tool": "read_file"}, "junk", None]}) is False
    assert f(h, {}) is False
    assert f(h, None) is False
    assert f(h, {"trajectory": None}) is False
    assert f(h, {"trajectory": 5}) is False


# ---------- _doc_request_explicit ----------

def _doc_h():
    return _fake(_DOC_EXPLICIT_RE=re.compile(r"\b(docx|pdf|word)\b"),
                 _DOC_MAKE_RE=re.compile(r"napisi dokument"),
                 _folda=lambda s: s.replace("š", "s"), _re=re)


def test_doc_request_explicit():
    f = _fn("_doc_request_explicit")
    h = _doc_h()
    assert f(h, "napravi PDF") is True
    assert f(h, "export as Word") is True
    assert f(h, "Napiši dokument o X") is True
    assert f(h, "treba mi tabela") is True
    assert f(h, "plan putovanja za ljeto") is True
    assert f(h, "sažetak") is True
    assert f(h, "koliko je 2+2") is False
    assert f(h, "") is False
    assert f(h, "   ") is False
    assert f(h, None) is False


def test_doc_request_explicit_errors_false():
    h = _doc_h()
    h._folda = _raise()
    assert _fn("_doc_request_explicit")(h, "pdf") is False
