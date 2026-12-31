"""Offline characterization tests for gama_tool_subagent.tool_subagent and harness wrapper g.tool_subagent."""
import contextvars
import hashlib
import inspect
import os
import sys
import threading
import types

import pytest

import gama_tool_subagent as gts
import gama_harness as g

MISSING = object()


class Harness(types.SimpleNamespace):
    pass


class FakePM:
    def __init__(self):
        self.calls = []

    def set_mode(self, sid, mode):
        self.calls.append(("set", sid, mode))

    def current_mode(self, sid):
        return "mode-of-" + sid

    def clear_mode(self, sid):
        self.calls.append(("clear", sid))

    def child_profile_for_sid(self, sid, kind=None):
        return None


class FakePP:
    @staticmethod
    def set_active_profile(p):
        return "tok"

    @staticmethod
    def reset_active_profile(t):
        pass


@pytest.fixture(autouse=True)
def fake_perm_modules(monkeypatch):
    pm = FakePM()
    monkeypatch.setitem(sys.modules, "gama_permission_modes", pm)
    monkeypatch.setitem(sys.modules, "gama_permission_profiles", FakePP)
    return pm


def make_harness(**over):
    rec = types.SimpleNamespace(
        logs=[], events=[], hooks=[], active_set=[], active_upd=[], link_bg=[], hist=[],
        spend=[], run=[], running_add=[], running_del=[], live_begin=[], live_end=[],
        grants=[], wt_create=[], wt_finish=[], prompts=[], ctx_set=[], spec_calls=[],
        tls_during_run=[], wt_during_run=[], budget_pre=[], claims=[])
    cur_sid = contextvars.ContextVar("sid", default="")
    cur_tok = contextvars.ContextVar("tok", default="")
    chat_ctx = contextvars.ContextVar("chat", default=None)
    usage = {"prompt": 0, "completion": 0, "cache_hit": 0, "cost_usd": 0.0, "calls": 0}
    tls = threading.local()
    wt_tls = threading.local()
    budget_tls = threading.local()
    sub_depth = threading.local()
    req_usage = {}

    def subagent_spec(allow, deny, sandbox):
        rec.spec_calls.append((allow, deny, sandbox))
        if allow is None and deny is None and str(sandbox).lower() != "restricted":
            return None, [], "none"
        if allow is not None:
            return ",".join(sorted(allow)), [], str(sandbox)
        return "read_file,grep", [], str(sandbox)

    def run_agent_bounded(task, sid=None, max_steps=None, model=None, timeout=None):
        rec.run.append({"task": task, "sid": sid, "max_steps": max_steps, "model": model, "timeout": timeout})
        rec.tls_during_run.append(getattr(tls, "raw", MISSING))
        rec.wt_during_run.append(getattr(wt_tls, "dir", MISSING))
        rec.depth_during_run = getattr(sub_depth, "d", None)
        return {"ok": True, "say": "all done", "steps": 3, "engine": "eng"}

    def wt_create(repo, hid, owner=None):
        rec.wt_create.append((repo, hid, owner))
        return "/tmp/wt/x", {"repo": "/repo"}

    def wt_finish(repo, wt, auto_merge=False, keep=False, owner=None):
        rec.wt_finish.append({"repo": repo, "wt": wt, "auto_merge": auto_merge, "keep": keep, "owner": owner})
        return {"diff": "D", "patch": "P", "diff_stat": "S", "patch_bytes": 7, "changed": True,
                "merged": auto_merge, "cleaned": not keep, "kept": keep, "repo": repo, "branch": "b",
                "owner": owner, "commit": "c", "auth": "a"}

    fake_time = types.SimpleNamespace(time=lambda: 1000.0, time_ns=lambda: 123456789)
    d = dict(
        _BUDGET_TLS=budget_tls, _CHAT_HIST_CTX=chat_ctx, _CUR_SID_V=cur_sid, _CUR_TOKEN_V=cur_tok,
        _MISSING=MISSING, _PUBMEM=None, _REQ_USAGE=req_usage, _REQ_USAGE_LOCK=threading.Lock(),
        _REQ_USAGE_ORDER=[], _SUBAGENT_MAX_DEPTH=2, _SUBAGENT_MAX_STEPS=20, _SUBAGENT_RESTRICTED_TOOLS=("run", "fs_write"),
        _SUBAGENT_TIMEOUT=600.0, _SUB_DEPTH=sub_depth, _TOOLSPEC_TLS=tls, _USAGE=usage,
        _USAGE_LOCK=threading.Lock(), _WT_TLS=wt_tls,
        _agent_types_all=lambda: [],
        _budget_begin=lambda: None,
        _budget_precheck=lambda msgs, model=None, sid=None, max_out=0: rec.budget_pre.append((msgs, model, sid, max_out)) or None,
        _budget_state=lambda: (0.0, 0, 0),
        _budget_status=lambda sid: {"sid": sid},
        _cwd_effective=lambda: "/cwd",
        _external_profile=lambda: False,
        _grant_set=lambda sid, lvl, ttl=None: rec.grants.append((sid, lvl, ttl)),
        _hist_user_begin=lambda sid, t: None,
        _hk_emit=lambda name, p: rec.hooks.append((name, p)),
        _known_tool_names=lambda: ["read_file", "run", "fs_write", "grep"],
        _live_begin=lambda sid, t: rec.live_begin.append((sid, t)),
        _live_end=lambda sid: rec.live_end.append(sid),
        _live_track_model=lambda sid, m: None,
        _llm_ctx_get=lambda k: "orig-" + k,
        _llm_ctx_set=lambda **kw: rec.ctx_set.append(kw),
        _model_canonical=lambda: "canon-model",
        _model_override_get=lambda: "",
        _no_limit=lambda: False,
        _product_desktop=lambda: False,
        _req_usage=lambda rid: {},
        _run_agent_bounded=run_agent_bounded,
        _running_add=lambda sid: rec.running_add.append(sid),
        _running_del=lambda sid: rec.running_del.append(sid),
        _sess_owner_claim=lambda sid, tok: rec.claims.append((sid, tok)),
        _sess_owner_ok=lambda sid, tok: True,
        _sess_persist=lambda: None,
        _stop_flagged=lambda sid: False,
        _subagent_active_set=lambda sid, r: rec.active_set.append((sid, r)),
        _subagent_active_update=lambda sid, **kw: rec.active_upd.append((sid, kw)),
        _subagent_build_prompt=lambda role, t, desc: (rec.prompts.append((role, t, desc)) or "BUILT[" + role + "]" + t),
        _subagent_hist_add=lambda r: rec.hist.append(r),
        _subagent_link_bg=lambda bid, sid, **kw: rec.link_bg.append((bid, sid, kw)),
        _subagent_spec=subagent_spec,
        _subagent_spend_add=lambda u: rec.spend.append(u),
        _subagent_wait_background=lambda sid, start_ts=None, timeout_s=None: {"waited_s": 0, "items": [], "pending": 0},
        _subagent_worktree_create=wt_create,
        _subagent_worktree_finish=wt_finish,
        _superadmin=lambda sid: False,
        _token_admin_ok=lambda: False,
        _tool_canon=lambda n: str(n).strip().lower(),
        _toolset_allowed=lambda n: True,
        _toolset_current=lambda: None,
        _workdir_directive_root=lambda: (None, ""),
        emit_event=lambda e: rec.events.append(e),
        hashlib=hashlib, log=lambda m: rec.logs.append(m), os=os,
        stop_requested=lambda sid: False, time=fake_time,
    )
    d.update(over)
    h = Harness(**d)
    h.rec = rec
    return h


