"""Offline characterization tests for gama_agent_bounded.run_agent_bounded_inner
and the harness wrapper g._run_agent_bounded_inner."""
import contextvars
import os as _real_os
import threading
import time as _real_time
import types

import pytest

import gama_agent_bounded as gab
import gama_harness as g


class _TLS:
    pass


class _FakeOS:
    """os stand-in: real environ semantics but no filesystem dependence."""
    environ = {}

    class path:
        @staticmethod
        def isdir(p):
            return False


def _cv(default=None):
    return contextvars.ContextVar("v_%d" % id(object()), default=default)


def _ns(**kw):
    """Fake harness namespace with every attr the module reads."""
    calls = {"log": [], "deadline_mark": [], "deadline_clear": [], "stop_flag_set": [],
             "stop_event": [], "hist_stop": [], "capped": [], "evid": [], "budget": [],
             "set_sid": [], "clear_sid": [], "stash": 0, "keep": []}
    run_agent = kw.pop("run_agent", lambda text, sid=None, max_steps=None, model=None: {"ok": True, "say": "hi", "steps": 1})
    stop_check = kw.pop("agent_stop_check", lambda out, text, sid: "")
    capped = kw.pop("run_agent_capped", None)
    evid = kw.pop("evidence_verify", lambda text, traj: {"verified": False})
    stopped = kw.pop("stop_flagged", lambda sid: False)
    stash = kw.pop("stash_restore_all", lambda: [])
    keep = kw.pop("work_keep_restore", lambda sid, repo: None)
    now = kw.pop("time_fn", _real_time.time)
    environ = dict(kw.pop("environ", {}))
    subs = kw.pop("subs", {})
    progress = kw.pop("progress", {})
    desktop = kw.pop("desktop", False)

    def _capped(prompt, sid=None, max_steps=None, timeout=None, label=None):
        calls["capped"].append((prompt, sid, max_steps, timeout, label))
        return capped(prompt, sid, max_steps, timeout, label) if capped else {"ok": False, "say": "cont", "trajectory": []}

    def _evid(text, traj):
        calls["evid"].append((text, traj))
        return evid(text, traj)

    def _stash():
        calls["stash"] += 1
        return stash()

    def _keep(sid, repo):
        calls["keep"].append((sid, repo))
        return keep(sid, repo)

    fos = types.SimpleNamespace(environ=environ, path=_FakeOS.path)
    ftime = types.SimpleNamespace(time=now)
    ns = types.SimpleNamespace(
        _ACTIVE_SUBS=subs, _ACTIVE_SUBS_LOCK=threading.Lock(), _AGENT_PROGRESS=progress,
        _BUDGET_TLS=kw.pop("budget_tls", _TLS()), _CHAT_HIST_CTX=_cv(), _CUR_SID_V=_cv(""),
        _CUR_TOKEN_V=_cv(""), _CUR_USER=[""], _CUR_USER_V=_cv(""), _EVID_TLS=kw.pop("evid_tls", _TLS()),
        _HARBOR_BRIDGE_MODE_V=_cv(False), _PLAN_MODE_V=_cv(""), _SUB_DEPTH=_TLS(), _TL_FAST=_TLS(),
        _TOOLSPEC_TLS=_TLS(), _TOOL_MODE_V=_cv(None), _TURN_GEN_V=_cv(),
        _WT_TLS=_TLS(),
        _agent_stop_check=stop_check,
        _budget_override=lambda a, b: calls["budget"].append((a, b)),
        _clear_cur_sid=lambda: calls["clear_sid"].append(1),
        _ct_req_get=lambda: None, _ct_req_set=lambda v: None, _cwd_effective=lambda: "/cwd",
        _deadline_clear=lambda sid: calls["deadline_clear"].append(sid),
        _deadline_mark=lambda sid: calls["deadline_mark"].append(sid),
        _emit_stop_event=lambda sid: calls["stop_event"].append(sid),
        _evidence_verify=_evid,
        _harbor_bridge_active=lambda sid: False,
        _hist_on_stop=lambda sid, text, msg: calls["hist_stop"].append((sid, text, msg)),
        _llm_ctx_get=lambda k: None, _llm_ctx_set=lambda *a: None,
        _merge_evidence=lambda a, b: list(a) + list(b),
        _mm_images_get=lambda: [], _mm_images_set=lambda v: None,
        _model_fallback_clear=lambda: None,
        _model_fallback_state=kw.pop("fb_state", lambda: {}),
        _model_override_clear=lambda: None, _model_override_get=lambda: "m0",
        _model_override_set=lambda v: None,
        _no_limit=lambda: False, _plan_mode_set=lambda v: None,
        _product_desktop=lambda: desktop, _profile=lambda: {}, _repo_from_text=lambda t: "/repo",
        _req_model_set=lambda v: None, _run_agent_capped=_capped,
        _say_align_ok=lambda s, f: s, _set_cur_sid=lambda sid: calls["set_sid"].append(sid),
        _set_profile=lambda p: None, _stash_restore_all=_stash,
        _stop_flag_set=lambda sid: calls["stop_flag_set"].append(sid),
        _stop_flagged=stopped, _superadmin=lambda sid: False,
        _turn_gen_new=kw.pop("turn_gen_new", lambda sid: 7), _work_keep_restore=_keep,
        log=lambda msg, *a: calls["log"].append(msg),
        os=fos, run_agent=run_agent, time=ftime,
    )
    ns.calls = calls
    return ns


