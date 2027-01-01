"""Batch 134 group B: extracted functions -> gama_core packages (fake harness, no network/DB)."""
import ast
import importlib
import inspect
import json as _json
import os
import re
import sys
import threading
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = ROOT / "gama_harness.py"

SPECS = [
    ("_retry_after_s", "gama_core.llm.retry_after_s"),
    ("_req_end", "gama_core.runtime.req_end"),
    ("_busy_release_once_factory", "gama_core.runtime.busy_release_once_factory"),
    ("_ui_rev", "gama_core.runtime.ui_rev"),
    ("_harbor_bridge_active", "gama_core.mcp.harbor_bridge_active"),
    ("_toolset_begin", "gama_core.agent.toolset_begin"),
    ("_toolset_allowed", "gama_core.agent.toolset_allowed"),
    ("_interop", "gama_core.integrations.interop"),
    ("_fix_timeout_cd", "gama_core.text.fix_timeout_cd"),
    ("_subagent_spend_add", "gama_core.sessions.subagent_spend_add"),
    ("_conv_mem_rewrite_locked", "gama_core.memory.conv_mem_rewrite_locked"),
    ("_ponuda_drop_req", "gama_core.business.ponuda_drop_req"),
    ("_ponuda_hist_recent", "gama_core.business.ponuda_hist_recent"),
    ("_tests_edit_requested", "gama_core.validation.tests_edit_requested"),
    ("_deadline_hit", "gama_core.runtime.deadline_hit"),
]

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


def _folda(s):
    return s


def H(**kw):
    return types.SimpleNamespace(**kw)


# ---------- import / wrapper forwarding ----------

@pytest.mark.parametrize("name,mod", SPECS)
def test_package_function_importable_and_takes_harness(name, mod):
    assert list(inspect.signature(_core(name, mod)).parameters)[0] == "harness"


@pytest.mark.parametrize("name,mod", SPECS)
def test_harness_imports_core_alias(name, mod):
    assert "from %s import %s as %s_core" % (mod, name, name) in _SRC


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
          name + "_core": rec}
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
    assert inspect.signature(C("_retry_after_s")).parameters["default"].default is None
    assert inspect.signature(C("_harbor_bridge_active")).parameters["sid"].default is None
    assert inspect.signature(C("_ponuda_hist_recent")).parameters["n"].default == 2
    assert inspect.signature(C("_deadline_hit")).parameters["sid"].default is None


@pytest.mark.parametrize("name", [s[0] for s in SPECS])
def test_bad_harness_eager_attribute_error(name):
    fn = C(name)
    nreq = len([p for p in list(inspect.signature(fn).parameters.values())[1:]
                if p.default is p.empty])
    with pytest.raises(AttributeError):
        fn(H(), *([None] * nreq))


# ---------- _retry_after_s ----------

class Resp:
    def __init__(self, headers):
        self.headers = headers


def _ra(resp, default=None, cap=60, now=1000.0):
    h = H(_prov_ra_max=lambda: cap, time=H(time=lambda: now))
    return C("_retry_after_s")(h, resp, default=default)


def test_retry_after_seconds():
    assert _ra(Resp({"Retry-After": "7"})) == 7.0
    assert _ra(Resp({"retry-after": " 2.5 "})) == 2.5


def test_retry_after_cap_and_negative():
    assert _ra(Resp({"Retry-After": "9999"}), cap=30) == 30.0
    assert _ra(Resp({"Retry-After": "-5"})) == 0.0


def test_retry_after_missing_returns_default():
    assert _ra(Resp({}), default=3) == 3
    assert _ra(Resp(None), default=4) == 4
    assert _ra(object(), default=5) == 5
    assert _ra(Resp({})) is None


def test_retry_after_garbage_returns_default():
    assert _ra(Resp({"Retry-After": "not a date"}), default=9) == 9


def test_retry_after_http_date():
    import email.utils as eu
    d = eu.formatdate(1030.0, usegmt=True)
    assert _ra(Resp({"Retry-After": d}), now=1000.0, cap=100) == pytest.approx(30.0)
    assert _ra(Resp({"Retry-After": d}), now=2000.0) == 0.0


# ---------- _req_end ----------

