"""Batch 156 contracts for gama_core.runtime.small_helpers (wrappers forward live harness namespace)."""

import hashlib
import json
import os
import subprocess
import sys
import textwrap
import threading
import time
import types
from importlib import import_module
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
MODULE = "gama_core.runtime.small_helpers"


def _h(**values):
    return types.SimpleNamespace(**values)


def _core(name):
    try:
        mod = import_module(MODULE)
    except ModuleNotFoundError as exc:
        if exc.name in (MODULE, "gama_core.runtime"):
            pytest.skip(f"extracted Batch 156 module is not present: {MODULE}")
        raise
    fn = getattr(mod, name, None)
    if fn is None:
        pytest.skip(f"{MODULE}.{name} not present")
    return fn


# ---------------------------------------------------------------- (A) subprocess
_SCRIPT = textwrap.dedent(
    """
    import json, os, sys, threading
    sys.path.insert(0, %(root)r)
    import gama_harness as h
    R = {}
    def env(k, v):
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v

    for v in (None, "0", "2", "9", "-4", "abc"):
        env("GAMA_PROV_RETRY_ATTEMPTS", v)
        R["retry_%%s" %% v] = h._prov_retry_attempts()
    env("GAMA_PROV_RETRY_ATTEMPTS", None)
    R["retryable"] = [h._prov_retryable_status(c) for c in (429, 503, "502", 200, 404, None, "x")]
    R["key_ok"] = [h._llm_key_ok(k) for k in ("", None, "short", "  sk-abcdefghij  ")]
    r = h._llm_onboarding_response()
    R["onboard"] = [r.get("ok"), bool(r.get("err")), bool(r.get("hint"))]
    env("GAMA_DAILY_BUDGET", "3.5"); R["budget_ok"] = h._daily_budget_usd()
    env("GAMA_DAILY_BUDGET", "zzz"); R["budget_bad"] = h._daily_budget_usd()
    env("GAMA_DAILY_BUDGET", None)
    h._req_model_set("model-x"); R["req_model"] = h._req_model_get()
    h._req_model_set(None); R["req_model_empty"] = h._req_model_get()
    env("GAMA_OPENCODE_EST_USD", "0.25"); R["esc"] = h._esc_est_usd()
    env("GAMA_OPENCODE_EST_USD", "-1"); R["esc_neg"] = h._esc_est_usd()
    env("GAMA_OPENCODE_EST_USD", "bad"); R["esc_bad"] = h._esc_est_usd()
    env("GAMA_OPENCODE_EST_USD", None)
    raw = bytes(range(256))
    enc = h._b64u_enc(raw)
    R["b64"] = [("=" not in enc), h._b64u_dec(enc) == raw, h._b64u_dec("") == b""]
    R["ui_key"] = [h._ui_key("tok"), h._ui_key("tok"), h._ui_key("other"), h._ui_key(None)]
    R["num_variants"] = sorted(h._num_variants("1.234,50"))
    R["num_empty"] = sorted(h._num_variants(""))
    R["stop"] = [h._stop_hash("a"), h._stop_hash("a"), h._stop_hash("b"),
                 h._stop_client_key("t"), h._stop_client_key("t"), h._stop_client_key("  "), h._stop_client_key(None)]
    R["mojibake"] = [h._looks_mojibake(""), h._looks_mojibake(None), h._looks_mojibake("plain ascii")]
    R["lean"] = [h._lean_tool_name({"function": {"name": "a"}}), h._lean_tool_name({"name": "b"}),
                 h._lean_tool_name(None), h._lean_tool_name({})]
    R["plan_before"] = h._plan_mode_active()
    h._plan_mode_set("plan"); R["plan_on"] = h._plan_mode_active()
    h._plan_mode_set(""); R["plan_off"] = h._plan_mode_active()
    R["hook_before"] = h._hook_stop_get("s1")
    h._hook_stop_set("s1"); R["hook_set"] = [h._hook_stop_get("s1"), h._hook_stop_get("s2")]
    h._hook_stop_clear("s1"); R["hook_clear"] = h._hook_stop_get("s1")
    h._mm_images_clear(); R["mm_empty"] = h._mm_images_get()
    h._mm_images_set([{"a": 1}, "junk", {"b": 2}]); R["mm_set"] = h._mm_images_get()
    h._mm_images_clear(); R["mm_clear"] = h._mm_images_get()
    env("GAMA_HEALTH_CACHE_TTL", "1.5"); R["ttl"] = h._health_cache_ttl()
    env("GAMA_HEALTH_CACHE_TTL", "999"); R["ttl_hi"] = h._health_cache_ttl()
    env("GAMA_HEALTH_CACHE_TTL", "0"); R["ttl_lo"] = h._health_cache_ttl()
    env("GAMA_HEALTH_CACHE_TTL", None)
    R["ponuda"] = [h._ponuda_dec("1,5") == h._ponuda_num("1,5"), h._ponuda_dec("") == h._ponuda_num("")]
    R["hist_sig"] = [h._hist_sig("a   b\\n c") == h._hist_sig("a b c"), h._hist_sig("x") == h._hist_sig("x")]
    R["delete_intent"] = [isinstance(h._delete_intent("please delete the file"), bool), h._delete_intent(""),
                          h._delete_intent(None)]
    R["diag"] = [isinstance(h._diag_phrase("x"), bool), h._diag_phrase(""), h._diag_phrase(None)]
    R["fc_empty"] = h._fc_empty_check()
    env("GAMA_CONV_MEMORY", None); R["conv_default"] = h._conv_mem_enabled()
    for v in ("0", "false", "OFF", "no"):
        env("GAMA_CONV_MEMORY", v); R["conv_" + v] = h._conv_mem_enabled()
    env("GAMA_CONV_MEMORY", "1"); R["conv_on"] = h._conv_mem_enabled()
    env("GAMA_CONV_MEMORY", None)
    env("GAMA_APPROVALS_TTL", "1"); R["appr_ttl_min"] = h._approvals_ttl()
    env("GAMA_APPROVALS_TTL", "77"); R["appr_ttl"] = h._approvals_ttl()
    env("GAMA_APPROVALS_TTL", "x"); R["appr_ttl_bad"] = h._approvals_ttl()
    env("GAMA_APPROVALS_TTL", None)
    env("GAMA_APPROVALS_MAX", "0"); R["appr_max_min"] = h._approvals_max()
    env("GAMA_APPROVALS_MAX", "12"); R["appr_max"] = h._approvals_max()
    env("GAMA_APPROVALS_MAX", None)
    env("GAMA_DEFERRED_K", "7"); R["dk"] = h._deferred_k()
    env("GAMA_DEFERRED_K", "-3"); R["dk_neg"] = h._deferred_k()
    env("GAMA_DEFERRED_K", "q"); R["dk_bad"] = h._deferred_k()
    env("GAMA_DEFERRED_K", None)
    env("GAMA_DEFERRED_TOPUP", "4"); R["dt"] = h._deferred_topup()
    env("GAMA_DEFERRED_TOPUP", "q"); R["dt_bad"] = h._deferred_topup()
    env("GAMA_DEFERRED_TOPUP", None)
    print("RESULT_JSON=" + json.dumps(R))
    """
)


