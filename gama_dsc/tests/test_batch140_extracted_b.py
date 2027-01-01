"""Batch 140 group B: extracted functions -> gama_core packages (fake harness, no network/DB/mail)."""
import ast
import importlib
import inspect
import json as _json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
import types
import unicodedata
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = ROOT / "gama_harness.py"

SPECS = [
    ("_mfe_backup_dir", "gama_core.runtime.mfe_backup_dir"),
    ("_mm_extract_images", "gama_core.llm.mm_extract_images"),
    ("_model_cheap", "gama_core.llm.model_cheap"),
    ("_model_health_probe_allowed", "gama_core.llm.model_health_probe_allowed"),
    ("_models_with_health", "gama_core.llm.models_with_health"),
    ("_nt4_mcp_mgr", "gama_core.tools.nt4_mcp_mgr"),
    ("_nt6_dt_parse_ics", "gama_core.tools.nt6_dt_parse_ics"),
    ("_num", "gama_core.text.num"),
    ("_otel_begin", "gama_core.runtime.otel_begin"),
    ("_ponuda_compare_req", "gama_core.business.ponuda_compare_req"),
    ("_ponuda_sql", "gama_core.business.ponuda_sql"),
    ("_profile_gate_blocked", "gama_core.security.profile_gate_blocked"),
    ("_profile_gate_check", "gama_core.security.profile_gate_check"),
    ("_prov_ra_max", "gama_core.llm.prov_ra_max"),
    ("_queue_load_all", "gama_core.storage.queue_load_all"),
    ("_read_hash_set", "gama_core.validation.read_hash_set"),
    ("_recall_snippets", "gama_core.memory.recall_snippets"),
    ("_repeat_lookup_gated", "gama_core.validation.repeat_lookup_gated"),
    ("_repomap_mod", "gama_core.tools.repomap_mod"),
    ("_req_split", "gama_core.text.req_split"),
    ("_review_run_tool", "gama_core.validation.review_run_tool"),
    ("_rf_mark_bad", "gama_core.validation.rf_mark_bad"),
    ("_rid_put", "gama_core.runtime.rid_put"),
    ("_rules_block", "gama_core.agent.rules_block"),
    ("_sc_counter_snapshot", "gama_core.sessions.sc_counter_snapshot"),
    ("_sess_owner_any_cfg", "gama_core.sessions.sess_owner_any_cfg"),
    ("_shell_code_write", "gama_core.tools.shell_code_write"),
    ("_shq", "gama_core.text.shq"),
    ("_stash_note", "gama_core.storage.stash_note"),
    ("_taint_clear", "gama_core.security.taint_clear"),
]

# functions that read no harness attribute -> no eager AttributeError
NO_EAGER_ATTR = {"_model_health_probe_allowed", "_nt6_dt_parse_ics", "_num",
                 "_otel_begin", "_recall_snippets"}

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
    def P(n):
        return inspect.signature(C(n)).parameters
    assert P("_nt4_mcp_mgr")["wait_s"].default == 6.0
    assert P("_otel_begin")["attributes"].default is None
    assert P("_ponuda_sql")["db"].default == "appdb"
    assert P("_profile_gate_blocked")["args"].default is None
    assert P("_profile_gate_blocked")["sid"].default is None
    assert P("_profile_gate_check")["args"].default is None
    assert P("_profile_gate_check")["sid"].default is None
    assert P("_recall_snippets")["n"].default == 2
    d = P("_repeat_lookup_gated")
    assert d["nocache"].default is False and d["opts_active"].default is False
    assert d["plan_req"].default is False and d["policy"].default is None
    assert P("_review_run_tool")["timeout"].default == 60
    assert P("_shell_code_write")["cwd"].default is None
    assert P("_taint_clear")["sid"].default is None


@pytest.mark.parametrize("name", [s[0] for s in SPECS if s[0] not in NO_EAGER_ATTR])
def test_bad_harness_eager_attribute_error(name):
    fn = C(name)
    nreq = len([p for p in list(inspect.signature(fn).parameters.values())[1:]
                if p.default is p.empty])
    with pytest.raises(AttributeError):
        fn(H(), *([None] * nreq))


# ---------- _mfe_backup_dir ----------

def test_mfe_backup_dir_uses_existing():
    h = H(_bak_dir_for=lambda ts: "/some/dir/%s" % ts, os=os)
    assert C("_mfe_backup_dir")(h, 5) == "/some/dir/5"