def _reqh(active, now=100.0):
    logs = []
    return H(_REQ_ACTIVE=active, _REQ_LOCK=threading.Lock(), log=logs.append,
             time=H(time=lambda: now)), logs


def test_req_end_pops_and_logs_slow():
    h, logs = _reqh({"r1": {"start_ts": 90.0, "method": "GET", "path": "/x"}})
    C("_req_end")(h, "r1")
    assert "r1" not in h._REQ_ACTIVE
    assert logs == ["SLOW_REQ GET /x 10000ms"]


def test_req_end_fast_no_log():
    h, logs = _reqh({"r1": {"start_ts": 99.0}})
    C("_req_end")(h, "r1")
    assert logs == [] and not h._REQ_ACTIVE


def test_req_end_unknown_rid_and_bad_record():
    h, logs = _reqh({"r": {"start_ts": "bad"}})
    C("_req_end")(h, "zzz")
    assert "r" in h._REQ_ACTIVE and logs == []
    C("_req_end")(h, "r")
    assert logs == []


def test_req_end_swallows_log_errors():
    h, _ = _reqh({"r": {"start_ts": 0}})
    h.log = lambda m: 1 / 0
    C("_req_end")(h, "r")


# ---------- _busy_release_once_factory ----------

def test_busy_release_once():
    h = H(BUSY=[3], _BUSY_ACT=[0], _BUSY_LOCK=threading.Lock(), threading=threading,
          time=H(time=lambda: 42.0))
    rel = C("_busy_release_once_factory")(h)
    assert rel() is True
    assert rel() is False
    assert h.BUSY == [2] and h._BUSY_ACT == [42.0]


def test_busy_release_floor_zero_and_independent():
    h = H(BUSY=[0], _BUSY_ACT=[0], _BUSY_LOCK=threading.Lock(), threading=threading,
          time=H(time=lambda: 1.0))
    r1 = C("_busy_release_once_factory")(h)
    r2 = C("_busy_release_once_factory")(h)
    assert r1() and r2()
    assert h.BUSY == [0]


# ---------- _ui_rev ----------

def test_ui_rev_stable_and_changes(tmp_path):
    h = H(_UI_DIR=str(tmp_path), os=os)
    a = C("_ui_rev")(h)
    assert len(a) == 16 and a == C("_ui_rev")(h)
    (tmp_path / "app.js").write_text("x")
    b = C("_ui_rev")(h)
    assert b != a and len(b) == 16
    (tmp_path / "app.js").write_text("xyz")
    assert C("_ui_rev")(h) != b


def test_ui_rev_bad_os_still_digest(tmp_path):
    h = H(_UI_DIR=str(tmp_path), os=None)
    assert len(C("_ui_rev")(h)) == 16


# ---------- _harbor_bridge_active ----------

class V:
    def __init__(self, v=None):
        self.v = v

    def get(self):
        return self.v


def _hb(mode=False, br="", cur="", anysid="", by=None):
    return H(_CUR_SID_V=V(cur), _HARBOR_BRIDGE_BY_SID=by or {},
             _HARBOR_BRIDGE_MODE_V=V(mode), _HARBOR_BRIDGE_V=V(br),
             _cur_sid_any=lambda: anysid)


def test_harbor_mode_and_bridge():
    f = C("_harbor_bridge_active")
    assert f(_hb(mode=True)) is True
    assert f(_hb(br=" x ")) is True
    assert f(_hb(br="  ")) is False
    assert f(_hb()) is False


def test_harbor_sid_variants():
    f = C("_harbor_bridge_active")
    assert f(_hb(), sid="harbor-1") is True
    assert f(_hb(anysid="harbor-z")) is True
    assert f(_hb(cur="harbor-c")) is True
    assert f(_hb(by={"s1": "b"}), sid="s1") is True
    assert f(_hb(by={"s1": " "}), sid="s1") is False
    assert f(_hb(), sid="other") is False


def test_harbor_errors_return_false():
    h = _hb()
    h._cur_sid_any = lambda: 1 / 0
    assert C("_harbor_bridge_active")(h) is False


# ---------- _toolset_begin / _toolset_allowed ----------