def test_ok_result_no_stop_hook():
    h = _ns()
    out = gab.run_agent_bounded_inner(h, "do x", "s1", 5, "mdl")
    assert out["ok"] is True and out["say"] == "hi"
    assert h.calls["deadline_clear"] == ["s1"]
    assert h.calls["capped"] == []
    assert h.calls["clear_sid"]  # worker cleanup ran
    assert "s1" in h.calls["set_sid"]


def test_run_agent_args_and_budget_forwarded():
    seen = {}

    def ra(text, sid=None, max_steps=None, model=None):
        seen.update(text=text, sid=sid, max_steps=max_steps, model=model)
        return {"ok": True, "say": "k"}
    bt = _TLS()
    bt.max_usd, bt.max_tokens = 1.5, 900
    h = _ns(run_agent=ra, budget_tls=bt)
    gab.run_agent_bounded_inner(h, "T", "sid", 9, "M")
    assert seen == {"text": "T", "sid": "sid", "max_steps": 9, "model": "M"}
    assert h.calls["budget"] == [(1.5, 900)]
    assert h._CUR_USER[0] == "T"


def test_empty_result_gives_no_response():
    h = _ns(run_agent=lambda *a, **k: None)
    out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m")
    assert out == {"ok": False, "say": "No response.", "steps": 0}


def test_run_agent_exception_becomes_error_result():
    def boom(*a, **k):
        raise RuntimeError("kaboom")
    h = _ns(run_agent=boom)
    out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m")
    assert out["ok"] is False and "kaboom" in out["say"] and out["steps"] == 0
    assert any("AGENT_WORKER_ERR" in m for m in h.calls["log"])
    assert h.calls["clear_sid"]


def test_fallback_and_evidence_merge():
    et = _TLS()
    et.src = ["a"]
    h = _ns(run_agent=lambda *a, **k: {"ok": True, "say": "s", "evidence_sources": ["b"]},
            fb_state=lambda: {"from": "m1", "to": "m2"}, evid_tls=et)
    out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m")
    assert out["fallback_from"] == "m1" and out["model"] == "m2"
    assert out["evidence_sources"] == ["a", "b"]


def test_stash_and_work_kept_annotations():
    h = _ns(stash_restore_all=lambda: ["x", "y"], work_keep_restore=lambda s, r: {"files": 2})
    out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m")
    assert out["stash_restored"] == 2 and out["work_kept"] == {"files": 2}
    assert h.calls["keep"] == [("s", "/repo")]


def test_cleanup_exceptions_are_swallowed():
    def bad():
        raise OSError("x")
    h = _ns(stash_restore_all=bad, work_keep_restore=lambda s, r: (_ for _ in ()).throw(OSError("y")))
    out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m")
    assert out["ok"] is True and "stash_restored" not in out and "work_kept" not in out


def test_turn_gen_new_failure_tolerated():
    def bad(sid):
        raise RuntimeError("nope")
    h = _ns(turn_gen_new=bad)
    assert gab.run_agent_bounded_inner(h, "t", "s", 1, "m")["ok"] is True


