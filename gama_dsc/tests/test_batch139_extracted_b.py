"""Batch 139 group B: extracted functions -> gama_core packages (fake harness, no network/DB/mail)."""
import ast
import contextvars
import hashlib
import importlib
import inspect
import json as _json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = ROOT / "gama_harness.py"

SPECS = [
    ("_pgid_unregister", "gama_core.runtime.pgid_unregister"),
    ("_plan_modes_load", "gama_core.agent.plan_modes_load"),
    ("_plan_modes_save", "gama_core.agent.plan_modes_save"),
    ("_plugin_disabled_write", "gama_core.plugins.plugin_disabled_write"),
    ("_prov_off", "gama_core.llm.prov_off"),
    ("_provider_write_file", "gama_core.llm.provider_write_file"),
    ("_push_subs_get", "gama_core.integrations.push_subs_get"),
    ("_recall_strip", "gama_core.memory.recall_strip"),
    ("_repo_snap", "gama_core.tools.repo_snap"),
    ("_sc_rows_say", "gama_core.sessions.sc_rows_say"),
    ("_semcache_profile_ok", "gama_core.llm.semcache_profile_ok"),
    ("_sess_model_set", "gama_core.sessions.sess_model_set"),
    ("_sess_owners_load", "gama_core.sessions.sess_owners_load"),
    ("_session_budget_exceeded", "gama_core.llm.session_budget_exceeded"),
    ("_sha256_file", "gama_core.storage.sha256_file"),
    ("_sid_dir_set", "gama_core.sessions.sid_dir_set"),
    ("_sid_last_dir_set", "gama_core.sessions.sid_last_dir_set"),
    ("_stale_read_other_session", "gama_core.validation.stale_read_other_session"),
    ("_stop_gen_bump", "gama_core.runtime.stop_gen_bump"),
    ("_stream_unregister", "gama_core.runtime.stream_unregister"),
    ("_streamed_sid_mark", "gama_core.runtime.streamed_sid_mark"),
    ("_sub_parent_of", "gama_core.sessions.sub_parent_of"),
    ("_subagent_active_set", "gama_core.runtime.subagent_active_set"),
    ("_subagent_owner", "gama_core.sessions.subagent_owner"),
    ("_tail_drain", "gama_core.runtime.tail_drain"),
    ("_tool_mode_admin", "gama_core.tools.tool_mode_admin"),
    ("_turn_reason_get", "gama_core.sessions.turn_reason_get"),
    ("_vision_sanitize", "gama_core.media.vision_sanitize"),
    ("eyes_ticket_make", "gama_core.media.eyes_ticket_make"),
    ("tool_managed_policy", "gama_core.security.tool_managed_policy"),
]

# functions that read no harness attribute -> no eager AttributeError
NO_EAGER_ATTR = {"_prov_off", "_sc_rows_say", "_sha256_file"}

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
    assert inspect.signature(C("_pgid_unregister")).parameters["sid"].default == ""
    assert inspect.signature(C("_sc_rows_say")).parameters["prefix"].default == ""
    assert inspect.signature(C("_sid_last_dir_set")).parameters["sid"].default is None
    assert inspect.signature(C("_tail_drain")).parameters["timeout"].default is None
    assert inspect.signature(C("_tool_mode_admin")).parameters["tok"].default is None
    assert inspect.signature(C("_subagent_owner")).parameters["owner"].default is None
    assert inspect.signature(C("eyes_ticket_make")).parameters["ttl"].default == 600
    assert inspect.signature(C("tool_managed_policy")).parameters["args"].default is None


@pytest.mark.parametrize("name", [s[0] for s in SPECS if s[0] not in NO_EAGER_ATTR])
def test_bad_harness_eager_attribute_error(name):
    fn = C(name)
    nreq = len([p for p in list(inspect.signature(fn).parameters.values())[1:]
                if p.default is p.empty])
    with pytest.raises(AttributeError):
        fn(H(), *([None] * nreq))


# ---------- _pgid_unregister ----------

def test_pgid_unregister_removes_and_cleans_empty():
    h = H(_ACTIVE_PGIDS={"s": {1, 2}}, _ACTIVE_PGIDS_LOCK=threading.Lock())
    C("_pgid_unregister")(h, 1, "s")
    assert h._ACTIVE_PGIDS == {"s": {2}}
    C("_pgid_unregister")(h, 2, "s")
    assert h._ACTIVE_PGIDS == {}