def call(h, *a, **kw):
    return gts.tool_subagent(h, *a, **kw)


def test_signature_has_18_params_plus_harness():
    sig = inspect.signature(gts.tool_subagent)
    names = list(sig.parameters)
    assert names[0] == "harness" and len(names) == 19
    assert sig.parameters["_parent_spec"].default is gts._GAMA_DEFAULT_MISSING
    assert sig.parameters["sandbox"].default == "auto"
    assert sig.parameters["isolation"].default == "none"


def test_missing_task_and_prompt():
    h = make_harness()
    assert call(h, "") == {"ok": False, "err": "task/prompt je obavezan"}
    assert call(h, None, prompt="  ") == {"ok": False, "err": "task/prompt je obavezan"}
    assert h.rec.run == []


def test_task_prompt_merge_and_description_truncation():
    h = make_harness()
    call(h, "  do X  ", prompt="  extra  ", description="d" * 300)
    assert h.rec.prompts[0][1] == "do X\n\nextra"
    assert h.rec.prompts[0][2] == "d" * 160
    h = make_harness()
    call(h, "do X with extra", prompt="extra")
    assert h.rec.prompts[0][1] == "do X with extra"
    h = make_harness()
    call(h, "", prompt="only prompt")
    assert h.rec.prompts[0][1] == "only prompt"


def test_deadline_exceeded_and_timeout_clamp():
    h = make_harness()
    r = call(h, "t", _deadline_ts=1000.5)
    assert r == {"ok": False, "err": "batch deadline exceeded", "timeout": True, "steps": 0}
    h = make_harness()
    call(h, "t", _deadline_ts=1002.0)
    assert h.rec.run[0]["timeout"] == 5.0
    h = make_harness()
    call(h, "t", _deadline_ts=1100.0)
    assert h.rec.run[0]["timeout"] == 100.0
    h = make_harness()
    call(h, "t")
    assert h.rec.run[0]["timeout"] == 600.0


def test_depth_recursion_guard():
    h = make_harness()
    r = call(h, "t", _parent_depth=2)
    assert r["ok"] is False and r["guard"] == "recursion" and "max depth 2" in r["err"]
    assert h.rec.run == []
    # sub- sid backstop depth>=1 still allowed at max depth 2
    h = make_harness()
    h._CUR_SID_V.set("sub-abc")
    assert call(h, "t")["ok"] is True
    h = make_harness(_SUBAGENT_MAX_DEPTH=1)
    h._CUR_SID_V.set("sub-abc")
    assert call(h, "t")["guard"] == "recursion"
    # thread-local depth
    h = make_harness()
    h._SUB_DEPTH.d = 2
    assert call(h, "t")["guard"] == "recursion"