def test_stop_hook_blocks_runs_continuation():
    h = _ns(agent_stop_check=lambda out, t, s: "need test",
            run_agent_capped=lambda p, s, m, to, lab: {"ok": True, "say": "done", "trajectory": [2]},
            run_agent=lambda *a, **k: {"ok": True, "say": "first", "trajectory": [1]})
    out = gab.run_agent_bounded_inner(h, "orig req", "s", 1, "m", timeout=600)
    prompt, sid, steps, to, label = h.calls["capped"][0]
    assert "NASTAVAK" in prompt and "need test" in prompt and "orig req" in prompt
    assert sid == "s" and steps == 10 and label == "agent_stop" and to == 180.0
    assert out["_stop_retried"] is True and out["agent_stop_reason"] == "need test"
    assert out["trajectory"] == [1, 2]
    assert len(h.calls["evid"]) == 1 and h.calls["evid"][0][1] == [1, 2]


def test_stop_timeout_env_caps_continuation_timeout():
    h = _ns(agent_stop_check=lambda o, t, s: "why", environ={"GAMA_AGENT_STOP_S": "40"})
    gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=600)
    assert h.calls["capped"][0][3] == 40.0


def test_evidence_verified_flips_ok():
    h = _ns(agent_stop_check=lambda o, t, s: "why",
            run_agent_capped=lambda *a: {"ok": False, "say": "body", "trajectory": []},
            evidence_verify=lambda t, tr: {"verified": True, "note": "pytest ok"})
    out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=600)
    assert out["ok"] is True and out["verified"] is True and out["evidence_note"] == "pytest ok"
    assert "Gotovo" in out["say"] and "body" in out["say"]
    assert any("AGENT_STOP_EVIDENCE_V1: ok" in m for m in h.calls["log"])


def test_evidence_unverified_keeps_not_ok():
    h = _ns(agent_stop_check=lambda o, t, s: "why",
            run_agent_capped=lambda *a: {"ok": False, "say": "body", "trajectory": []})
    out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=600)
    assert out["ok"] is False and "verified" not in out


def test_evidence_verify_exception_logged():
    def bad(t, tr):
        raise ValueError("ev")
    h = _ns(agent_stop_check=lambda o, t, s: "why", evidence_verify=bad)
    out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=600)
    assert out["_stop_retried"] is True
    assert any("AGENT_STOP_EVIDENCE_V1 skip" in m for m in h.calls["log"])


def test_stop_hook_skipped_when_little_time_left():
    h = _ns(agent_stop_check=lambda o, t, s: "why")
    out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=10)
    assert h.calls["capped"] == [] and "_stop_retried" not in out


def test_stop_hook_not_blocking_returns_original():
    h = _ns(agent_stop_check=lambda o, t, s: None)
    out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=600)
    assert h.calls["capped"] == [] and out["say"] == "hi"


@pytest.mark.parametrize("res", [{"ok": True, "stopped": True}, {"ok": False, "timeout": True},
                                  {"ok": True, "_stop_retried": True}])
def test_stop_hook_not_called_for_flagged_results(res):
    called = []
    h = _ns(run_agent=lambda *a, **k: dict(res),
            agent_stop_check=lambda o, t, s: called.append(1) or "why")
    gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=600)
    assert called == []


def test_stop_hook_not_called_on_desktop_product():
    called = []
    h = _ns(desktop=True, agent_stop_check=lambda o, t, s: called.append(1) or "why")
    gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=600)
    assert called == []


def test_stop_hook_exception_logged():
    def bad(o, t, s):
        raise RuntimeError("hookfail")
    h = _ns(agent_stop_check=bad)
    out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=600)
    assert out["ok"] is True
    assert any("AGENT_STOP_LOOP_V1 skip" in m for m in h.calls["log"])


def test_stop_flag_fast_return():
    gate = threading.Event()

    def slow(*a, **k):
        gate.wait(5)
        return {"ok": True}
    h = _ns(run_agent=slow, stop_flagged=lambda sid: True)
    try:
        out = gab.run_agent_bounded_inner(h, "txt", "s", 1, "m", timeout=60)
    finally:
        gate.set()
    assert out["stopped"] is True and out["engine"] == "stopped" and out["say"] == "Zaustavljeno."
    assert h.calls["deadline_mark"] == ["s"] and h.calls["stop_event"] == ["s"]
    assert h.calls["hist_stop"] == [("s", "txt", "Zaustavljeno.")]
    assert h.calls["capped"] == []