def test_pgid_unregister_bad_pid_and_missing_sid_swallowed():
    h = H(_ACTIVE_PGIDS={"s": {1}}, _ACTIVE_PGIDS_LOCK=threading.Lock())
    C("_pgid_unregister")(h, "xx", "s")
    C("_pgid_unregister")(h, 1, "nope")
    C("_pgid_unregister")(h, 1)  # default sid ""
    assert h._ACTIVE_PGIDS == {"s": {1}}


# ---------- plan modes ----------

def _plan_h(path):
    return H(PLAN_MODES={}, PLAN_MODES_FILE=str(path), PLAN_MODES_LOCK=threading.Lock(),
             json=_json, os=os)


def test_plan_modes_save_then_load_roundtrip(tmp_path):
    p = tmp_path / "pm.json"
    h = _plan_h(p)
    h.PLAN_MODES.update({"a": "plan", "b": "act"})
    C("_plan_modes_save")(h)
    assert _json.loads(p.read_text()) == {"a": "plan", "b": "act"}
    assert not (tmp_path / "pm.json.tmp").exists()
    h2 = _plan_h(p)
    C("_plan_modes_load")(h2)
    assert h2.PLAN_MODES == {"a": "plan", "b": "act"}


def test_plan_modes_load_filters_invalid_values(tmp_path):
    p = tmp_path / "pm.json"
    p.write_text(_json.dumps({"a": "plan", "b": "bogus", "c": "act", "d": 1}))
    h = _plan_h(p)
    C("_plan_modes_load")(h)
    assert h.PLAN_MODES == {"a": "plan", "c": "act"}


def test_plan_modes_load_missing_corrupt_and_nondict(tmp_path):
    h = _plan_h(tmp_path / "none.json")
    C("_plan_modes_load")(h)
    assert h.PLAN_MODES == {}
    p = tmp_path / "bad.json"
    p.write_text("{not json")
    h = _plan_h(p)
    C("_plan_modes_load")(h)
    assert h.PLAN_MODES == {}
    p.write_text("[1,2]")
    C("_plan_modes_load")(h)
    assert h.PLAN_MODES == {}


def test_plan_modes_save_error_swallowed(tmp_path):
    h = _plan_h(tmp_path / "nodir" / "pm.json")
    C("_plan_modes_save")(h)  # no exception
    assert not (tmp_path / "nodir").exists()


# ---------- _plugin_disabled_write ----------

def test_plugin_disabled_write_sorted_unique(tmp_path):
    p = tmp_path / "dis.json"
    logs = []
    h = H(_PLUGINS_DISABLED_PATH=str(p), _plugin_log=lambda *a: logs.append(a), json=_json, os=os)
    assert C("_plugin_disabled_write")(h, ["b", "a", "b", 3]) is True
    assert _json.loads(p.read_text()) == ["3", "a", "b"]
    assert logs == []


def test_plugin_disabled_write_failure_logs(tmp_path):
    logs = []
    h = H(_PLUGINS_DISABLED_PATH=str(tmp_path / "nodir" / "x.json"),
          _plugin_log=lambda *a: logs.append(a), json=_json, os=os)
    assert C("_plugin_disabled_write")(h, ["a"]) is False
    assert logs and logs[0][1] == "error"


def test_plugin_disabled_write_empty_list(tmp_path):
    p = tmp_path / "d.json"
    h = H(_PLUGINS_DISABLED_PATH=str(p), _plugin_log=lambda *a: None, json=_json, os=os)
    assert C("_plugin_disabled_write")(h, []) is True
    assert _json.loads(p.read_text()) == []


# ---------- _prov_off ----------

@pytest.mark.parametrize("p,exp", [
    ({"enabled": False}, True),
    ({"tier": "off"}, True),
    ({"tier": "DISABLED"}, True),
    ({"tier": "None"}, True),
    ({"tier": "free"}, False),
    ({}, False),
    ({"enabled": True, "tier": ""}, False),
    ({"enabled": 0}, False),  # only literal False disables
    ("str", True),
    (None, True),
    ([], True),
])
def test_prov_off(p, exp):
    assert C("_prov_off")(object(), p) is exp


# ---------- _provider_write_file ----------

def test_provider_write_file_writes_and_chmods(tmp_path):
    p = tmp_path / "prov.json"
    h = H(_provider_file_path=lambda: str(p), json=_json, os=os)
    C("_provider_write_file")(h, [{"name": "č", "tier": "x"}])
    assert _json.loads(p.read_text(encoding="utf-8")) == [{"name": "č", "tier": "x"}]
    assert oct(p.stat().st_mode & 0o777) == oct(0o600)
    assert not (tmp_path / "prov.json.tmp").exists()