@pytest.fixture(scope="module")
def sub(tmp_path_factory):
    data = tmp_path_factory.mktemp("gama_data")
    env = dict(os.environ)
    env["GAMA_DATA_DIR"] = str(data)
    env["GAMA_LSP_WARMUP"] = "0"
    proc = subprocess.run(
        [sys.executable, "-c", _SCRIPT % {"root": str(ROOT)}],
        env=env, cwd=str(data), capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr[-3000:]
    line = [l for l in proc.stdout.splitlines() if l.startswith("RESULT_JSON=")][-1]
    return json.loads(line[len("RESULT_JSON="):])


def test_a_retry_and_status(sub):
    assert sub["retry_None"] == 1
    assert sub["retry_0"] == 0
    assert sub["retry_2"] == 2
    assert sub["retry_9"] == 3
    assert sub["retry_-4"] == 0
    assert sub["retry_abc"] == 1
    assert sub["retryable"] == [True, True, True, False, False, False, False]


def test_a_llm_and_budget(sub):
    assert sub["key_ok"] == [False, False, False, True]
    assert sub["onboard"] == [False, True, True]
    assert sub["budget_ok"] == 3.5
    assert sub["budget_bad"] == 2.0
    assert sub["req_model"] == "model-x"
    assert sub["req_model_empty"] == ""
    assert sub["esc"] == 0.25
    assert sub["esc_neg"] == 0.0
    assert sub["esc_bad"] == 0.01


def test_a_encoding_and_keys(sub):
    assert sub["b64"] == [True, True, True]
    k1, k2, k3, k4 = sub["ui_key"]
    assert k1 == k2 and k1 != k3 and len(k1) == 16 and len(k4) == 16
    h1, h2, h3, c1, c2, c3, c4 = sub["stop"]
    assert h1 == h2 != h3 and len(h1) == 24
    assert c1 == c2 and len(c1) == 24 and c3 == "" and c4 == ""
    assert "1.234,50" in sub["num_variants"] and "1234.50" in sub["num_variants"]
    assert sub["num_empty"] == []


def test_a_text_and_tools(sub):
    assert sub["mojibake"] == [False, False, False]
    assert sub["lean"] == ["a", "b", "", ""]
    assert sub["ponuda"] == [True, True]
    assert sub["hist_sig"] == [True, True]
    assert sub["delete_intent"][1:] == [False, False] and sub["delete_intent"][0] is True
    assert sub["diag"][1:] == [False, False]
    assert sub["fc_empty"] == {"conflict": False, "warning": None, "other_sids": [],
                               "expected_sha": None, "current_sha": None, "mtime_changed": False}


def test_a_state_setters(sub):
    assert sub["plan_before"] is False and sub["plan_on"] is True and sub["plan_off"] is False
    assert sub["hook_before"] is False
    assert sub["hook_set"] == [True, False]
    assert sub["hook_clear"] is False
    assert sub["mm_empty"] == []
    assert sub["mm_set"] == [{"a": 1}, {"b": 2}]
    assert sub["mm_clear"] == []


def test_a_env_knobs(sub):
    assert sub["ttl"] == 1.5 and sub["ttl_hi"] == 30.0 and sub["ttl_lo"] == 0.1
    assert sub["conv_default"] is True and sub["conv_on"] is True
    assert not any(sub["conv_" + v] for v in ("0", "false", "OFF", "no"))
    assert sub["appr_ttl_min"] == 5 and sub["appr_ttl"] == 77 and sub["appr_ttl_bad"] == 300
    assert sub["appr_max_min"] == 1 and sub["appr_max"] == 12
    assert sub["dk"] == 7 and sub["dk_neg"] == 0 and sub["dk_bad"] == 40
    assert sub["dt"] == 4 and sub["dt_bad"] == 10


# ---------------------------------------------------------------- (B) core + fake harness
def test_b_prov_dead_remaining_reads_live_attrs():
    fn = _core("_prov_dead_remaining")
    h = _h(DEAD_UNTIL={"dk-p": 150.0}, _prov_dk=lambda p, m=None: "dk-" + p,
           _prov_legacy_dk=lambda p: "legacy-" + p, time=types.SimpleNamespace(time=lambda: 100.0))
    assert fn(h, "p", now=100.0) == 50.0
    assert fn(h, "p", now=200.0) == 0.0
    h.DEAD_UNTIL["legacy-p"] = 400.0
    assert fn(h, "p", now=100.0) == 300.0


def test_b_queue_get_uses_live_lock_and_loader():
    fn = _core("_queue_get")
    h = _h(_QUEUE_LOCK=threading.Lock(), _queue_load_all=lambda: {"s": ["a", "b"], "bad": "x"})
    assert fn(h, "s") == ["a", "b"]
    assert fn(h, "bad") == []
    assert fn(h, None) == []
    h._queue_load_all = lambda: {"s": ["z"]}
    assert fn(h, "s") == ["z"]


def test_b_stop_client_file_and_age(tmp_path):
    key_fn = _core("_stop_client_key")
    file_fn = _core("_stop_client_file")
    age_fn = _core("_stop_age")
    h = _h(WORKDIR=str(tmp_path), os=os, hashlib=hashlib, time=time)
    h._stop_client_key = lambda t: key_fn(h, t)
    p = file_fn(h, "tok")
    assert p.startswith(str(tmp_path)) and p.endswith(".txt") and "stop_client_" in p
    assert file_fn(h, "") == ""
    h.WORKDIR = str(tmp_path / "other")
    assert file_fn(h, "tok").startswith(h.WORKDIR)
    f = tmp_path / "x"
    f.write_text("1")
    assert age_fn(h, str(f)) >= 0.0
    assert age_fn(h, str(tmp_path / "missing")) is None


def test_b_todo_path_and_session_name():
    todo = _core("_todo_path")
    name = _core("_session_name_get")
    h = _h(os=os, _todo_sid_safe=lambda s: str(s or "").strip(), _TODOS_DIR="/td",
           SESS_META={"s1": {"name": "Nice"}})
    assert todo(h, "abc") == os.path.join("/td", "abc.json")
    assert todo(h, "") == ""
    h._TODOS_DIR = "/other"
    assert todo(h, "abc") == os.path.join("/other", "abc.json")
    assert name(h, "s1") == "Nice"
    assert name(h, "nope") == ""
    h.SESS_META["s1"]["name"] = "Changed"
    assert name(h, "s1") == "Changed"


def test_b_plan_sid_mode_and_hook_stop():
    plan = _core("_plan_sid_mode")
    get = _core("_hook_stop_get")
    h = _h(PLAN_MODES_LOCK=threading.Lock(), PLAN_MODES={"s": "plan"},
           _HOOK_STOP_LOCK=threading.Lock(), _HOOK_STOP={"s": True})
    assert plan(h, "s") == "plan" and plan(h, "x") == ""
    h.PLAN_MODES["x"] = "build"
    assert plan(h, "x") == "build"
    assert get(h, "s") is True and get(h, "q") is False
    h._HOOK_STOP.clear()
    assert get(h, "s") is False


def test_b_bg_get_returns_copy():
    fn = _core("_bg_get")
    h = _h(_BG_LOCK=threading.Lock(), _BG_JOBS={"j": {"state": "run"}, "n": 3})
    r = fn(h, "j")
    assert r == {"state": "run"}
    r["state"] = "mut"
    assert h._BG_JOBS["j"]["state"] == "run"
    assert fn(h, "n") is None and fn(h, "zz") is None
    h._BG_JOBS["j"]["state"] = "done"
    assert fn(h, "j") == {"state": "done"}


def test_b_managed_path_env_and_attr(monkeypatch):
    fn = _core("_managed_path")
    h = _h(os=os, MANAGED_POLICY_FILE="/etc/default-policy.json")
    monkeypatch.delenv("GAMA_MANAGED_POLICY", raising=False)
    assert fn(h) == "/etc/default-policy.json"
    h.MANAGED_POLICY_FILE = "/etc/new.json"
    assert fn(h) == "/etc/new.json"
    monkeypatch.setenv("GAMA_MANAGED_POLICY", "/tmp/env-policy.json")
    assert fn(h) == "/tmp/env-policy.json"


def test_b_semcache_state(monkeypatch):
    fn = _core("_semcache_state")
    sc = pytest.importorskip("gama_semcache")
    monkeypatch.setattr(sc, "DB", "/tmp/fake.db", raising=False)
    monkeypatch.setattr(sc, "TTL", 11, raising=False)
    monkeypatch.setattr(sc, "THR", 0.5, raising=False)
    monkeypatch.setattr(sc, "MAX", 9, raising=False)
    res = fn(_h())
    assert res == (sc, "/tmp/fake.db", 11, 0.5, 9)


def test_b_hook_stop_set_clear_and_plan_mode_contextvar():
    setf = _core("_hook_stop_set")
    clr = _core("_hook_stop_clear")
    h = _h(_HOOK_STOP_LOCK=threading.Lock(), _HOOK_STOP={})
    setf(h, "a")
    assert h._HOOK_STOP == {"a": True}
    clr(h, "a")
    clr(h, "missing")
    assert h._HOOK_STOP == {}


# ---------------------------------------------------------------- (C) wrapper sees live harness change
@pytest.fixture(scope="module")
def harness_mod(tmp_path_factory):
    # Import in-process with isolated data dir; fall back to skip if import is too heavy/unsafe.
    data = tmp_path_factory.mktemp("gama_data_c")
    old = {k: os.environ.get(k) for k in ("GAMA_DATA_DIR", "GAMA_LSP_WARMUP")}
    os.environ["GAMA_DATA_DIR"] = str(data)
    os.environ["GAMA_LSP_WARMUP"] = "0"
    sys.path.insert(0, str(ROOT))
    try:
        import gama_harness as h
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"cannot import gama_harness in-process: {exc}")
    yield h
    for k, v in old.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def test_c_wrapper_session_name_sees_monkeypatched_meta(harness_mod, monkeypatch):
    _core("_session_name_get")
    monkeypatch.setattr(harness_mod, "SESS_META", {"sx": {"name": "live-1"}})
    assert harness_mod._session_name_get("sx") == "live-1"
    monkeypatch.setattr(harness_mod, "SESS_META", {"sx": {"name": "live-2"}})
    assert harness_mod._session_name_get("sx") == "live-2"


def test_c_wrapper_todo_path_sees_monkeypatched_dir(harness_mod, monkeypatch):
    _core("_todo_path")
    monkeypatch.setattr(harness_mod, "_TODOS_DIR", "/live/a")
    monkeypatch.setattr(harness_mod, "_todo_sid_safe", lambda s: "S" if s else "")
    assert harness_mod._todo_path("q") == os.path.join("/live/a", "S.json")
    monkeypatch.setattr(harness_mod, "_TODOS_DIR", "/live/b")
    assert harness_mod._todo_path("q") == os.path.join("/live/b", "S.json")
    assert harness_mod._todo_path("") == ""


def test_c_wrapper_managed_path_sees_monkeypatched_default(harness_mod, monkeypatch):
    _core("_managed_path")
    monkeypatch.delenv("GAMA_MANAGED_POLICY", raising=False)
    monkeypatch.setattr(harness_mod, "MANAGED_POLICY_FILE", "/live/policy.json")
    assert harness_mod._managed_path() == "/live/policy.json"