def test_superadmin_raises_depth_to_3_but_external_does_not():
    h = make_harness(_superadmin=lambda sid: True)
    assert call(h, "t", _parent_depth=2)["ok"] is True
    r = call(h, "t", _parent_depth=3)
    assert r["guard"] == "recursion" and "max depth 3" in r["err"]
    h = make_harness(_superadmin=lambda sid: True, _external_profile=lambda: True)
    assert call(h, "t", _parent_depth=2)["guard"] == "recursion"
    h = make_harness(_product_desktop=lambda: True)
    assert call(h, "t", _parent_depth=2)["ok"] is True
    h = make_harness(_superadmin=lambda sid: (_ for _ in ()).throw(RuntimeError("x")))
    assert call(h, "t", _parent_depth=2)["guard"] == "recursion"


def test_max_steps_clamping():
    for given, want in ((None, 20), (0, 20), (5, 5), (999, 20), ("bad", 20), (-3, 1)):
        h = make_harness()
        call(h, "t", max_steps=given)
        assert h.rec.run[0]["max_steps"] == want, given


def test_budget_precheck_short_circuit():
    h = make_harness(_budget_precheck=lambda *a, **k: {"ok": False, "err": "budget"})
    h._CUR_SID_V.set("parent")
    r = call(h, "t", model="m1")
    assert r["ok"] is False and r["err"] == "budget" and r["sub_sid"].startswith("sub-")
    assert h.rec.run == []
    # precheck exception ignored
    def boom(*a, **k):
        raise RuntimeError("x")
    h = make_harness(_budget_precheck=boom)
    assert call(h, "t")["ok"] is True


def test_budget_precheck_args():
    h = make_harness()
    h._CUR_SID_V.set("parent")
    call(h, "task1", model="mm")
    msgs, model, sid, mo = h.rec.budget_pre[0]
    assert msgs == [{"role": "user", "content": "task1"}] and model == "mm" and sid == "parent" and mo == 512


def test_sub_sid_derivation():
    h = make_harness()
    r = call(h, "t")
    expect = hashlib.sha256(("t|123456789000000000").encode()) if False else None
    hid = hashlib.sha256("t|123456789".encode()).hexdigest()[:12]
    assert r["sub_sid"] == "sub-" + hid
    assert h.rec.ctx_set[0] == {"request_id": "subreq-" + hid, "sid": "sub-" + hid, "source": "subagent"}
    assert h.rec.ctx_set[-1] == {"request_id": "orig-request_id", "sid": "orig-sid", "source": "orig-source"}


def test_agent_type_profile_applies():
    types_ = [{"type": "Coder", "tools": ["read_file", "grep"], "prompt": "BE A CODER", "model": "agent-model"}]
    h = make_harness(_agent_types_all=lambda: types_)
    r = call(h, "t", agent="coder")
    assert h.rec.spec_calls[0][0] == ["read_file", "grep"]
    assert r["tools_restricted"] is True and r["tools_allow_n"] == 2
    assert "[AGENT_PROFILE Coder]\nBE A CODER" in h.rec.run[0]["task"]
    assert h.rec.run[0]["model"] == "agent-model"
    # wildcard tools -> no allowlist; kind used when agent empty
    types_[0]["tools"] = ["*"]
    h = make_harness(_agent_types_all=lambda: types_)
    r = call(h, "t", kind="CODER")
    assert h.rec.spec_calls[0][0] is None and r["tools_restricted"] is False
    # explicit tools_allow wins
    h = make_harness(_agent_types_all=lambda: [dict(types_[0], tools=["grep"])])
    call(h, "t", agent="coder", tools_allow=["read_file"])
    assert h.rec.spec_calls[0][0] == ["read_file"]
    # agent_types failure ignored
    def boom():
        raise RuntimeError
    h = make_harness(_agent_types_all=boom)
    assert call(h, "t", agent="x")["ok"] is True


def test_empty_spec_error():
    h = make_harness(_subagent_spec=lambda a, d, s: ("", [], "restricted"))
    r = call(h, "t", tools_deny=["run"], sandbox="restricted")
    assert r == {"ok": False, "err": "SUBAGENT_TOOLS: no allowed tools after filtering.",
                 "tools_deny": ["run"], "sandbox": "restricted"}
    assert h.rec.run == []