def test_mfe_backup_dir_fallback_created():
    made = []

    class FOS:
        getuid = staticmethod(lambda: 4242)
        path = os.path

        @staticmethod
        def makedirs(p, exist_ok=False):
            made.append((p, exist_ok))

    h = H(_bak_dir_for=lambda ts: "", os=FOS())
    r = C("_mfe_backup_dir")(h, "t1")
    assert r == os.path.join("/tmp", "gama_bak_4242", "t1")
    assert made == [(r, True)]


def test_mfe_backup_dir_makedirs_error_swallowed():
    class FOS:
        getuid = staticmethod(lambda: 1)
        path = os.path

        @staticmethod
        def makedirs(*a, **k):
            raise OSError("ro")

    h = H(_bak_dir_for=lambda ts: None, os=FOS())
    assert C("_mfe_backup_dir")(h, 9).endswith(os.path.join("gama_bak_1", "9"))


# ---------- _mm_extract_images ----------

def _fake_mm(monkeypatch, fn):
    monkeypatch.setitem(sys.modules, "gama_multimodal", types.SimpleNamespace(normalize_images=fn))


def test_mm_extract_images_success_passthrough(monkeypatch):
    seen = {}

    def ni(images, fs_ok=None, side_effects=None):
        seen.update(images=images, fs_ok=fs_ok, se=side_effects)
        return {"items": [1], "errors": []}, 200

    _fake_mm(monkeypatch, ni)
    fsok = lambda p: True
    h = H(_fs_ok=fsok, log=lambda *a: None)
    assert C("_mm_extract_images")(h, {"images": ["a"]}) == ({"items": [1], "errors": []}, 200)
    assert seen["images"] == ["a"] and seen["fs_ok"] is fsok and seen["se"] == []


def test_mm_extract_images_none_body(monkeypatch):
    seen = {}
    _fake_mm(monkeypatch, lambda images, **k: (seen.setdefault("i", images), 200))
    C("_mm_extract_images")(H(_fs_ok=None, log=lambda *a: None), None)
    assert seen["i"] is None