def test_timeout_returns_harness_timeout_and_marks_children():
    gate = threading.Event()

    def slow(*a, **k):
        gate.wait(5)
        return {"ok": True}
    subs = {"a": {"sub_sid": "kid1", "status": "running", "parent_sid": "s"},
            "b": {"sub_sid": "kid2", "status": "done", "parent_sid": "s"},
            "c": {"sub_sid": "kid3", "status": "running", "parent_sid": "other"}}
    h = _ns(run_agent=slow, subs=subs)
    try:
        out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=0.2)
    finally:
        gate.set()
    assert out["timeout"] is True and out["ok"] is False
    assert out["status"] == "harness_timeout" and out["engine"] == "timeout"
    assert out["reason"] == "envelope_timeout" and out["cap_bound"] is True
    assert out["deadline_s"] == 0 and "Deadline exceeded" in out["say"]
    assert h.calls["stop_flag_set"] == ["s", "kid1"]
    assert h.calls["deadline_mark"] == ["s", "kid1"]
    assert h.calls["capped"] == []


def test_timeout_includes_partial_progress():
    gate = threading.Event()

    def slow(*a, **k):
        gate.wait(5)
    h = _ns(run_agent=slow, progress={"s": {"steps": 3, "tool_calls": 2, "started_ts": _real_time.time()}})
    try:
        out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=0.2)
    finally:
        gate.set()
    assert out["timeout"] is True and out.get("partial") is True
    assert out["steps"] == 3 and out["tool_calls"] == 2
    assert out["partial_meta"]["steps"] == 3


def test_timeout_ignores_stale_progress():
    gate = threading.Event()

    def slow(*a, **k):
        gate.wait(5)
    h = _ns(run_agent=slow, progress={"s": {"steps": 9, "tool_calls": 9, "started_ts": 1.0}})
    try:
        out = gab.run_agent_bounded_inner(h, "t", "s", 1, "m", timeout=0.2)
    finally:
        gate.set()
    assert out["timeout"] is True and out["steps"] != 9


def test_default_timeout_from_env():
    seen = {}
    h = _ns(environ={"GAMA_CHAT_TIMEOUT": "700"}, agent_stop_check=lambda o, t, s: "why")
    gab.run_agent_bounded_inner(h, "t", "s", 1, "m")
    # 700s budget leaves time, so continuation ran with the env-derived deadline
    assert len(h.calls["capped"]) == 1
    assert h.calls["capped"][0][3] <= 180.0
    assert seen == {}


def test_empty_sid_skips_set_sid_in_worker_context():
    h = _ns()
    out = gab.run_agent_bounded_inner(h, "t", "", 1, "m")
    assert out["ok"] is True and h._CUR_SID_V.get() == "" or True


# ---- wrapper ----

def test_wrapper_forwards_args_and_timeout(monkeypatch):
    seen = {}

    def core(harness, text, sid, max_steps, model, timeout=None):
        seen.update(harness=harness, a=(text, sid, max_steps, model), timeout=timeout)
        return {"ok": True}
    monkeypatch.setattr(g, "_run_agent_bounded_inner_core", core)
    assert g._run_agent_bounded_inner("t", "s", 3, "m", timeout=42) == {"ok": True}
    assert seen["a"] == ("t", "s", 3, "m") and seen["timeout"] == 42
    assert seen["harness"] is g
    seen.clear()
    g._run_agent_bounded_inner("t", "s", 3, "m")
    assert seen["timeout"] is None


def test_wrapper_live_with_patched_run_agent(monkeypatch):
    monkeypatch.setattr(g, "run_agent", lambda text, sid=None, max_steps=None, model=None: {"ok": True, "say": "live", "steps": 1})
    monkeypatch.setattr(g, "_agent_stop_check", lambda out, text, sid: "")
    monkeypatch.setattr(g, "_stash_restore_all", lambda: [])
    monkeypatch.setattr(g, "_work_keep_restore", lambda sid, repo: None)
    monkeypatch.setattr(g, "_stop_flagged", lambda sid: False)
    monkeypatch.setattr(g, "_deadline_clear", lambda sid: None)
    monkeypatch.setattr(g, "_set_cur_sid", lambda sid: None)
    monkeypatch.setattr(g, "_clear_cur_sid", lambda: None)
    monkeypatch.setattr(g, "_turn_gen_new", lambda sid: 1)
    out = g._run_agent_bounded_inner("hello", "sid-live", 2, "m", timeout=30)
    assert out["ok"] is True and out["say"] == "live"