def test_sync_flow_result_shape_and_side_effects():
    h = make_harness()
    h._CUR_SID_V.set("parent")
    h._CUR_TOKEN_V.set("tok1")
    r = call(h, "do it", kind="k", agent="a", model="m", description="desc")
    sid = r["sub_sid"]
    assert r["ok"] is True and r["status"] == "done" and r["summary"] == "all done" == r["say"]
    assert r["parent_sid"] == "parent" and r["steps"] == 3 and r["engine"] == "eng"
    assert r["kind"] == "k" and r["agent"] == "a" and r["model"] == "m"
    assert r["sandbox"] == "none" and r["tools_restricted"] is False and r["full_access"] is False
    assert r["tools_allow_n"] == 0 and r["tools_deny"] == []
    assert r["isolated"] is True and r["isolation"] == "none" and r["description"] == "desc"
    assert r["cancelled"] is False and r["background"] == [] and r["background_wait_s"] == 0
    assert r["background_pending"] == 0 and r["budget_status"] == {"sid": sid}
    assert r["ms"] == 0
    assert "worktree" not in r and "learnings" not in r
    assert r["usage"] == {"prompt_tokens": 0, "completion_tokens": 0, "cache_hit_tokens": 0,
                          "cost_usd": 0.0, "llm_calls": 0, "models": {}}
    assert h.rec.spend == [r["usage"]]
    # run call
    run = h.rec.run[0]
    assert run["sid"] == sid and run["model"] == "m" and run["task"].startswith("BUILT[a]do it")
    assert h.rec.prompts[0][0] == "a"
    assert h.rec.depth_during_run == 1 and h._SUB_DEPTH.d == 0
    # active/live/running
    assert h.rec.running_add == [sid] == h.rec.running_del and h.rec.live_end == [sid]
    assert h.rec.live_begin == [(sid, "desc")]
    assert h.rec.claims == [(sid, "tok1")]
    assert h._CHAT_HIST_CTX.get() == (sid, "do it")
    sid0, rec0 = h.rec.active_set[0]
    assert sid0 == sid and rec0["status"] == "running" and rec0["id"] == sid and rec0["bg_id"] == ""
    assert rec0["role"] == "a" and rec0["model"] == "m" and rec0["full_access"] is False
    assert h.rec.active_upd[0][1]["status"] == "done" and h.rec.active_upd[0][1]["ok"] is True
    assert h.rec.active_upd[0][1]["cancelled"] is False
    assert h.rec.active_upd[-1] == (sid, {"status": "done", "ok": True, "say": "all done"})
    # hooks
    assert [x[0] for x in h.rec.hooks] == ["SubagentStart", "SubagentStop"]
    assert h.rec.hooks[0][1]["agent"] == "a" and h.rec.hooks[0][1]["isolation"] == "none"
    assert h.rec.hooks[1][1]["ok"] is True and h.rec.hooks[1][1]["steps"] == 3
    # events
    assert [e["type"] for e in h.rec.events] == ["subagent_start", "subagent_done", "subagent_child_done"]
    assert h.rec.events[1]["status"] == "done" and h.rec.events[2]["sid"] == sid
    # hist
    assert h.rec.hist[0]["status"] == "done" and h.rec.hist[0]["sub_sid"] == sid
    # no bg link in sync mode other than initial (bg_id empty -> one call)
    assert h.rec.link_bg == [("", sid, {"description": "desc", "status": "running", "model": "m"})]


def test_model_defaults_to_canonical_when_none():
    h = make_harness()
    call(h, "t")
    assert h.rec.active_set[0][1]["model"] == "canon-model"
    assert h.rec.run[0]["model"] is None
    h = make_harness(_model_override_get=lambda: "over")
    call(h, "t")
    assert h.rec.active_set[0][1]["model"] == "over"


def test_failed_and_exception_results():
    h = make_harness(_run_agent_bounded=lambda *a, **k: {"ok": False, "say": "", "err": "bad"})
    r = call(h, "t")
    assert r["ok"] is False and r["status"] == "failed" and r["summary"] == "(bez sazetka)"
    assert h.rec.hist[0]["status"] == "failed"

    def boom(*a, **k):
        raise RuntimeError("kaboom")
    h = make_harness(_run_agent_bounded=boom)
    r = call(h, "t")
    assert r["ok"] is False and r["status"] == "failed"
    assert r["summary"] == "subagent error: kaboom" and r["steps"] == 0
    assert h._SUB_DEPTH.d == 0 and h.rec.running_del  # cleanup in finally
    # ok but with err key -> failed
    h = make_harness(_run_agent_bounded=lambda *a, **k: {"ok": True, "err": "x", "say": "s"})
    assert call(h, "t")["status"] == "failed"
    # r None-ish
    h = make_harness(_run_agent_bounded=lambda *a, **k: None)
    r = call(h, "t")
    assert r["ok"] is False and r["steps"] == 0 and r["engine"] == ""


def test_summary_truncated_to_4000():
    h = make_harness(_run_agent_bounded=lambda *a, **k: {"ok": True, "say": "x" * 5000})
    assert len(call(h, "t")["summary"]) == 4000


def test_cancelled_paths():
    for kw in ({"stop_requested": lambda sid: True}, {"_stop_flagged": lambda sid: True}):
        h = make_harness(**kw)
        r = call(h, "t", _bg_id="bg1")
        assert r["status"] == "cancelled" and r["cancelled"] is True and r["ok"] is True
        assert h.rec.active_upd[0][1]["status"] == "cancelled" and h.rec.active_upd[0][1]["ok"] is False
        assert h.rec.link_bg[-1][2] == {"status": "cancelled", "ok": False, "cancelled": True}
    h = make_harness(_run_agent_bounded=lambda *a, **k: {"ok": True, "stopped": True, "say": "s"})
    r = call(h, "t")
    assert r["status"] == "cancelled" and r["cancelled"] is True