def _parse(spec):
    if not spec:
        return None, []
    names = set(spec) if isinstance(spec, (list, tuple, set)) else set(str(spec).split(","))
    return {n for n in names if n != "bogus"}, [n for n in names if n == "bogus"]


def test_toolset_begin_sets_state():
    tls = types.SimpleNamespace()
    last = {}
    h = H(_TOOLSET_LAST=last, _TOOLSPEC_TLS=tls, _toolset_parse=_parse,
          time=H(time=lambda: 123.7))
    names, unknown = C("_toolset_begin")(h, ["b", "a", "bogus"])
    assert names == {"a", "b"} and unknown == ["bogus"]
    assert tls.names == names and tls.unknown == unknown and tls.raw == ["b", "a", "bogus"]
    assert last["names"] == ["a", "b"] and last["ts"] == 123
    assert last["spec"] == ["b", "a", "bogus"] and isinstance(last["spec"], list)


def test_toolset_begin_empty_spec():
    tls = types.SimpleNamespace()
    last = {}
    h = H(_TOOLSET_LAST=last, _TOOLSPEC_TLS=tls, _toolset_parse=_parse,
          time=H(time=lambda: 5))
    assert C("_toolset_begin")(h, "") == (None, [])
    assert last["names"] == [] and last["spec"] == ""


def test_toolset_begin_tuple_spec_listified():
    last = {}
    h = H(_TOOLSET_LAST=last, _TOOLSPEC_TLS=types.SimpleNamespace(), _toolset_parse=_parse,
          time=H(time=lambda: 5))
    C("_toolset_begin")(h, ("a",))
    assert last["spec"] == ["a"]


def _ts(current, raw=None, has_raw=True):
    tls = types.SimpleNamespace()
    if has_raw:
        tls.raw = raw
    return H(_TOOLSPEC_TLS=tls, _tool_canon=lambda n: str(n).lower(),
             _toolset_current=lambda: current, _toolset_parse=_parse)


def test_toolset_allowed_current():
    f = C("_toolset_allowed")
    assert f(_ts({"a"}), "A") is True
    assert f(_ts({"a"}), "b") is False


def test_toolset_allowed_none_means_all():
    f = C("_toolset_allowed")
    assert f(_ts(None, has_raw=False), "x") is True
    assert f(_ts(None, raw=None), "x") is True
    assert f(_ts(set()), "x") is True


def test_toolset_allowed_raw_fallback():
    f = C("_toolset_allowed")
    assert f(_ts(None, raw=["a"]), "a") is True
    assert f(_ts(None, raw=["a"]), "z") is False


def test_toolset_allowed_parse_error_allows():
    h = _ts(None, raw=["a"])
    h._toolset_parse = lambda s: 1 / 0
    assert C("_toolset_allowed")(h, "z") is True


# ---------- _interop ----------

def test_interop_safe_mode():
    r = C("_interop")(H(_safe_mode_on=lambda: True), {"root": "."})
    assert r == {"ok": False, "err": "safe mode: interop disabled"}


def test_interop_import_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_interop", None)
    r = C("_interop")(H(_safe_mode_on=lambda: False), None)
    assert r["ok"] is False and r["err"].startswith("interop: ")


def test_interop_with_fake_module(monkeypatch):
    seen = {}
    fake = types.ModuleType("gama_interop")

    def imp(root, max_chars=0):
        seen.update(root=root, max_chars=max_chars)
        return {"ok": True, "files": []}

    fake.import_instructions = imp
    fake.to_prompt = lambda ctx: "PROMPT"
    monkeypatch.setitem(sys.modules, "gama_interop", fake)
    h = H(_safe_mode_on=lambda: False)
    assert C("_interop")(h, {}) == {"ok": True, "files": []}
    assert seen == {"root": ".", "max_chars": 20000}
    r = C("_interop")(h, {"root": "/r", "max_chars": 5, "prompt": 1})
    assert r["system_prompt_flat"] == "PROMPT" and seen == {"root": "/r", "max_chars": 5}