def test_provider_write_file_error_propagates(tmp_path):
    h = H(_provider_file_path=lambda: str(tmp_path / "nodir" / "p.json"), json=_json, os=os)
    with pytest.raises(OSError):
        C("_provider_write_file")(h, [])


def test_provider_write_file_chmod_failure_ignored(tmp_path):
    p = tmp_path / "prov.json"

    class FOS:
        def chmod(self, *a):
            raise OSError("no")
        replace = staticmethod(os.replace)

    h = H(_provider_file_path=lambda: str(p), json=_json, os=FOS())
    C("_provider_write_file")(h, [1])
    assert _json.loads(p.read_text()) == [1]


# ---------- _push_subs_get ----------

def test_push_subs_get(tmp_path):
    p = tmp_path / "subs.json"
    h = H(_PUSH_LOCK=threading.Lock(), _PUSH_SUBS_FILE=str(p), json=_json, os=os)
    assert C("_push_subs_get")(h) == []  # missing
    p.write_text(_json.dumps([{"e": 1}]))
    assert C("_push_subs_get")(h) == [{"e": 1}]
    p.write_text(_json.dumps({"a": 1}))
    assert C("_push_subs_get")(h) == []
    p.write_text("garbage")
    assert C("_push_subs_get")(h) == []


# ---------- _recall_strip ----------

@pytest.mark.parametrize("inp,exp", [
    ("bez alata: koliko je sati", "koliko je sati"),
    ("Bez alata i bez upisa - ime?", "ime?"),
    ("bez upisa, što sam rekao", "što sam rekao"),
    ("samo iz sjećanja kaži: moje ime", "moje ime"),
    ("iz sjecanja: x", "x"),
    ("normalna poruka", "normalna poruka"),
    ("  padding  ", "padding"),
    ("", ""),
    (None, ""),
])
def test_recall_strip(inp, exp):
    assert C("_recall_strip")(H(_re=re), inp) == exp


def test_recall_strip_error_fallback():
    class BadRe:
        def sub(self, *a, **k):
            raise RuntimeError
    assert C("_recall_strip")(H(_re=BadRe()), "abc") == "abc"


# ---------- _repo_snap ----------

def _git(cwd, *a):
    subprocess.run(["git"] + list(a), cwd=cwd, check=True, capture_output=True)