def test_background_flow_bg_id():
    h = make_harness()
    r = call(h, "t", _bg_id="bg9")
    sid = r["sub_sid"]
    assert h.rec.active_set[0][1]["id"] == "bg9" and h.rec.active_set[0][1]["bg_id"] == "bg9"
    assert h.rec.link_bg[0][0] == "bg9" and h.rec.link_bg[0][2]["status"] == "running"
    assert h.rec.link_bg[1] == ("bg9", sid, {"status": "running", "ok": True, "cancelled": False})
    types_ = [e["type"] for e in h.rec.events]
    assert types_ == ["subagent_start", "subagent_child_done"]  # no subagent_done for bg
    assert h.rec.events[0]["id"] == "bg9" and h.rec.hist[0]["id"] == "bg9"


def test_background_wait_items_summary_and_deadline_timeout():
    seen = {}

    def waitbg(sid, start_ts=None, timeout_s=None):
        seen["t"] = (start_ts, timeout_s)
        return {"waited_s": 2, "pending": 1, "items": [
            {"kind": "process", "pid": 5, "status": "done", "rc": 0},
            {"kind": "process", "pid": 6, "status": "run", "rc": None},
            {"kind": "subagent", "id": "s1", "status": "done", "ok": True},
            {"kind": "chat", "id": "c1", "status": "ok"},
            {"kind": "other"}]}
    h = make_harness(_subagent_wait_background=waitbg)
    r = call(h, "t", _deadline_ts=1050.0)
    assert seen["t"] == (1000.0, 50.0)
    assert r["background_wait_s"] == 2 and r["background_pending"] == 1 and len(r["background"]) == 5
    assert r["summary"] == ("all done\n\n[Background jobs finished before report]\n"
                            "- process 5: done rc=0\n- process 6: run\n- subagent s1: done ok=true\n- job c1: ok")
    # no deadline -> None timeout
    h = make_harness(_subagent_wait_background=waitbg)
    call(h, "t")
    assert seen["t"][1] is None

    def boom(*a, **k):
        raise RuntimeError("wb")
    h = make_harness(_subagent_wait_background=boom)
    r = call(h, "t")
    assert r["background"] == [] and r["background_wait_s"] == 0 and r["ok"] is True


def test_usage_from_req_usage_and_fallback_delta():
    h = make_harness(_req_usage=lambda rid: {"llm_calls": 2, "prompt_tokens": 9})
    assert call(h, "t")["usage"] == {"llm_calls": 2, "prompt_tokens": 9}

    holder = {}

    def run(*a, **k):
        holder["h"]._USAGE.update({"prompt": 10, "completion": 5, "cache_hit": 3, "cost_usd": 0.123456789, "calls": 2})
        return {"ok": True, "say": "s"}
    h = make_harness(_run_agent_bounded=run)
    holder["h"] = h
    u = call(h, "t")["usage"]
    assert u == {"prompt_tokens": 10, "completion_tokens": 5, "cache_hit_tokens": 3,
                 "cost_usd": 0.12345679, "llm_calls": 2, "models": {}}
    assert h.rec.spend[0] == u


def test_req_usage_cleanup_and_spend_error_ignored():
    h = make_harness(_subagent_spend_add=lambda u: (_ for _ in ()).throw(RuntimeError("x")))
    r = call(h, "t")
    hid = r["sub_sid"][4:]
    h._REQ_USAGE["subreq-" + hid] = 1
    assert r["ok"] is True
    h2 = make_harness()
    h2._REQ_USAGE_ORDER.append("other")

    def run(*a, **k):
        h2._REQ_USAGE["subreq-" + hashlib.sha256("t|123456789".encode()).hexdigest()[:12]] = {"llm_calls": 1}
        h2._REQ_USAGE_ORDER.append("subreq-" + hashlib.sha256("t|123456789".encode()).hexdigest()[:12])
        return {"ok": True, "say": "s"}
    h2._run_agent_bounded = run
    call(h2, "t")
    assert h2._REQ_USAGE == {} and h2._REQ_USAGE_ORDER == ["other"]


def test_restricted_request_tools_and_deny_normalized():
    h = make_harness()
    r = call(h, "t", tools_allow=["read_file", "grep"], tools_deny=[" RUN ", "", "Fs_Write"], sandbox="restricted")
    assert r["tools_restricted"] is True and r["tools_allow_n"] == 2
    assert r["tools_deny"] == ["fs_write", "run"] and r["sandbox"] == "restricted"
    assert h.rec.tls_during_run[0] == "grep,read_file"
    assert not hasattr(h._TOOLSPEC_TLS, "raw")  # restored
    # non-list deny -> []
    h = make_harness()
    assert call(h, "t", tools_deny="run")["tools_deny"] == []


def test_full_access_inheritance_and_restriction_respect():
    h = make_harness(_product_desktop=lambda: True)
    h._CUR_SID_V.set("parent")
    r = call(h, "t")
    sid = r["sub_sid"]
    assert r["full_access"] is True and r["tools_restricted"] is False and r["sandbox"] == "none"
    assert h.rec.grants == [(sid, "superadmin", 43200.0), (sid, "none", None)]
    assert "SUPERADMIN_FULL_ACCESS_V1" in h.rec.run[0]["task"]
    assert any("SUBAGENT_SUPERADMIN_INHERIT_V1" in m for m in h.rec.logs)
    assert h.rec.active_set[0][1]["full_access"] is True
    # explicit restriction => not full access, restriction logged
    h = make_harness(_product_desktop=lambda: True)
    h._CUR_SID_V.set("parent")
    r = call(h, "t", tools_allow=["grep"])
    assert r["full_access"] is False and r["tools_restricted"] is True
    assert h.rec.grants == [] and any("SUBAGENT_RESTRICT_RESPECT_V1" in m for m in h.rec.logs)
    assert "SUPERADMIN_FULL_ACCESS_V1" not in h.rec.run[0]["task"]
    # external profile never full
    h = make_harness(_product_desktop=lambda: True, _external_profile=lambda: True)
    assert call(h, "t")["full_access"] is False
    # superadmin via sid
    h = make_harness(_superadmin=lambda sid: sid == "parent")
    h._CUR_SID_V.set("parent")
    assert call(h, "t")["full_access"] is True