def test_interop_error_truncated(monkeypatch):
    fake = types.ModuleType("gama_interop")

    def imp(*a, **k):
        raise RuntimeError("x" * 500)

    fake.import_instructions = imp
    monkeypatch.setitem(sys.modules, "gama_interop", fake)
    r = C("_interop")(H(_safe_mode_on=lambda: False), {})
    assert r["ok"] is False and len(r["err"]) == len("interop: ") + 200


# ---------- _fix_timeout_cd ----------

def _fx(c):
    return C("_fix_timeout_cd")(H(_re=re, re=re), c)


def test_fix_timeout_cd_and():
    assert _fx("timeout 15 cd /tmp && ls -la") == "cd /tmp && timeout 15 ls -la"


def test_fix_timeout_cd_semicolon_and_float():
    assert _fx("timeout 1.5 cd d ; echo hi") == "cd d ; timeout 1.5 echo hi"


def test_fix_timeout_cd_only_cd():
    assert _fx("timeout 5 cd /x") == "cd /x"


def test_fix_timeout_cd_passthrough():
    assert _fx("timeout 5 ls") == "timeout 5 ls"
    assert _fx("ls") == "ls"
    assert _fx(None) == ""
    assert _fx("") == ""


def test_fix_timeout_cd_error_returns_cmd():
    class BadRe:
        def match(self, *a, **k):
            raise RuntimeError

    assert C("_fix_timeout_cd")(H(_re=BadRe(), re=re), "abc") == "abc"


# ---------- _subagent_spend_add ----------

def _sp():
    return H(_SUBAGENT_SPEND={"calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
                              "cache_hit_tokens": 0, "cost_usd": 0.0, "top_cost_usd": 0.0},
             _SUBAGENT_SPEND_LOCK=threading.Lock())


def test_spend_add_accumulates():
    h = _sp()
    f = C("_subagent_spend_add")
    f(h, {"prompt_tokens": 10, "completion_tokens": 5, "cache_hit_tokens": 2, "cost_usd": 0.5})
    f(h, {"prompt_tokens": "3", "cost_usd": 0.25})
    s = h._SUBAGENT_SPEND
    assert s["calls"] == 2 and s["prompt_tokens"] == 13 and s["completion_tokens"] == 5
    assert s["cache_hit_tokens"] == 2
    assert s["cost_usd"] == pytest.approx(0.75) and s["top_cost_usd"] == 0.5


def test_spend_add_non_dict_counts_call():
    h = _sp()
    C("_subagent_spend_add")(h, None)
    C("_subagent_spend_add")(h, "junk")
    assert h._SUBAGENT_SPEND["calls"] == 2 and h._SUBAGENT_SPEND["cost_usd"] == 0.0


def test_spend_add_bad_values_swallowed():
    h = _sp()
    C("_subagent_spend_add")(h, {"prompt_tokens": "abc"})
    assert h._SUBAGENT_SPEND["calls"] == 1 and h._SUBAGENT_SPEND["prompt_tokens"] == 0


# ---------- _conv_mem_rewrite_locked ----------