def test_mm_extract_images_error_logged_never_raises(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("bad " * 100)

    _fake_mm(monkeypatch, boom)
    logs = []
    h = H(_fs_ok=None, log=lambda *a: logs.append(a))
    assert C("_mm_extract_images")(h, {}) == ({"items": [], "errors": []}, 200)
    assert logs[0][1] == "warn" and "MULTIMODAL_VALIDATE_V1" in logs[0][0]
    assert len(logs[0][0]) < 200


def test_mm_extract_images_module_missing(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_multimodal", None)
    logs = []
    h = H(_fs_ok=None, log=lambda *a: logs.append(a))
    assert C("_mm_extract_images")(h, {}) == ({"items": [], "errors": []}, 200)
    assert logs


# ---------- _model_cheap ----------

def _cheap_h(env, provs, main="MAIN"):
    return H(_model_main=lambda: main, _provider_list=lambda kind: provs,
             os=types.SimpleNamespace(environ=env))


def test_model_cheap_default_main():
    provs = [{"base": "http://127.0.0.1:11434", "model": "loc"}]
    assert C("_model_cheap")(_cheap_h({}, provs)) == "MAIN"
    assert C("_model_cheap")(_cheap_h({"GAMA_ALLOW_WEAK": "0"}, provs)) == "MAIN"


@pytest.mark.parametrize("v", ["1", "true", "ON", "Yes"])
def test_model_cheap_weak_picks_local(v):
    provs = [{"base": "https://api.x.com", "model": "cloud"},
             {"base": "http://100.109.1.2:8000", "model": "loc"}]
    assert C("_model_cheap")(_cheap_h({"GAMA_ALLOW_WEAK": v}, provs)) == "loc"


def test_model_cheap_weak_skips_empty_model_and_falls_back():
    provs = [{"base": "http://127.0.0.1:1", "model": ""}, {"base": "https://x", "model": "c"},
             {"base": None}]
    assert C("_model_cheap")(_cheap_h({"GAMA_ALLOW_WEAK": "1"}, provs)) == "MAIN"
    assert C("_model_cheap")(_cheap_h({"GAMA_ALLOW_WEAK": "1"}, [])) == "MAIN"


# ---------- _model_health_probe_allowed ----------

@pytest.mark.parametrize("prov,provider,exp", [
    ({"tier": "free"}, "x", True),
    ({"tier": "local"}, "x", True),
    ({"tier": "paid"}, "deepseek", True),
    ({"tier": "paid"}, "deepinfra", True),
    ({"tier": "paid"}, "openai", False),
    (None, "deepseek", True),
    (None, None, False),
    ({}, "", False),
])
def test_model_health_probe_allowed(prov, provider, exp):
    assert C("_model_health_probe_allowed")(object(), provider, prov) is exp


def test_model_health_probe_allowed_bad_prov_false():
    class Bad:
        def get(self, *a):
            raise RuntimeError

        def __bool__(self):
            return True

    assert C("_model_health_probe_allowed")(object(), "deepseek", Bad()) is False


# ---------- _models_with_health ----------

def test_models_with_health_adds_flag_and_skips_nondict():
    orig = [{"id": "a"}, "junk", {"id": "b", "x": 1}, None]
    h = H(_model_health_state=lambda i: i == "a")
    out = C("_models_with_health")(h, orig)
    assert out == [{"id": "a", "healthy": True}, {"id": "b", "x": 1, "healthy": False}]
    assert "healthy" not in orig[0]  # copied, not mutated


def test_models_with_health_empty_none():
    h = H(_model_health_state=lambda i: True)
    assert C("_models_with_health")(h, None) == []
    assert C("_models_with_health")(h, []) == []


def test_models_with_health_missing_id_passes_none():
    seen = []
    h = H(_model_health_state=lambda i: seen.append(i) or "x")
    assert C("_models_with_health")(h, [{}]) == [{"healthy": "x"}]
    assert seen == [None]


# ---------- _nt4_mcp_mgr ----------

def test_nt4_mcp_mgr_returns_ready_immediately():
    S = object()
    h = H(_MCPM_SENTINEL=S, _mcp_mgr=lambda: "mgr", time=time)
    assert C("_nt4_mcp_mgr")(h) == "mgr"


def _fake_time(clock, slept=None):
    def sleep(s):
        if slept is not None:
            slept.append(s)
        clock["t"] += s
    return types.SimpleNamespace(time=lambda: clock["t"], sleep=sleep)


def test_nt4_mcp_mgr_waits_until_ready():
    S = object()
    state = {"n": 0}

    def mgr():
        state["n"] += 1
        return "ready" if state["n"] >= 3 else S

    slept = []
    h = H(_MCPM_SENTINEL=S, _mcp_mgr=mgr, time=_fake_time({"t": 0.0}, slept))
    assert C("_nt4_mcp_mgr")(h, wait_s=10) == "ready"
    assert slept == [0.25, 0.25]


def test_nt4_mcp_mgr_timeout_returns_sentinel_and_negative_wait():
    S = object()
    clock = {"t": 0.0}
    h = H(_MCPM_SENTINEL=S, _mcp_mgr=lambda: S, time=_fake_time(clock))
    assert C("_nt4_mcp_mgr")(h, wait_s=1.0) is S
    assert clock["t"] >= 1.0
    clock["t"] = 0.0
    assert C("_nt4_mcp_mgr")(h, wait_s=-5) is S
    assert clock["t"] == 0.0


def test_nt4_mcp_mgr_bad_wait_raises():
    h = H(_MCPM_SENTINEL=1, _mcp_mgr=lambda: 1, time=time)
    with pytest.raises(ValueError):
        C("_nt4_mcp_mgr")(h, wait_s="abc")


# ---------- _nt6_dt_parse_ics ----------

def test_nt6_dt_parse_ics_formats():
    f = C("_nt6_dt_parse_ics")
    assert f(None, "20260102T030405Z") == datetime(2026, 1, 2, 3, 4, 5)
    assert f(None, "20260102T030405") == datetime(2026, 1, 2, 3, 4, 5)
    assert f(None, " 20260102 ") == datetime(2026, 1, 2)


@pytest.mark.parametrize("v", [None, "", "garbage", "2026-01-02", "20261302", 5])
def test_nt6_dt_parse_ics_invalid_none(v):
    assert C("_nt6_dt_parse_ics")(None, v) is None


# ---------- _num ----------

@pytest.mark.parametrize("inp,exp", [
    ("1.234,56", 1234.56),
    ("12,5", 12.5),
    ("1.234", 1234.0),
    ("1.5", 1.5),
    ("1234.567", 1234567.0),
    ("100", 100.0),
    (" 7 ", 7.0),
    (3, 3.0),
    (2.5, 2.5),
    ("1.234.567,89", 1234567.89),
    ("-3,5", -3.5),
])
def test_num(inp, exp):
    assert C("_num")(None, inp) == pytest.approx(exp)


@pytest.mark.parametrize("bad", ["abc", "", None, "1,2,3"])
def test_num_invalid_raises(bad):
    with pytest.raises(ValueError):
        C("_num")(None, bad)


# ---------- _otel_begin ----------

def test_otel_begin_enters_span(monkeypatch):
    events = []

    class CM:
        def __enter__(self):
            events.append("enter")
            return "SPAN"

        def __exit__(self, *a):
            events.append("exit")

    def span(name, attributes=None):
        events.append((name, attributes))
        return CM()

    monkeypatch.setitem(sys.modules, "gama_otel", types.SimpleNamespace(span=span))
    cm, sp = C("_otel_begin")(None, 12, {"k": 1})
    assert sp == "SPAN" and isinstance(cm, CM)
    assert events == [("12", {"k": 1}), "enter"]
    C("_otel_begin")(None, "n")
    assert events[-2] == ("n", {})


def test_otel_begin_missing_module_or_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_otel", None)
    assert C("_otel_begin")(None, "x") == (None, None)

    def boom(*a, **k):
        raise RuntimeError

    monkeypatch.setitem(sys.modules, "gama_otel", types.SimpleNamespace(span=boom))
    assert C("_otel_begin")(None, "x") == (None, None)


# ---------- _ponuda_compare_req ----------

def _folda(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


@pytest.mark.parametrize("txt,exp", [
    ("uporedi ponude za kupca X", True),
    ("Usporedite predračun i prošli", True),
    ("razlika između zadnje i prethodne", True),
    ("poredi dvije", True),
    ("razlike u ponudi", True),
    ("uporedi dva fajla", False),
    ("napravi ponudu", False),
    ("ponuda za kupca", False),
    ("", False),
    (None, False),
])
def test_ponuda_compare_req(txt, exp):
    h = H(_folda=_folda, _re=re)
    assert C("_ponuda_compare_req")(h, txt) is exp


def test_ponuda_compare_req_error_false():
    def bad(s):
        raise RuntimeError
    assert C("_ponuda_compare_req")(H(_folda=bad, _re=re), "uporedi ponude") is False


# ---------- _ponuda_sql ----------

def test_ponuda_sql_result_rows_normalized():
    calls = []

    def mcp(tool, args):
        calls.append((tool, args))
        return {"result": {"rows": [[1, 2], [3, 4]]}}

    h = H(_ponuda_norm=lambda c: c * 10, log=lambda *a: None, mcp_call=mcp)
    assert C("_ponuda_sql")(h, "SELECT 1") == [(10, 20), (30, 40)]
    assert calls == [("sql", {"query": "SELECT 1", "db": "appdb"})]
    C("_ponuda_sql")(h, "q", db="other")
    assert calls[-1][1]["db"] == "other"


def test_ponuda_sql_top_level_rows_and_empty():
    h = H(_ponuda_norm=lambda c: c, log=lambda *a: None, mcp_call=lambda t, a: {"rows": [["a"]]})
    assert C("_ponuda_sql")(h, "q") == [("a",)]
    h = H(_ponuda_norm=lambda c: c, log=lambda *a: None, mcp_call=lambda t, a: {"result": {}})
    assert C("_ponuda_sql")(h, "q") == []
    h = H(_ponuda_norm=lambda c: c, log=lambda *a: None, mcp_call=lambda t, a: "notdict")
    assert C("_ponuda_sql")(h, "q") == []


def test_ponuda_sql_error_logged_returns_empty():
    logs = []

    def boom(t, a):
        raise RuntimeError("db down")

    h = H(_ponuda_norm=lambda c: c, log=lambda *a: logs.append(a), mcp_call=boom)
    assert C("_ponuda_sql")(h, "q") == []
    assert "PONUDA_SQL greska" in logs[0][0] and "db down" in logs[0][0]


# ---------- profile gate ----------

def _fake_pm(monkeypatch, fn):
    monkeypatch.setitem(sys.modules, "gama_permission_modes", types.SimpleNamespace(apply_profile_gate=fn))


class _CV:
    def __init__(self, v):
        self.v = v

    def get(self):
        return self.v


def test_profile_gate_check_passes_args(monkeypatch):
    seen = []
    _fake_pm(monkeypatch, lambda sid, tool, args: seen.append((sid, tool, args)) or {"effect": "allow"})
    h = H(_CUR_SID_V=_CV("cur"))
    assert C("_profile_gate_check")(h, "bash", {"a": 1}) == {"effect": "allow"}
    assert C("_profile_gate_check")(h, None, "notdict", sid="explicit") == {"effect": "allow"}
    C("_profile_gate_check")(H(_CUR_SID_V=_CV(None)), "t")
    assert seen == [("cur", "bash", {"a": 1}), ("explicit", "", {}), ("", "t", {})]


def test_profile_gate_check_sid_empty_string_kept(monkeypatch):
    seen = []
    _fake_pm(monkeypatch, lambda sid, tool, args: seen.append(sid) or {"effect": "allow"})
    C("_profile_gate_check")(H(_CUR_SID_V=_CV("cur")), "t", sid="")
    assert seen == [""]


def test_profile_gate_check_fail_closed(monkeypatch):
    _fake_pm(monkeypatch, lambda *a: "notdict")
    assert C("_profile_gate_check")(H(_CUR_SID_V=_CV("")), "t") == {"effect": "deny", "reason": "profile_invalid"}

    def boom(*a):
        raise RuntimeError("x" * 500)

    _fake_pm(monkeypatch, boom)
    d = C("_profile_gate_check")(H(_CUR_SID_V=_CV("")), "t")
    assert d["effect"] == "deny" and d["reason"] == "profile_error" and len(d["error"]) == 120
    monkeypatch.setitem(sys.modules, "gama_permission_modes", None)
    assert C("_profile_gate_check")(H(_CUR_SID_V=_CV("")), "t")["reason"] == "profile_error"


def test_profile_gate_blocked_variants():
    f = C("_profile_gate_blocked")
    seen = []

    def chk(t, a, s):
        seen.append((t, a, s))
        return {"effect": "allow"}

    assert f(H(_profile_gate_check=chk), "bash", {"x": 1}, "sid") is None
    assert seen == [("bash", {"x": 1}, "sid")]
    r = f(H(_profile_gate_check=lambda *a: {"effect": "deny", "reason": "no"}), "t")
    assert r["ok"] is False and r["denied"] == "permission_profile"
    assert r["err"] == "PERMISSION_PROFILE: no" and r["profile"]["reason"] == "no"
    r = f(H(_profile_gate_check=lambda *a: {"effect": "ask", "reason": "why"}), "t")
    assert r["gated"] is True and r["needs_confirm"] is True and "confirmation required (why)" in r["err"]
    assert f(H(_profile_gate_check=lambda *a: {}), "t") is None


# ---------- _prov_ra_max ----------

def _ra_h(env, default=30):
    return H(_PROV_RETRY_AFTER_MAX=default, os=types.SimpleNamespace(environ=env))


def test_prov_ra_max_defaults_and_env_priority():
    f = C("_prov_ra_max")
    assert f(_ra_h({})) == 30.0
    assert f(_ra_h({"GAMA_PROV_RETRY_AFTER_MAX": "12"})) == 12.0
    assert f(_ra_h({"GAMA_RETRY_AFTER_MAX": "5", "GAMA_PROV_RETRY_AFTER_MAX": "12"})) == 5.0
    assert f(_ra_h({"GAMA_RETRY_AFTER_MAX": "  ", "GAMA_PROV_RETRY_AFTER_MAX": "12"})) == 12.0


def test_prov_ra_max_clamped_and_invalid():
    f = C("_prov_ra_max")
    assert f(_ra_h({"GAMA_RETRY_AFTER_MAX": "-4"})) == 0.0
    assert f(_ra_h({"GAMA_RETRY_AFTER_MAX": "99999"})) == 3600.0
    assert f(_ra_h({"GAMA_RETRY_AFTER_MAX": "abc"}, default=7)) == 7.0


# ---------- _queue_load_all ----------

def test_queue_load_all(tmp_path):
    p = tmp_path / "q.json"
    h = H(_QUEUE_FILE=str(p), json=_json, os=os)
    assert C("_queue_load_all")(h) == {}
    p.write_text(_json.dumps({"a": [1]}))
    assert C("_queue_load_all")(h) == {"a": [1]}
    p.write_text("[1]")
    assert C("_queue_load_all")(h) == {}
    p.write_text("{bad")
    assert C("_queue_load_all")(h) == {}


# ---------- _read_hash_set ----------

def test_read_hash_set_stores_truncated_hash():
    store = {}
    h = H(_READ_HASH=store, _READ_HASH_LOCK=threading.Lock(), _fh=lambda p: "h" * 64, os=os)
    C("_read_hash_set")(h, "s1", "rel/x.py")
    assert store == {("s1", os.path.abspath("rel/x.py")): "h" * 32}
    C("_read_hash_set")(h, None, "/a")
    assert ("", "/a") in store


def test_read_hash_set_evicts_oldest_and_swallows_errors():
    store = {("s", "/p%d" % i): "x" for i in range(2000)}
    h = H(_READ_HASH=store, _READ_HASH_LOCK=threading.Lock(), _fh=lambda p: "abc", os=os)
    C("_read_hash_set")(h, "s", "/new")
    assert len(store) == 2001 - 500
    assert ("s", "/new") in store and ("s", "/p0") not in store

    def bad(p):
        raise OSError
    h2 = H(_READ_HASH={}, _READ_HASH_LOCK=threading.Lock(), _fh=bad, os=os)
    C("_read_hash_set")(h2, "s", "/x")
    assert h2._READ_HASH == {}


# ---------- _recall_snippets ----------

def test_recall_snippets():
    f = C("_recall_snippets")
    hits = [{"ref": "r1", "text": "a\nb"}, {"content": "only content"}, {"ref": "r3", "text": "t3"}]
    assert f(None, hits) == "- r1\n  a b\n- ?\n  only content"
    assert f(None, hits, n=1) == "- r1\n  a b"
    assert f(None, hits, n=0) == ""
    assert f(None, []) == ""


def test_recall_snippets_skips_empty_and_truncates():
    f = C("_recall_snippets")
    assert f(None, [{"ref": "x", "text": "  "}, {"ref": "y", "text": "ok"}], n=5) == "- y\n  ok"
    out = f(None, [{"ref": "x", "text": "z" * 500}])
    assert out == "- x\n  " + "z" * 260


def test_recall_snippets_none_hits_raises():
    with pytest.raises(TypeError):
        C("_recall_snippets")(None, None)


# ---------- _repeat_lookup_gated ----------

def _rl_h(enabled=True, bypass=False, lookup=None):
    calls = {}

    def en(*a):
        calls["en"] = a
        return enabled

    def lk(text, sid, policy=None):
        calls["lk"] = (text, sid, policy)
        return "HIT"

    h = H(_cache_layers_enabled=en, _repeat_bypass=lambda t: bypass, _repeat_lookup=lookup or lk)
    return h, calls


def test_repeat_lookup_gated_hit_and_args():
    h, calls = _rl_h()
    assert C("_repeat_lookup_gated")(h, "t", "s", True, True, True, policy="P") == "HIT"
    assert calls["en"] == (True, True, True, "t")
    assert calls["lk"] == ("t", "s", "P")


def test_repeat_lookup_gated_disabled_bypass_error():
    h, calls = _rl_h(enabled=False)
    assert C("_repeat_lookup_gated")(h, "t", "s") is None and "lk" not in calls
    h, calls = _rl_h(bypass=True)
    assert C("_repeat_lookup_gated")(h, "t", "s") is None and "lk" not in calls

    def boom(*a, **k):
        raise RuntimeError
    h, _ = _rl_h(lookup=boom)
    assert C("_repeat_lookup_gated")(h, "t", "s") is None


# ---------- _repomap_mod ----------

def test_repomap_mod_cached_value_returned():
    m = object()
    h = H(WORKDIR="/nonexistent", _RM=[m], log=lambda *a: None, os=os)
    assert C("_repomap_mod")(h) is m
    h = H(WORKDIR="/nonexistent", _RM=[False], log=lambda *a: None, os=os)
    assert C("_repomap_mod")(h) is False


def test_repomap_mod_loads_from_workdir(tmp_path):
    (tmp_path / "gama_repomap.py").write_text("MARK = 42\n")
    rm = [None]
    h = H(WORKDIR=str(tmp_path), _RM=rm, log=lambda *a: None, os=os)
    m = C("_repomap_mod")(h)
    assert m.MARK == 42 and rm[0] is m
    assert C("_repomap_mod")(h) is m


def test_repomap_mod_missing_file_logs_and_caches_false(tmp_path):
    logs = []
    rm = [None]
    h = H(WORKDIR=str(tmp_path), _RM=rm, log=lambda *a: logs.append(a), os=os)
    assert C("_repomap_mod")(h) is False
    assert rm[0] is False and logs[0][1] == "error" and "repomap load greska" in logs[0][0]


# ---------- _req_split ----------

def test_req_split_paren_numbering():
    t = "(1) napravi prvu stvar (2) napravi drugu stvar (3) napravi trecu stvar."
    assert C("_req_split")(H(_re=re), t) == ["napravi prvu stvar", "napravi drugu stvar", "napravi trecu stvar"]


def test_req_split_dot_numbering():
    t = "1. prvi zahtjev\n2. drugi zahtjev\n3. treci zahtjev"
    assert C("_req_split")(H(_re=re), t) == ["prvi zahtjev", "drugi zahtjev", "treci zahtjev"]


def test_req_split_too_few_empty_and_cap():
    f = C("_req_split")
    assert f(H(_re=re), "(1) jedan dugi (2) drugi dugi") == []
    assert f(H(_re=re), "") == [] and f(H(_re=re), None) == []
    t = " ".join("(%d) zahtjev broj %d" % (i, i) for i in range(1, 12))
    assert len(f(H(_re=re), t)) == 8


def test_req_split_error_returns_empty():
    class BadRe:
        def split(self, *a):
            raise RuntimeError
    assert C("_req_split")(H(_re=BadRe()), "x") == []


# ---------- _review_run_tool ----------

def test_review_run_tool_success_and_failure(tmp_path):
    f = C("_review_run_tool")
    h = H(subprocess=subprocess)
    ok = f(h, [sys.executable, "-c", "import sys;print('out');sys.stderr.write('err')"], str(tmp_path))
    assert ok == (True, "out\n", "err", 0, False)
    bad = f(h, [sys.executable, "-c", "import sys;sys.exit(3)"], str(tmp_path))
    assert bad[0] is False and bad[3] == 3 and bad[4] is False


def test_review_run_tool_timeout(tmp_path):
    r = C("_review_run_tool")(H(subprocess=subprocess),
                              [sys.executable, "-c", "import time;time.sleep(5)"], str(tmp_path), timeout=0.3)
    assert r[0] is False and r[2] == "timeout" and r[3] == -1 and r[4] is True
    assert isinstance(r[1], str)


def test_review_run_tool_missing_binary(tmp_path):
    r = C("_review_run_tool")(H(subprocess=subprocess), ["/nonexistent/binary_xyz"], str(tmp_path))
    assert r[0] is False and r[1] == "" and r[3] == -2 and r[4] is False and r[2]


# ---------- _rf_mark_bad ----------

def test_rf_mark_bad_stores_truncated():
    d = {}
    h = H(_RF_FINAL_BAD=d, _RF_FINAL_LOCK=threading.Lock())
    C("_rf_mark_bad")(h, "s", "x" * 1000)
    assert d == {"s": "x" * 400}
    C("_rf_mark_bad")(h, None, 5)
    assert d[""] == "5"


def test_rf_mark_bad_evicts_over_500():
    d = {"k%d" % i: "v" for i in range(500)}
    h = H(_RF_FINAL_BAD=d, _RF_FINAL_LOCK=threading.Lock())
    C("_rf_mark_bad")(h, "new", "d")
    assert len(d) == 501 - 250 and "new" in d and "k0" not in d


def test_rf_mark_bad_bad_lock_swallowed():
    h = H(_RF_FINAL_BAD={}, _RF_FINAL_LOCK=None)
    C("_rf_mark_bad")(h, "s", "d")
    assert h._RF_FINAL_BAD == {}


# ---------- _rid_put ----------

def test_rid_put_basic_and_trunc():
    d = {}
    h = H(_RID_BY_SID=d, _RID_LOCK=threading.Lock())
    C("_rid_put")(h, "s" * 100, "rid")
    assert d == {"s" * 80: "rid"}
    C("_rid_put")(h, None, None)
    assert d[""] == ""


def test_rid_put_evicts_and_swallows():
    d = {"k%d" % i: "v" for i in range(400)}
    h = H(_RID_BY_SID=d, _RID_LOCK=threading.Lock())
    C("_rid_put")(h, "new", "r")
    assert len(d) == 401 - 200 and d["new"] == "r" and "k0" not in d
    h2 = H(_RID_BY_SID={}, _RID_LOCK=None)
    C("_rid_put")(h2, "a", "b")
    assert h2._RID_BY_SID == {}


# ---------- _rules_block ----------

def test_rules_block_text_and_empty():
    f = C("_rules_block")
    out = f(H(_rules_load=lambda: {"text": "rule A"}))
    assert out.startswith("RULES_V1 (") and out.endswith("\nrule A")
    assert f(H(_rules_load=lambda: {"text": "   \n"})) == ""
    assert f(H(_rules_load=lambda: {})) == ""
    assert f(H(_rules_load=lambda: None)) == ""


def test_rules_block_loader_error_empty():
    def boom():
        raise RuntimeError
    assert C("_rules_block")(H(_rules_load=boom)) == ""


# ---------- _sc_counter_snapshot ----------

def test_sc_counter_snapshot_copy():
    c = {"shortcircuits": "3", "saved_tokens_est": 10.7, "by_pattern": {"a": 1}}
    h = H(_SC_COUNTER=c, _SC_LOCK=threading.Lock())
    s = C("_sc_counter_snapshot")(h)
    assert s == {"shortcircuits": 3, "saved_tokens_est": 10, "by_pattern": {"a": 1}}
    s["by_pattern"]["z"] = 1
    assert c["by_pattern"] == {"a": 1}


def test_sc_counter_snapshot_missing_pattern_and_error():
    h = H(_SC_COUNTER={"shortcircuits": 1, "saved_tokens_est": 2, "by_pattern": None}, _SC_LOCK=threading.Lock())
    assert C("_sc_counter_snapshot")(h)["by_pattern"] == {}
    h = H(_SC_COUNTER={}, _SC_LOCK=threading.Lock())
    assert C("_sc_counter_snapshot")(h) == {"shortcircuits": 0, "saved_tokens_est": 0, "by_pattern": {}}


# ---------- _sess_owner_any_cfg ----------

@pytest.mark.parametrize("tok,cfg,exp", [
    ("abc", {"token": "abc"}, True),
    ("old", {"token": "abc", "token_old": "old"}, True),
    ("bad", {"token": "abc", "token_old": "old"}, False),
    ("", {"token": ""}, False),
    (None, {"token": "abc"}, False),
    ("x", {}, False),
    ("x", {"token": None, "token_old": None}, False),
])
def test_sess_owner_any_cfg(tok, cfg, exp):
    assert C("_sess_owner_any_cfg")(H(CONFIG=cfg), "sid", tok) is exp


# ---------- _shell_code_write ----------

def test_shell_code_write():
    exts = (".py", ".js")
    seen = []

    def tg(cmd, cwd):
        seen.append((cmd, cwd))
        return ["/a/b.txt", "/a/C.PY"] if "code" in cmd else ["/a/b.txt"]

    h = H(_SHELL_CODE_EXTS=exts, _ct_shell_targets=tg)
    assert C("_shell_code_write")(h, "echo code > C.PY", "/w") is True
    assert C("_shell_code_write")(h, "echo x > b.txt") is False
    assert seen == [("echo code > C.PY", "/w"), ("echo x > b.txt", None)]


def test_shell_code_write_error_false():
    def boom(c, d):
        raise RuntimeError
    assert C("_shell_code_write")(H(_SHELL_CODE_EXTS=(".py",), _ct_shell_targets=boom), "x") is False
    assert C("_shell_code_write")(H(_SHELL_CODE_EXTS=(".py",), _ct_shell_targets=lambda c, d: []), "x") is False


# ---------- _shq ----------

@pytest.mark.parametrize("inp,exp", [
    ("simple", "simple"),
    ("a/b-c.d_e@f:1,2=3+4%", "a/b-c.d_e@f:1,2=3+4%"),
    ("has space", "'has space'"),
    ("it's", "'it'\\''s'"),
    ("", "''"),
    (None, "''"),
    ("a;b", "'a;b'"),
    ("$(x)", "'$(x)'"),
    (0, "''"),
    (12, "12"),
])
def test_shq(inp, exp):
    assert C("_shq")(H(_re=re), inp) == exp


def test_shq_roundtrip_via_shlex():
    for s in ["a b", "it's \"q\"", "$HOME `x`", "new\nline"]:
        q = C("_shq")(H(_re=re), s)
        assert shlex.split(q) == [s]


def test_shq_error_returns_empty_quotes():
    class BadRe:
        def match(self, *a):
            raise RuntimeError
    assert C("_shq")(H(_re=BadRe()), "x") == "''"


# ---------- _stash_note ----------

def _st_h(logs):
    return H(_STASH_DIRS={}, _STASH_LOCK=threading.Lock(), _STASH_RE=re.compile(r"\bgit\s+stash\b"),
             log=lambda *a: logs.append(a), os=os, time=time)


def test_stash_note_records_dir(tmp_path):
    logs = []
    h = _st_h(logs)
    C("_stash_note")(h, "git stash push -m x", str(tmp_path))
    key = os.path.abspath(str(tmp_path))
    assert list(h._STASH_DIRS) == [key]
    assert abs(h._STASH_DIRS[key] - time.time()) < 5
    assert "STASH_GUARD_V1" in logs[0][0]


def test_stash_note_no_match_and_default_cwd():
    logs = []
    h = _st_h(logs)
    C("_stash_note")(h, "git status", "/x")
    C("_stash_note")(h, None, "/x")
    assert h._STASH_DIRS == {} and logs == []
    C("_stash_note")(h, "git stash", None)
    assert list(h._STASH_DIRS) == [os.path.abspath(os.getcwd())]


def test_stash_note_errors_swallowed():
    h = _st_h([])
    h._STASH_LOCK = None
    C("_stash_note")(h, "git stash", "/x")
    assert h._STASH_DIRS == {}


# ---------- _taint_clear ----------

def test_taint_clear_all_and_one():
    t = {"a": 1, "b": 2}
    h = H(_TAINT=t, _TAINT_LOCK=threading.Lock())
    C("_taint_clear")(h, "a")
    assert t == {"b": 2}
    C("_taint_clear")(h, "zzz")
    assert t == {"b": 2}
    C("_taint_clear")(h)
    assert t == {}


def test_taint_clear_empty_sid_pops_empty_key_and_swallows():
    t = {"": 1, "a": 2}
    h = H(_TAINT=t, _TAINT_LOCK=threading.Lock())
    C("_taint_clear")(h, "")
    assert t == {"a": 2}
    C("_taint_clear")(H(_TAINT={}, _TAINT_LOCK=None), "x")