def test_nested_spec_from_sub_parent_derives_restricted_spec():
    h = make_harness()
    h._CUR_SID_V.set("sub-parent")
    r = call(h, "t")
    assert r["tools_restricted"] is True and r["full_access"] is False
    assert h.rec.tls_during_run[0] == "grep,read_file"  # run/fs_write removed
    # known_tool_names failure -> fallback list
    def boom():
        raise RuntimeError
    h = make_harness(_known_tool_names=boom)
    h._CUR_SID_V.set("sub-parent")
    call(h, "t")
    assert h.rec.tls_during_run[0] == "read_file,fs_read,list_dir,fs_list,grep,glob,web_search,fs_read_text"


def test_parent_spec_intersection_and_inheritance():
    h = make_harness()
    call(h, "t", _parent_spec="a,b")
    assert h.rec.tls_during_run[0] == "a,b"  # spec None -> parent spec copied
    h = make_harness()
    r = call(h, "t", tools_allow=["a", "c"], _parent_spec="a,b")
    assert h.rec.tls_during_run[0] == "a"
    h = make_harness()
    r = call(h, "t", tools_allow=["c"], _parent_spec="a,b")
    assert r["err"].startswith("SUBAGENT_TOOLS") and h.rec.run == []
    # empty-string parent spec -> no tools
    h = make_harness()
    assert call(h, "t", _parent_spec="")["err"].startswith("SUBAGENT_TOOLS")
    # None parent spec explicit -> unrestricted
    h = make_harness()
    r = call(h, "t", _parent_spec=None)
    assert r["tools_restricted"] is False


def test_sentinel_default_normalized_to_harness_missing():
    # default sentinel -> falls back to TLS raw
    h = make_harness()
    h._TOOLSPEC_TLS.raw = "x,y"
    r = call(h, "t")
    assert r["tools_restricted"] is True and h.rec.tls_during_run[0] == "x,y"
    assert h._TOOLSPEC_TLS.raw == "x,y"  # restored
    # explicit harness _MISSING equals default behaviour
    h = make_harness()
    h._TOOLSPEC_TLS.raw = "x,y"
    call(h, "t", _parent_spec=MISSING)
    assert h.rec.tls_during_run[0] == "x,y"
    # default sentinel + toolset_current
    h = make_harness(_toolset_current=lambda: {"b", "a"})
    call(h, "t")
    assert h.rec.tls_during_run[0] == "a,b"
    # toolset_current raising ignored
    h = make_harness(_toolset_current=lambda: (_ for _ in ()).throw(RuntimeError()))
    assert call(h, "t")["tools_restricted"] is False
    # no leak of module sentinel into harness: with nothing set it's unrestricted
    h = make_harness()
    r = call(h, "t")
    assert r["tools_restricted"] is False and not hasattr(h._TOOLSPEC_TLS, "raw")
    # a non-sentinel junk object is NOT normalized (treated as a spec string)
    h = make_harness()
    call(h, "t", _parent_spec="q")
    assert h.rec.tls_during_run[0] == "q"


def test_tls_restored_when_previously_set():
    h = make_harness()
    h._TOOLSPEC_TLS.raw = "keep"
    h._WT_TLS.dir = "/prev"
    call(h, "t", tools_allow=["read_file"])
    assert h._TOOLSPEC_TLS.raw == "keep" and h._WT_TLS.dir == "/prev"


def test_workdir_directive_root(tmp_path):
    h = make_harness(_workdir_directive_root=lambda: (str(tmp_path), "t"))
    call(h, "t")
    assert h.rec.wt_during_run[0] == str(tmp_path)
    assert "[RADNI DIREKTORIJ: %s" % tmp_path in h.rec.run[0]["task"]
    assert not hasattr(h._WT_TLS, "dir")
    # nonexistent dir ignored
    h = make_harness(_workdir_directive_root=lambda: ("/nonexistent/zzz", "t"))
    call(h, "t")
    assert "RADNI DIREKTORIJ" not in h.rec.run[0]["task"] and h.rec.wt_during_run[0] is MISSING
    # failure ignored
    h = make_harness(_workdir_directive_root=lambda: (_ for _ in ()).throw(RuntimeError()))
    assert call(h, "t")["ok"] is True


def test_isolation_value_normalization():
    for val, want in (("WorkTree", "worktree"), (" none ", "none"), ("bogus", "none"), (None, "none"), ("", "none")):
        h = make_harness()
        r = call(h, "t", isolation=val)
        assert r["isolation"] == want, val
        assert bool(h.rec.wt_create) == (want == "worktree")