def test_conv_mem_rewrite_sorted_and_private(tmp_path):
    f = tmp_path / "sub" / "mem.jsonl"
    turns = {"a": {"ts": 2, "seq": 1, "t": "č"}, "b": {"ts": 1, "seq": 2}, "c": {"ts": 1, "seq": 1}}
    h = H(_CONV_MEM_FILE=str(f), _CONV_MEM_TURNS=turns, json=_json, os=os, threading=threading)
    C("_conv_mem_rewrite_locked")(h)
    rows = [_json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
    assert [(r["ts"], r["seq"]) for r in rows] == [(1, 1), (1, 2), (2, 1)]
    assert "č" in f.read_text(encoding="utf-8")
    assert (f.stat().st_mode & 0o777) == 0o600
    assert [p.name for p in f.parent.iterdir()] == ["mem.jsonl"]


def test_conv_mem_rewrite_empty(tmp_path):
    f = tmp_path / "m.jsonl"
    h = H(_CONV_MEM_FILE=str(f), _CONV_MEM_TURNS={}, json=_json, os=os, threading=threading)
    C("_conv_mem_rewrite_locked")(h)
    assert f.read_text() == ""


def test_conv_mem_rewrite_error_swallowed(tmp_path):
    h = H(_CONV_MEM_FILE=str(tmp_path / "m"), _CONV_MEM_TURNS={"a": {"ts": "bad"}},
          json=_json, os=os, threading=threading)
    C("_conv_mem_rewrite_locked")(h)
    assert not (tmp_path / "m").exists()


# ---------- _ponuda_drop_req ----------

def _pd(t):
    return C("_ponuda_drop_req")(H(_folda=_folda, _re=re), t)


@pytest.mark.parametrize("t", [
    "ukloni ponudu", "bez ponude molim", "izbaci predracun", "Skini ponudu za kupca",
    "ukloni istu", "makni tu stavku", "izbaci ABC-1234", "ukloni",
])
def test_ponuda_drop_true(t):
    assert _pd(t) is True


@pytest.mark.parametrize("t", [
    "", None, "napravi ponudu", "bez izmjena ponuda", "bez greske", "pozdrav",
])
def test_ponuda_drop_false(t):
    assert _pd(t) is False


def test_ponuda_drop_error_false():
    def bad(s):
        raise RuntimeError
    assert C("_ponuda_drop_req")(H(_folda=bad, _re=re), "ukloni ponudu") is False


# ---------- _ponuda_hist_recent ----------

def _ph(rows):
    calls = []
    h = H(_PONUDA_HIST=rows, _PONUDA_HIST_LOCK=threading.Lock(),
          _ponuda_hist_key=lambda r: r.get("k"),
          _ponuda_hist_load=lambda: calls.append(1))
    return h, calls


def test_ponuda_hist_recent_dedup_order():
    rows = [{"k": 1, "v": "a"}, {"k": 2, "v": "b"}, {"k": 1, "v": "c"}, {"k": 3, "v": "d"}]
    h, calls = _ph(rows)
    out = C("_ponuda_hist_recent")(h)
    assert out == [{"k": 1, "v": "c"}, {"k": 3, "v": "d"}] and calls == [1]
    assert C("_ponuda_hist_recent")(h, n=3) == [{"k": 2, "v": "b"}, {"k": 1, "v": "c"}, {"k": 3, "v": "d"}]


def test_ponuda_hist_recent_copies_and_boundaries():
    rows = [{"k": 1}]
    h, _ = _ph(rows)
    out = C("_ponuda_hist_recent")(h, n=5)
    out[0]["k"] = 99
    assert rows[0]["k"] == 1
    assert C("_ponuda_hist_recent")(_ph([])[0]) == []


# ---------- _tests_edit_requested ----------

def _te(t):
    return C("_tests_edit_requested")(H(re=re), t)


@pytest.mark.parametrize("t", [
    "dodaj jos 2 testa", "napravi testove", "Write some tests", "create tests for x",
    "jos 3 nova testa", "još par testova", "add a test",
])
def test_tests_edit_true(t):
    assert _te(t) is True


@pytest.mark.parametrize("t", ["", None, "popravi bug", "run the suite", "obrisi datoteku"])
def test_tests_edit_false(t):
    assert _te(t) is False


def test_tests_edit_error_false():
    class BadRe:
        def search(self, *a, **k):
            raise RuntimeError
    assert C("_tests_edit_requested")(H(re=BadRe()), "add tests") is False


# ---------- _deadline_hit ----------

def _dl(hit, now=100.0, ttl=10):
    return H(_DEADLINE_HIT=hit, _DEADLINE_LOCK=threading.Lock(), _DEADLINE_TTL=ttl,
             time=H(time=lambda: now))


def test_deadline_hit_fresh_expired_missing():
    f = C("_deadline_hit")
    h = _dl({"s1": 95.0, "s2": 50.0})
    assert f(h, "s1") is True
    assert f(h, "s2") is False and "s2" not in h._DEADLINE_HIT
    assert f(h, "nope") is False


def test_deadline_hit_no_sid_and_boundary():
    f = C("_deadline_hit")
    assert f(_dl({"s": 95.0}), None) is False
    assert f(_dl({"s": 95.0}), "") is False
    assert f(_dl({"s": 90.0}), "s") is True


def test_deadline_hit_error_false():
    assert C("_deadline_hit")(_dl({"s": "bad"}), "s") is False