def test_repo_snap_real_tmp_repo(tmp_path):
    _git(tmp_path, "init", "-q")
    f = tmp_path / "f.txt"
    f.write_text("one\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "-c", "user.email=a@b.c", "-c", "user.name=t", "commit", "-qm", "i")
    h = H(subprocess=subprocess)
    assert C("_repo_snap")(h, str(tmp_path)) == ("", True)
    f.write_text("two\n")
    d, ok = C("_repo_snap")(h, str(tmp_path))
    assert ok and "+two" in d and "-one" in d


def test_repo_snap_nonzero_and_exception():
    R = types.SimpleNamespace
    h = H(subprocess=R(run=lambda *a, **k: R(returncode=128, stdout="x")))
    assert C("_repo_snap")(h, "/x") == ("", False)

    def boom(*a, **k):
        raise FileNotFoundError
    assert C("_repo_snap")(H(subprocess=R(run=boom)), "/x") == ("", False)
    h = H(subprocess=R(run=lambda *a, **k: R(returncode=0, stdout=None)))
    assert C("_repo_snap")(h, "/x") == ("", True)


def test_repo_snap_passes_args():
    seen = {}
    R = types.SimpleNamespace

    def run(cmd, **k):
        seen.update(cmd=cmd, **k)
        return R(returncode=0, stdout="d")
    assert C("_repo_snap")(H(subprocess=R(run=run)), "/r") == ("d", True)
    assert seen["cmd"] == ["git", "diff"] and seen["cwd"] == "/r" and seen["timeout"] == 60


# ---------- _sc_rows_say ----------

def test_sc_rows_say():
    f = C("_sc_rows_say")
    assert f(None, [], "Pre") == "Pre: nema podataka."
    assert f(None, None) == ": nema podataka."
    assert f(None, [{"a": 1, "b": 2}], "P") == "P: a=1, b=2"
    assert f(None, [{"a": 1}]) == "a=1"
    assert f(None, [{"a": 1}, {"a": 2}], "P") == "P: a=1 | a=2"


def test_sc_rows_say_limits_rows_and_cols():
    f = C("_sc_rows_say")
    rows = [{"k": i} for i in range(9)]
    assert f(None, rows, "P").count("|") == 4
    wide = [{"c%d" % i: i for i in range(12)}]
    out = f(None, wide)
    assert "c7=7" in out and "c8" not in out


def test_sc_rows_say_bad_rows_fallback():
    out = C("_sc_rows_say")(None, ["notdict"], "P")
    assert out.startswith("P: ") and "notdict" in out


# ---------- _semcache_profile_ok ----------

def _sc_h(ext, prof, env):
    return H(_external_profile=lambda: ext, _profile=lambda: prof,
             os=types.SimpleNamespace(environ=env))


def test_semcache_profile_ok():
    f = C("_semcache_profile_ok")
    assert f(_sc_h(True, "general", {})) is False
    assert f(_sc_h(False, "general", {})) is True
    assert f(_sc_h(False, "code", {})) is False
    for v in ("1", "true", "ON", " yes "):
        assert f(_sc_h(False, "code", {"GAMA_SEMCACHE_CODE": v})) is True
    assert f(_sc_h(False, "code", {"GAMA_SEMCACHE_CODE": "0"})) is False
    assert f(_sc_h(True, "code", {"GAMA_SEMCACHE_CODE": "1"})) is False


# ---------- _sess_model_set ----------

def test_sess_model_set_set_and_clear():
    h = H(_SESS_MODEL={}, _SESS_MODEL_LOCK=threading.Lock())
    f = C("_sess_model_set")
    f(h, "s", "m1")
    f(h, None, 5)
    assert h._SESS_MODEL == {"s": "m1", "": "5"}
    f(h, "s", "")
    assert h._SESS_MODEL == {"": "5"}
    f(h, "zzz", None)  # pop missing is fine


def test_sess_model_set_prunes_over_4000():
    h = H(_SESS_MODEL={"k%d" % i: "m" for i in range(4000)}, _SESS_MODEL_LOCK=threading.Lock())
    C("_sess_model_set")(h, "new", "m")
    assert len(h._SESS_MODEL) == 4001 - 1000
    assert "k0" not in h._SESS_MODEL and "new" in h._SESS_MODEL


# ---------- _sess_owners_load ----------

def _own_h(path, logs):
    return H(SESS_OWNERS={}, SESS_OWNERS_FILE=str(path), SESS_OWNERS_LOCK=threading.Lock(),
             json=_json, log=lambda *a: logs.append(a), os=os)


def test_sess_owners_load_filters_non_dict(tmp_path):
    p = tmp_path / "o.json"
    p.write_text(_json.dumps({"a": {"u": 1}, "b": "x", "c": [1]}))
    logs = []
    h = _own_h(p, logs)
    C("_sess_owners_load")(h)
    assert h.SESS_OWNERS == {"a": {"u": 1}} and logs == []


def test_sess_owners_load_missing_nondict_and_corrupt(tmp_path):
    logs = []
    h = _own_h(tmp_path / "none.json", logs)
    C("_sess_owners_load")(h)
    assert h.SESS_OWNERS == {} and logs == []
    p = tmp_path / "o.json"
    p.write_text("[]")
    h = _own_h(p, logs)
    C("_sess_owners_load")(h)
    assert h.SESS_OWNERS == {} and logs == []
    p.write_text("{oops")
    C("_sess_owners_load")(h)
    assert h.SESS_OWNERS == {}
    assert logs and logs[0][0].startswith("OWNERS_LOAD_FAIL") and logs[0][1] == "error"


# ---------- _session_budget_exceeded ----------

def _bud_h(lim, cost):
    return H(_session_limit_usd=lambda: lim, _session_cost_24h=lambda sid: cost)


def test_session_budget_exceeded():
    f = C("_session_budget_exceeded")
    assert f(_bud_h(0, 99), "s") is None
    assert f(_bud_h(-1, 99), "s") is None
    assert f(_bud_h(1.0, 1.0), "s") is None  # boundary: equal is OK
    assert f(_bud_h(1.0, 0.5), "s") is None
    r = f(_bud_h(1.0, 1.23456789), "s" * 100)
    assert r["ok"] is False and r["err"] == "session_budget" and r["limit"] == 1.0
    assert r["session_cost_usd"] == 1.234568 and r["window_h"] == 24
    assert r["sid"] == "s" * 80
    assert f(_bud_h(1.0, 2), None)["sid"] == ""


# ---------- _sha256_file ----------

def test_sha256_file(tmp_path):
    p = tmp_path / "a.bin"
    data = b"x" * (1024 * 1024 + 7)
    p.write_bytes(data)
    assert C("_sha256_file")(None, p) == hashlib.sha256(data).hexdigest()
    assert C("_sha256_file")(None, str(p)) == hashlib.sha256(data).hexdigest()
    e = tmp_path / "e"
    e.write_bytes(b"")
    assert C("_sha256_file")(None, e) == hashlib.sha256(b"").hexdigest()


def test_sha256_file_errors(tmp_path):
    assert C("_sha256_file")(None, tmp_path / "missing") is None
    assert C("_sha256_file")(None, tmp_path) is None  # directory


# ---------- _sid_dir_set / _sid_last_dir_set ----------

def test_sid_dir_set(tmp_path):
    f = tmp_path / "x.txt"
    h = H(_SID_LAST_DIR={}, os=os)
    C("_sid_dir_set")(h, "s", str(f))
    assert h._SID_LAST_DIR == {"s": str(tmp_path)}
    C("_sid_dir_set")(h, None, str(f))
    assert h._SID_LAST_DIR[""] == str(tmp_path)


def test_sid_dir_set_nonexistent_dir_ignored(tmp_path):
    h = H(_SID_LAST_DIR={}, os=os)
    C("_sid_dir_set")(h, "s", str(tmp_path / "no" / "x.txt"))
    assert h._SID_LAST_DIR == {}


def test_sid_dir_set_evicts_oldest(tmp_path):
    h = H(_SID_LAST_DIR={"k%d" % i: "d" for i in range(200)}, os=os)
    C("_sid_dir_set")(h, "new", str(tmp_path / "f"))
    assert len(h._SID_LAST_DIR) == 200
    assert "k0" not in h._SID_LAST_DIR and "new" in h._SID_LAST_DIR


def test_sid_last_dir_set_explicit_and_current_sid(tmp_path):
    h = H(_SID_LAST_DIR={}, _cur_sid_now=lambda: "cur", os=os)
    C("_sid_last_dir_set")(h, str(tmp_path / "f"))
    assert h._SID_LAST_DIR == {"cur": str(tmp_path)}
    C("_sid_last_dir_set")(h, str(tmp_path / "f"), sid="explicit")
    assert h._SID_LAST_DIR["explicit"] == str(tmp_path)
    C("_sid_last_dir_set")(h, str(tmp_path / "f"), sid="")  # "" is not None -> used as is
    assert "" in h._SID_LAST_DIR


def test_sid_last_dir_set_no_cur_sid_and_bad_dir(tmp_path):
    h = H(_SID_LAST_DIR={}, _cur_sid_now=lambda: None, os=os)
    C("_sid_last_dir_set")(h, str(tmp_path / "f"))
    assert h._SID_LAST_DIR == {"": str(tmp_path)}
    h2 = H(_SID_LAST_DIR={}, _cur_sid_now=lambda: "c", os=os)
    C("_sid_last_dir_set")(h2, str(tmp_path / "no" / "f"))
    assert h2._SID_LAST_DIR == {}


def test_sid_last_dir_set_evicts(tmp_path):
    h = H(_SID_LAST_DIR={"k%d" % i: "d" for i in range(200)}, _cur_sid_now=lambda: "c", os=os)
    C("_sid_last_dir_set")(h, str(tmp_path / "f"))
    assert len(h._SID_LAST_DIR) == 200 and "k0" not in h._SID_LAST_DIR


# ---------- _stale_read_other_session ----------

def test_stale_read_other_session_with_fake_module(monkeypatch):
    seen = []

    def check_write(sid, path):
        seen.append((sid, path))
        return {"conflict": True, "other_sids": ("a", "b")}
    monkeypatch.setitem(sys.modules, "gama_file_conflict", types.SimpleNamespace(check_write=check_write))
    h = H(_fc_sid=lambda s: "fc-" + str(s))
    assert C("_stale_read_other_session")(h, "S", "/p") == ["a", "b"]
    assert seen == [("fc-S", "/p")]


@pytest.mark.parametrize("res", [
    {"conflict": False, "other_sids": ["a"]},
    {"conflict": True, "other_sids": []},
    {"conflict": True},
    {},
])
def test_stale_read_other_session_no_conflict(monkeypatch, res):
    monkeypatch.setitem(sys.modules, "gama_file_conflict",
                        types.SimpleNamespace(check_write=lambda s, p: res))
    assert C("_stale_read_other_session")(H(_fc_sid=lambda s: s), "S", "/p") == []


def test_stale_read_other_session_errors_swallowed(monkeypatch):
    def boom(s, p):
        raise RuntimeError
    monkeypatch.setitem(sys.modules, "gama_file_conflict", types.SimpleNamespace(check_write=boom))
    assert C("_stale_read_other_session")(H(_fc_sid=lambda s: s), "S", "/p") == []
    monkeypatch.setitem(sys.modules, "gama_file_conflict", None)  # import fails
    assert C("_stale_read_other_session")(H(_fc_sid=lambda s: s), "S", "/p") == []


# ---------- _stop_gen_bump ----------

def test_stop_gen_bump():
    h = H(_STOP_GEN={}, _STOP_GEN_LOCK=threading.Lock())
    f = C("_stop_gen_bump")
    assert f(h, "s") == 1 and f(h, " s ") == 2 and f(h, "t") == 1
    assert f(h, "") == 0 and f(h, None) == 0 and f(h, "  ") == 0
    assert h._STOP_GEN == {"s": 2, "t": 1}


def test_stop_gen_bump_clears_over_5000():
    h = H(_STOP_GEN={"k%d" % i: 1 for i in range(5001)}, _STOP_GEN_LOCK=threading.Lock())
    with pytest.raises(KeyError):
        C("_stop_gen_bump")(h, "s")  # clear() then lookup of the cleared key
    assert h._STOP_GEN == {}


# ---------- _stream_unregister ----------

def test_stream_unregister():
    q1, q2 = queue.Queue(), queue.Queue()
    h = H(_STREAM_LOCK=threading.Lock(), _STREAM_SUBS=[q1, q2], _STREAM_SID_MAP={q1: "s", q2: "t"})
    C("_stream_unregister")(h, q1)
    assert h._STREAM_SUBS == [q2] and h._STREAM_SID_MAP == {q2: "t"}
    C("_stream_unregister")(h, q1)  # idempotent
    assert h._STREAM_SUBS == [q2]


def test_stream_unregister_unknown_queue_ok():
    q = queue.Queue()
    h = H(_STREAM_LOCK=threading.Lock(), _STREAM_SUBS=[], _STREAM_SID_MAP={})
    C("_stream_unregister")(h, q)
    assert h._STREAM_SUBS == []


# ---------- _streamed_sid_mark ----------

def test_streamed_sid_mark():
    h = H(_STREAMED_LOCK=threading.Lock(), _STREAMED_SIDS=set())
    f = C("_streamed_sid_mark")
    f(h, "a")
    f(h, "")
    f(h, None)
    f(h, 5)
    assert h._STREAMED_SIDS == {"a", "5"}


def test_streamed_sid_mark_clears_over_2000():
    h = H(_STREAMED_LOCK=threading.Lock(), _STREAMED_SIDS={str(i) for i in range(2001)})
    C("_streamed_sid_mark")(h, "new")
    assert h._STREAMED_SIDS == {"new"}


# ---------- _sub_parent_of ----------

def test_sub_parent_of():
    h = H(_ACTIVE_SUBS={"sub-1": {"parent_sid": "p"}, "sub-2": {}, "x": {"parent_sid": "q"}},
          _ACTIVE_SUBS_LOCK=threading.Lock())
    f = C("_sub_parent_of")
    assert f(h, "sub-1") == "p"
    assert f(h, "sub-2") == ""
    assert f(h, "sub-missing") == ""
    assert f(h, "x") == ""  # not a sub- sid
    assert f(h, None) == ""


def test_sub_parent_of_error_swallowed():
    h = H(_ACTIVE_SUBS={"sub-1": "notdict"}, _ACTIVE_SUBS_LOCK=threading.Lock())
    assert C("_sub_parent_of")(h, "sub-1") == ""


# ---------- _subagent_active_set ----------

def test_subagent_active_set_copies_record():
    h = H(_ACTIVE_SUBS={}, _ACTIVE_SUBS_LOCK=threading.Lock())
    rec = {"status": "running"}
    C("_subagent_active_set")(h, "sub-1", rec)
    rec["status"] = "changed"
    assert h._ACTIVE_SUBS == {"sub-1": {"status": "running"}}
    C("_subagent_active_set")(h, None, {})
    assert "" in h._ACTIVE_SUBS


def test_subagent_active_set_prunes_finished_only():
    subs = {"k%d" % i: {"status": "done"} for i in range(250)}
    subs.update({"r%d" % i: {"status": "running"} for i in range(251)})
    h = H(_ACTIVE_SUBS=subs, _ACTIVE_SUBS_LOCK=threading.Lock())
    C("_subagent_active_set")(h, "new", {"status": "running"})
    assert not any(k.startswith("k") for k in h._ACTIVE_SUBS)
    assert "new" in h._ACTIVE_SUBS and len(h._ACTIVE_SUBS) == 252


def test_subagent_active_set_bad_rec_swallowed():
    h = H(_ACTIVE_SUBS={}, _ACTIVE_SUBS_LOCK=threading.Lock())
    C("_subagent_active_set")(h, "s", 5)  # dict(5) fails, swallowed
    assert h._ACTIVE_SUBS == {}


# ---------- _subagent_owner ----------

def test_subagent_owner():
    cv = contextvars.ContextVar("cv", default="")
    h = H(_CUR_SID_V=cv)
    f = C("_subagent_owner")
    assert f(h) == "local"
    assert f(h, "  own ") == "own"
    cv.set(" sub-9 ")
    assert f(h) == "sub-9"
    assert f(h, "x") == "x"
    assert f(h, "   ") == "sub-9"
    cv.set(None)
    assert f(h) == "local"


def test_subagent_owner_broken_var():
    class Bad:
        def get(self):
            raise RuntimeError
    assert C("_subagent_owner")(H(_CUR_SID_V=Bad())) == "local"


# ---------- _tail_drain ----------

def test_tail_drain_idle_true():
    h = H(_TAIL_Q=queue.Queue(), time=time)
    assert C("_tail_drain")(h) is True
    assert C("_tail_drain")(h, timeout=0) is True


def test_tail_drain_timeout_false():
    q = queue.Queue()
    q.put(1)  # unfinished
    h = H(_TAIL_Q=q, time=time)
    t0 = time.time()
    assert C("_tail_drain")(h, timeout=0.1) is False
    assert time.time() - t0 < 2


def test_tail_drain_waits_until_done():
    q = queue.Queue()
    q.put(1)
    h = H(_TAIL_Q=q, time=time)

    def fin():
        time.sleep(0.1)
        q.get()
        q.task_done()
    t = threading.Thread(target=fin)
    t.start()
    assert C("_tail_drain")(h, timeout=5) is True
    t.join()


def test_tail_drain_error_false():
    h = H(_TAIL_Q=object(), time=time)
    assert C("_tail_drain")(h) is False


# ---------- _tool_mode_admin ----------

def _adm_h(ext=False, tok="", owner=(), admin=(), isowner=()):
    cv = contextvars.ContextVar("t", default=tok)
    return H(_CUR_TOKEN_V=cv, _external_profile=lambda: ext,
             _owner_token_ok=lambda t: t in owner,
             _token_admin_ok=lambda t: t in admin,
             _is_owner_token=lambda t: t in isowner)


def test_tool_mode_admin_paths():
    f = C("_tool_mode_admin")
    assert f(_adm_h(ext=True, tok="t", owner=("t",))) is False
    assert f(_adm_h(tok="")) is False
    assert f(_adm_h(tok="t")) is False
    assert f(_adm_h(tok="t", owner=("t",))) is True
    assert f(_adm_h(tok="t", admin=("t",))) is True
    assert f(_adm_h(tok="t", isowner=("t",))) is True
    assert f(_adm_h(tok="", owner=("z",)), "z") is True  # explicit tok overrides context
    assert f(_adm_h(tok="t", owner=("t",)), "") is False  # explicit "" -> not contextvar


def test_tool_mode_admin_exception_false():
    h = _adm_h(tok="t")
    h._owner_token_ok = lambda t: 1 / 0
    assert C("_tool_mode_admin")(h) is False


# ---------- _turn_reason_get ----------

def _tr_h(chunks=None, reason=None, mx=10):
    return H(HIST_REASON_MAX=mx, _TURN_REASON=reason or {}, _TURN_REASON_CHUNKS=chunks or {},
             _TURN_REASON_LOCK=threading.Lock())


def test_turn_reason_get():
    f = C("_turn_reason_get")
    h = _tr_h(chunks={"s": ["ab", "cd"]}, reason={"s": "old", "t": "plain"})
    assert f(h, "s") == "abcd"
    assert f(h, " s ") == "abcd"
    assert f(h, "t") == "plain"
    assert f(h, "none") == ""
    assert f(h, None) == ""


def test_turn_reason_get_tail_truncation_and_empty_chunks():
    f = C("_turn_reason_get")
    h = _tr_h(chunks={"s": ["0123456789", "ABCDE"], "e": []}, reason={"e": "fallback"}, mx=10)
    assert f(h, "s") == "56789ABCDE"
    assert f(h, "e") == "fallback"


def test_turn_reason_get_non_str_chunks():
    assert C("_turn_reason_get")(_tr_h(chunks={"s": [1, 2]}), "s") == "12"


# ---------- _vision_sanitize ----------

@pytest.mark.parametrize("inp,exp", [
    ('{"label": "Gumb OK", "bbox": [1,2]}', "Na ekranu: Gumb OK"),
    ('[{"label":"Menu"}]', "Na ekranu: Menu"),
    ('  {"bbox": [1]}', "Na slici je element interfejsa."),
    ('text with bbox inside', "Na slici je element interfejsa."),
    ('{"label": "x"}', "Na slici je element interfejsa."),  # label <2 chars
    ("A cat on a table", "A cat on a table"),
    ("", ""),
    (None, ""),
])
def test_vision_sanitize(inp, exp):
    assert C("_vision_sanitize")(H(_re=re), inp) == exp


def test_vision_sanitize_error_fallback():
    class BadRe:
        def match(self, *a):
            raise RuntimeError
    assert C("_vision_sanitize")(H(_re=BadRe()), "hi") == "hi"


# ---------- eyes_ticket_make ----------

def test_eyes_ticket_make_format_and_signature():
    h = H(_eyes_secret=lambda: b"sekret")
    t = C("eyes_ticket_make")(h, "Node1", ttl=100)
    exp_s, sig = t.split(".")
    exp = int(exp_s)
    assert abs(exp - (int(time.time()) + 100)) <= 2
    import hmac
    want = hmac.new(b"sekret", ("node1|%d" % exp).encode(), hashlib.sha256).hexdigest()[:32]
    assert sig == want and len(sig) == 32


def test_eyes_ticket_make_node_case_insensitive_and_secret_dependent():
    f = C("eyes_ticket_make")
    a = f(H(_eyes_secret=lambda: b"k"), "NODE", ttl=10000)
    b = f(H(_eyes_secret=lambda: b"k"), "node", ttl=10000)
    c = f(H(_eyes_secret=lambda: b"other"), "node", ttl=10000)
    if a.split(".")[0] == b.split(".")[0]:
        assert a == b
    assert a.split(".")[1] != c.split(".")[1] or a.split(".")[0] != c.split(".")[0]


def test_eyes_ticket_make_errors_return_empty():
    f = C("eyes_ticket_make")
    assert f(H(_eyes_secret=lambda: b"k"), "n", ttl="bad") == ""
    assert f(H(_eyes_secret=lambda: 1 / 0), "n") == ""
    assert f(H(_eyes_secret=lambda: "notbytes"), "n") == ""


# ---------- tool_managed_policy ----------

def _mp_h(load_res=({"rules": 1}, None), act_res="ALLOW"):
    calls = {}

    def load(force=False):
        calls["force"] = force
        return load_res

    def act(tool, args):
        calls["act"] = (tool, args)
        return act_res
    h = H(_MANAGED={"mtime": 42.0}, _managed_action=act, _managed_load=load,
          _managed_path=lambda: "/p/pol.json")
    return h, calls


def test_tool_managed_policy_status_reload_list():
    f = C("tool_managed_policy")
    h, calls = _mp_h()
    r = f(h)  # default -> status
    assert r == {"ok": True, "action": "status", "path": "/p/pol.json", "mtime": 42.0,
                 "policy": {"rules": 1}, "err": None}
    assert calls["force"] is False
    assert f(h, {"action": " LIST "})["action"] == "list"
    r = f(h, {"action": "reload"})
    assert r["action"] == "reload" and calls["force"] is True
    assert f(h, "notdict")["action"] == "status"
    assert f(h, {"action": None})["action"] == "status"


def test_tool_managed_policy_error_from_load():
    h, _ = _mp_h(load_res=(None, "bad json"))
    r = C("tool_managed_policy")(h, {"action": "status"})
    assert r["ok"] is False and r["err"] == "bad json" and r["policy"] is None


def test_tool_managed_policy_check():
    h, calls = _mp_h(act_res={"allow": False})
    f = C("tool_managed_policy")
    assert f(h, {"action": "check", "tool": "bash", "args": {"c": 1}}) == {"ok": True, "result": {"allow": False}}
    assert calls["act"] == ("bash", {"c": 1})
    f(h, {"action": "test"})
    assert calls["act"] == ("", {})


def test_tool_managed_policy_unknown_action():
    h, _ = _mp_h()
    r = C("tool_managed_policy")(h, {"action": "nuke"})
    assert r["ok"] is False and "unknown action" in r["err"]