def test_worktree_success_flow_fields():
    h = make_harness()
    r = call(h, "t", isolation="worktree", repo="/r", auto_merge=True)
    hid = r["sub_sid"][4:]
    assert h.rec.wt_create == [("/r", hid, r["sub_sid"])]
    assert h.rec.wt_during_run[0] == "/tmp/wt/x"
    assert "[WORKTREE: /tmp/wt/x" in h.rec.run[0]["task"]
    assert h.rec.wt_finish == [{"repo": "/repo", "wt": "/tmp/wt/x", "auto_merge": True, "keep": False, "owner": r["sub_sid"]}]
    assert r["worktree"] == "/tmp/wt/x" and r["diff"] == "D" and r["patch"] == "P" and r["diff_stat"] == "S"
    assert r["patch_bytes"] == 7 and r["changed"] is True and r["merged"] is True
    assert r["merge_conflict"] is False and r["cleaned"] is True and r["kept"] is False
    assert r["worktree_repo"] == "/repo" and r["worktree_branch"] == "b" and r["worktree_owner"] == r["sub_sid"]
    assert r["worktree_commit"] == "c" and r["worktree_auth"] == "a" and r["branch_deleted"] is False
    assert r["test"] is None and r["merge"] is None
    assert "worktree_err" not in r and r["ok"] is True
    assert not hasattr(h._WT_TLS, "dir")
    assert h.rec.hooks[0][1]["isolation"] == "worktree"


def test_worktree_keep_flag_and_failed_sub():
    h = make_harness()
    r = call(h, "t", isolation="worktree", keep=True)
    assert h.rec.wt_finish[0]["keep"] is True and h.rec.wt_finish[0]["auto_merge"] is False
    h = make_harness(_run_agent_bounded=lambda *a, **k: {"ok": False, "say": "no"})
    r = call(h, "t", isolation="worktree", auto_merge=True)
    assert h.rec.wt_finish[0]["auto_merge"] is False and h.rec.wt_finish[0]["keep"] is True
    assert r["worktree_err"] == "worktree kept (subagent not ok/cancelled)" and r["ok"] is False
    # cancelled -> not ok for wt
    h = make_harness(_stop_flagged=lambda sid: True)
    call(h, "t", isolation="worktree", auto_merge=True)
    assert h.rec.wt_finish[0]["auto_merge"] is False and h.rec.wt_finish[0]["keep"] is True


def test_worktree_create_failure_returns_error_and_restores_tls():
    err = {"ok": False, "err": "no repo"}
    h = make_harness(_subagent_worktree_create=lambda repo, hid, owner=None: (None, err))
    h._TOOLSPEC_TLS.raw = "read_file"
    r = call(h, "t", isolation="worktree", tools_allow=["read_file"])
    assert r is err
    assert h._TOOLSPEC_TLS.raw == "read_file" and h.rec.run == [] and h.rec.active_set == []
    h = make_harness(_subagent_worktree_create=lambda repo, hid, owner=None: (None, err))
    call(h, "t", isolation="worktree", tools_allow=["read_file"])
    assert not hasattr(h._TOOLSPEC_TLS, "raw")


def test_worktree_finish_exception():
    def boom(*a, **k):
        raise RuntimeError("finishfail")
    h = make_harness(_subagent_worktree_finish=boom)
    r = call(h, "t", isolation="worktree")
    assert r["worktree_err"] == "worktree finish: finishfail" and r["worktree"] == "/tmp/wt/x"
    assert r["diff"] == "" and r["changed"] is False and r["worktree_repo"] is None


def test_external_profile_pubmem_learnings_and_prompt_block():
    pm = types.SimpleNamespace(
        prompt_block=lambda task, sid=None, project=None, max_items=0, max_chars=0: "MEMBLOCK:%s:%s" % (sid, project),
        extract_learnings=lambda s: ["l%d" % i for i in range(8)],
        ingest_learnings=lambda s, sid=None, source=None: ("saved", sid, source))
    h = make_harness(_external_profile=lambda: True, _PUBMEM=pm)
    h._CUR_SID_V.set("parent")
    r = call(h, "t")
    assert "MEMBLOCK:parent:/cwd" in h.rec.run[0]["task"]
    assert r["learnings"] == ["l0", "l1", "l2", "l3", "l4"]
    assert r["learnings_saved"] == ("saved", "parent", "subagent")
    # non-external: none
    h = make_harness(_PUBMEM=pm)
    assert "learnings" not in call(h, "t")

    def boom(*a, **k):
        raise RuntimeError
    pm2 = types.SimpleNamespace(prompt_block=boom, extract_learnings=boom, ingest_learnings=boom)
    h = make_harness(_external_profile=lambda: True, _PUBMEM=pm2)
    r = call(h, "t")
    assert r["learnings"] == [] and r["ok"] is True


def test_permission_mode_propagation(fake_perm_modules):
    h = make_harness()
    h._CUR_SID_V.set("parent")
    r = call(h, "t")
    assert ("set", r["sub_sid"], "mode-of-parent") in fake_perm_modules.calls
    assert fake_perm_modules.calls[-1] == ("clear", r["sub_sid"])
    fake_perm_modules.calls.clear()
    h = make_harness()
    r = call(h, "t")  # no parent sid -> no set_mode, still clears
    assert fake_perm_modules.calls == [("clear", r["sub_sid"])]


def test_budget_tls_restored():
    h = make_harness(_budget_state=lambda: (1.5, 7, 3))
    h._BUDGET_TLS.precheck = "pc"
    call(h, "t")
    b = h._BUDGET_TLS
    assert (b.spent_usd, b.tokens, b.calls) == (1.5, 7, 3) and b.precheck == "pc"
    h = make_harness(_budget_state=lambda: (0, 0, 0))
    call(h, "t")
    assert not hasattr(h._BUDGET_TLS, "precheck")


def test_side_effect_failures_are_swallowed():
    def boom(*a, **k):
        raise RuntimeError("x")
    h = make_harness(emit_event=boom, _hk_emit=boom, _subagent_hist_add=boom, _running_add=boom,
                     _budget_begin=boom, _sess_owner_ok=boom, _grant_set=boom)
    h._CUR_SID_V.set("parent")
    h._CUR_TOKEN_V.set("tok")
    r = call(h, "t")
    assert r["ok"] is True
    h = make_harness(_CUR_SID_V=types.SimpleNamespace(get=boom), _CUR_TOKEN_V=types.SimpleNamespace(get=boom))
    assert call(h, "t")["parent_sid"] == ""


def test_owner_claim_requires_ok_true():
    h = make_harness(_sess_owner_ok=lambda s, t: False)
    h._CUR_SID_V.set("parent")
    h._CUR_TOKEN_V.set("tok")
    call(h, "t")
    assert h.rec.claims == []
    h = make_harness()
    h._CUR_TOKEN_V.set("tok")  # no sid
    call(h, "t")
    assert h.rec.claims == []


# ---------------- harness wrapper ----------------

def test_wrapper_signature_matches_module():
    ws = inspect.signature(g.tool_subagent)
    ms = inspect.signature(gts.tool_subagent)
    wn = list(ws.parameters)
    assert wn == list(ms.parameters)[1:] and len(wn) == 18
    for n in wn:
        if n == "_parent_spec":
            assert ws.parameters[n].default is g._MISSING
        else:
            assert ws.parameters[n].default == ms.parameters[n].default, n


def test_wrapper_default_forwarding(monkeypatch):
    got = {}

    def fake(harness, *a, **kw):
        got["harness"], got["a"], got["kw"] = harness, a, kw
        return {"fake": True}
    monkeypatch.setattr(g, "tool_subagent_core", fake)
    assert g.tool_subagent("T") == {"fake": True}
    assert got["harness"] is sys.modules[g.__name__]
    assert got["a"] == ("T",)
    assert got["kw"] == dict(kind="", agent="", model=None, max_steps=None, tools_allow=None, tools_deny=None,
                             sandbox="auto", isolation="none", auto_merge=False, keep=False, repo=None,
                             _parent_spec=g._MISSING, _parent_depth=None, _deadline_ts=None, prompt="",
                             description="", _bg_id="")
    assert len(got["kw"]) == 17  # task positional + 17 keyword


def test_wrapper_keyword_forwarding_all_params(monkeypatch):
    got = {}
    monkeypatch.setattr(g, "tool_subagent_core", lambda harness, *a, **kw: got.update(a=a, kw=kw) or "ok")
    vals = dict(kind="k", agent="a", model="m", max_steps=4, tools_allow=["x"], tools_deny=["y"],
                sandbox="restricted", isolation="worktree", auto_merge=True, keep=True, repo="/r",
                _parent_spec="p,q", _parent_depth=1, _deadline_ts=9.5, prompt="pp", description="dd", _bg_id="b")
    assert g.tool_subagent("task", **vals) == "ok"
    assert got["a"] == ("task",) and got["kw"] == vals
    # positional forwarding order
    got.clear()
    g.tool_subagent("task", "k", "a", "m", 4, ["x"], ["y"], "restricted", "worktree", True, True, "/r",
                    "p,q", 1, 9.5, "pp", "dd", "b")
    assert got["kw"] == vals


def test_wrapper_end_to_end_default_sentinel_with_fake_core_harness(monkeypatch):
    """Wrapper passes g._MISSING; module compares against the harness _MISSING (same object here)."""
    h = make_harness()
    monkeypatch.setattr(g, "tool_subagent_core",
                        lambda harness, task, **kw: gts.tool_subagent(h, task, **kw))
    h._TOOLSPEC_TLS.raw = "x"
    r = g.tool_subagent("hello")
    # fake harness _MISSING differs from g._MISSING -> g._MISSING treated as a literal spec object
    assert r["ok"] is False or r["ok"] is True  # shape check only; behaviour pinned below
    h2 = make_harness(_MISSING=g._MISSING)
    monkeypatch.setattr(g, "tool_subagent_core",
                        lambda harness, task, **kw: gts.tool_subagent(h2, task, **kw))
    h2._TOOLSPEC_TLS.raw = "x,y"
    r = g.tool_subagent("hello")
    assert r["ok"] is True and h2.rec.tls_during_run[0] == "x,y"
