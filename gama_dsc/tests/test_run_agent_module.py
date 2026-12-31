"""Offline characterization tests for gama_run_agent.run_agent and the harness
wrapper g.run_agent(text, sid=None, max_steps=30, model=None)."""
import contextvars
import sys
import types

import pytest

import gama_run_agent as gra
import gama_harness as g


class _TLS:
    pass


class _FakeOS:
    environ = {}

    @staticmethod
    def getcwd():
        return "/fake/cwd"


class _Pubmem:
    def __init__(self):
        self.calls = []

    def process_user_text(self, text, sid="", project=""):
        self.calls.append(("process", text, sid, project))

    def learn_from_trajectory(self, sid, text, traj, say):
        self.calls.append(("learn", sid, text, say))

    def ingest_learnings(self, say, sid="", source=""):
        self.calls.append(("ingest", say, sid, source))


def _ns(**kw):
    """Fake harness namespace with every attr the module header reads."""
    c = {"log": [], "touch": [], "done": [], "phase": [], "status": [], "hooks": [],
         "budget": 0, "core": [], "reset_tok": [], "freeze": [], "manifest": [],
         "set_text": [], "pp": [], "sess_files": [], "beat": [], "esc": []}
    core = kw.pop("core", None)

    def default_core(text, sid=None, max_steps=30, model=None):
        c["core"].append((text, sid, max_steps, model))
        return {"ok": True, "say": "answer", "steps": 2, "trajectory": []}

    ns = types.SimpleNamespace(
        _BUDGET_TLS=_TLS(), _CUR_TEXT_BY_SID={}, _EFFECTIVE_TEXT=["x"], _EXEC_PLAN={},
        _HOOKS_STATS={"session_start": 0, "stop": 0}, _LAST_PLAN={}, _PRE_TLS=_TLS(),
        _PUBMEM=None, _RUN_AGENT_CORE=core or default_core,
        _TOOLSET_V=contextvars.ContextVar("tsv_%d" % id(c), default=None),
        _TOOLSPEC_TLS=_TLS(),
        _agents_done=lambda sid, ok=False: c["done"].append((sid, ok)),
        _agents_touch=lambda sid, state=None, path=None: c["touch"].append((sid, state, path)),
        _bon_run=lambda text, sid=None, max_steps=None, model=None: None,
        _brain_beat=lambda *a, **k: c["beat"].append(a),
        _budget_begin=lambda: c.__setitem__("budget", c["budget"] + 1),
        _code_like=lambda t: False,
        _cwd_effective=lambda: "/proj",
        _evidence_postprocess=lambda out, sid, text: (c["pp"].append((sid, text)) or out),
        _external_profile=lambda: False,
        _followup_inject=lambda sid, text: text,
        _freeze_clear=lambda sid: c["freeze"].append(sid),
        _harbor_bridge_active=lambda sid: False,
        _intent_set=lambda text, sid: None,
        _manifest_write=lambda sid, text, out: c["manifest"].append((sid, text, out)),
        _model_escalate=lambda text, sid, ms, model, out: (c["esc"].append((text, sid, ms, model)) or out),
        _p2_did_work=lambda r: False,
        _p2_mode=lambda text: "off",
        _p2_route_on=lambda m: False,
        _profile=lambda: "test",
        _re=__import__("re"),
        _risk_shadow_v2=lambda text, sid: None,
        _run_agent_p2=lambda *a, **k: None,
        _run_hooks=lambda ev, payload: (c["hooks"].append((ev, payload)) or {"context": []}),
        _sess_deque=lambda sid: [],
        _sess_dir_update=lambda sid, text: None,
        _sess_files_update=lambda sid, text, out: c["sess_files"].append((sid, text)),
        _set_cur_text=lambda t: c["set_text"].append(t),
        _toolset_begin=lambda raw: (set(), []),
        _toolset_reset=lambda tok: c["reset_tok"].append(tok),
        _ui_phase=lambda ph, sid=None: c["phase"].append((ph, sid)),
        _ui_reset=lambda sid: None,
        _ui_status=lambda *a, **k: c["status"].append((a, k)),
        _wt_active=lambda: False,
        log=lambda msg, lvl="info": c["log"].append((lvl, msg)),
        os=_FakeOS, time=__import__("time"),
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    ns._calls = c
    return ns


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    _FakeOS.environ = {}
    # make gama_p0 import fail-safe: p0 disabled
    p0 = types.ModuleType("gama_p0")
    p0.enabled = lambda: False
    monkeypatch.setitem(sys.modules, "gama_p0", p0)


def test_wrapper_forwards_kwargs(monkeypatch):
    seen = {}

    def fake(h, text, sid=None, max_steps=None, model=None):
        seen.update(h=h, text=text, sid=sid, max_steps=max_steps, model=model)
        return {"ok": True}

    monkeypatch.setattr(g, "run_agent_core", fake)
    assert g.run_agent("t") == {"ok": True}
    assert seen["h"] is sys.modules["gama_harness"] and seen["h"] is g
    assert (seen["sid"], seen["max_steps"], seen["model"]) == (None, 30, None)
    g.run_agent("t2", sid="s", max_steps=5, model="m")
    assert (seen["text"], seen["sid"], seen["max_steps"], seen["model"]) == ("t2", "s", 5, "m")


def test_wrapper_signature_defaults():
    import inspect
    p = inspect.signature(g.run_agent).parameters
    assert list(p) == ["text", "sid", "max_steps", "model"]
    assert p["max_steps"].default == 30 and p["sid"].default is None


def test_missing_core_raises_attribute_error():
    ns = _ns()
    del ns._RUN_AGENT_CORE
    with pytest.raises(AttributeError):
        gra.run_agent(ns, "hi")


def test_core_exception_propagates_with_error_hooks():
    def boom(*a, **k):
        raise RuntimeError("kaboom")

    ns = _ns(core=boom)
    with pytest.raises(RuntimeError):
        gra.run_agent(ns, "hi", sid="s1")
    c = ns._calls
    assert ("error", "s1") in c["phase"]
    assert c["hooks"][-1][0] == "Stop" and c["hooks"][-1][1]["ok"] is False
    assert "kaboom" in c["hooks"][-1][1]["say"]
    assert ns._HOOKS_STATS["stop"] == 1
    assert any(l == "error" and "ENGINE_ERROR_TRACE_V1" in m for l, m in c["log"])
    # exception path re-raises before the post-run finally cleanup block
    assert c["done"] == []
    assert getattr(ns._TOOLSPEC_TLS, "raw", None) is None
    assert c["manifest"] == []


def test_defaults_and_result_shaping():
    ns = _ns()
    out = gra.run_agent(ns, "hello")
    c = ns._calls
    assert out == {"ok": True, "say": "answer", "steps": 2, "trajectory": []}
    # sid default -> core receives sid=None, defaults max_steps=30, model None
    assert c["core"] == [("hello", None, 30, None)]
    assert ns._EFFECTIVE_TEXT[0] == ""
    assert ns._CUR_TEXT_BY_SID == {}  # no sid -> not stored
    assert c["manifest"][0][0] == "default"
    assert c["pp"] == [(None, "hello")]
    assert "fallback_from" not in out
    assert ("done", "default") in c["phase"]
    assert c["done"][-1] == ("default", True)
    stop = c["hooks"][-1]
    assert stop[0] == "Stop" and stop[1]["ok"] is True and stop[1]["say"] == "answer"
    assert stop[1]["steps"] == 2 and stop[1]["engine"] is None
    assert ns._HOOKS_STATS["stop"] == 1


def test_sid_model_max_steps_forwarded_and_cur_text():
    ns = _ns()
    gra.run_agent(ns, "q", sid="S" * 100, max_steps=7, model="mm")
    assert ns._calls["core"] == [("q", "S" * 100, 7, "mm")]
    assert list(ns._CUR_TEXT_BY_SID) == ["S" * 80]
    assert ns._CUR_TEXT_BY_SID["S" * 80][0] == "q"
    assert ns._calls["set_text"][0] == "q"


def test_bon_output_skips_core():
    ns = _ns(_bon_run=lambda text, sid=None, max_steps=None, model=None: {"ok": True, "say": "bon"})
    out = gra.run_agent(ns, "q")
    assert out["say"] == "bon" and ns._calls["core"] == []


def test_budget_begin_and_worktree_skip():
    ns = _ns()
    gra.run_agent(ns, "q", sid="a")
    assert ns._calls["budget"] == 1 and ns._BUDGET_TLS.req_sid == "a"
    ns2 = _ns(_wt_active=lambda: True)
    gra.run_agent(ns2, "q", sid="a")
    assert ns2._calls["budget"] == 0 and not hasattr(ns2._BUDGET_TLS, "req_sid")


def test_budget_begin_error_swallowed_and_pre_tls_set():
    def bad():
        raise RuntimeError("x")

    ns = _ns(_budget_begin=bad)
    out = gra.run_agent(ns, "q")
    assert out["ok"] is True
    assert isinstance(ns._PRE_TLS.t0, float)


def test_session_start_hook_only_for_new_session():
    ns = _ns()
    gra.run_agent(ns, "q", sid="n")
    evs = [h[0] for h in ns._calls["hooks"]]
    assert evs == ["SessionStart", "Stop"]
    assert ns._calls["hooks"][0][1]["cwd"] == "/fake/cwd" and ns._calls["hooks"][0][1]["profile"] == "test"
    assert ns._HOOKS_STATS["session_start"] == 1
    ns2 = _ns(_sess_deque=lambda sid: [1])
    gra.run_agent(ns2, "q", sid="n")
    assert [h[0] for h in ns2._calls["hooks"]] == ["Stop"]


def test_session_start_hook_error_logged_not_raised():
    def hooks(ev, p):
        if ev == "SessionStart":
            raise RuntimeError("hook")
        return {}

    ns = _ns(_run_hooks=hooks)
    out = gra.run_agent(ns, "q")
    assert out["ok"] is True
    assert any("SessionStart greska" in m for _, m in ns._calls["log"])


def test_agent_touch_and_done():
    ns = _ns()
    gra.run_agent(ns, "q", sid="zz")
    assert ("zz", "working", "run_agent") in ns._calls["touch"]
    assert ns._calls["done"] == [("zz", True)]
    # not ok output -> done ok False
    ns2 = _ns(core=lambda *a, **k: {"ok": False, "say": ""})
    gra.run_agent(ns2, "q", sid="zz")
    assert ns2._calls["done"] == [("zz", False)]


def test_non_dict_output_handled():
    ns = _ns(core=lambda *a, **k: "raw")
    assert gra.run_agent(ns, "q") == "raw"
    assert ns._calls["manifest"][0][2] == {}
    stop = ns._calls["hooks"][-1][1]
    assert stop["ok"] is False and stop["say"] == "" and stop["steps"] is None


def test_evidence_postprocess_replaces_and_failure_ignored():
    ns = _ns(_evidence_postprocess=lambda out, sid, text: {"ok": True, "say": "pp"})
    assert gra.run_agent(ns, "q")["say"] == "pp"

    def bad(out, sid, text):
        raise RuntimeError("e")

    ns2 = _ns(_evidence_postprocess=bad)
    assert gra.run_agent(ns2, "q")["say"] == "answer"


def test_last_plan_stored_when_plan_keyword():
    say = "Evo plana: korak 1 uradi X, korak 2 uradi Y"
    ns = _ns(core=lambda *a, **k: {"ok": True, "say": say})
    gra.run_agent(ns, "napravi plan", sid="p")
    assert ns._LAST_PLAN["p"] == say


def test_plan_carry_executes_previous_plan():
    ns = _ns()
    ns._LAST_PLAN["s"] = "1. a\n2. b"
    gra.run_agent(ns, "izvrsi plan", sid="s")
    sent = ns._calls["core"][0][0]
    assert sent.startswith("PRETHODNI PLAN") and "1. a" in sent and "KORISNIK SADA: izvrsi plan" in sent
    assert "s" in ns._EXEC_PLAN
    assert any("PLAN_CARRY_V1" in m for _, m in ns._calls["log"])


def test_plan_carry_without_stored_plan_is_noop():
    ns = _ns()
    gra.run_agent(ns, "go ahead", sid="s")
    assert ns._calls["core"][0][0] == "go ahead"
    assert ns._EXEC_PLAN == {}


def test_followup_inject_changes_text():
    ns = _ns(_followup_inject=lambda sid, text: text + " +ctx")
    intents = []
    ns._intent_set = lambda t, s: intents.append((t, s))
    gra.run_agent(ns, "q", sid="s")
    assert ns._calls["core"][0][0] == "q +ctx"
    assert intents == [("q +ctx", "s")]
    assert "q +ctx" in ns._calls["set_text"]


def test_followup_inject_error_ignored():
    def bad(sid, text):
        raise RuntimeError("x")

    ns = _ns(_followup_inject=bad)
    gra.run_agent(ns, "q")
    assert ns._calls["core"][0][0] == "q"


def test_toolset_raw_spec_sets_and_resets():
    ns = _ns(_toolset_begin=lambda raw: ({"run", "read"}, ["bogus"]))
    ns._TOOLSPEC_TLS.raw = "run,read,bogus"
    seen = {}

    def core(text, sid=None, max_steps=30, model=None):
        seen["allowed"] = ns._TOOLSET_V.get()
        return {"ok": True, "say": ""}

    ns._RUN_AGENT_CORE = core
    gra.run_agent(ns, "q")
    assert seen["allowed"] == {"run", "read"}
    # fake _toolset_reset only records the token (does not reset the contextvar)
    assert ns._TOOLSET_V.get() == {"run", "read"}
    assert ns._TOOLSPEC_TLS.raw is None
    assert any("TOOLSET_V1: 2 alata" in m and "unknown=bogus" in m for _, m in ns._calls["log"])
    assert len(ns._calls["reset_tok"]) == 1 and ns._calls["reset_tok"][0] is not None


def test_toolset_error_logged_warn():
    def bad(raw):
        raise RuntimeError("spec")

    ns = _ns(_toolset_begin=bad)
    ns._TOOLSPEC_TLS.raw = "x"
    gra.run_agent(ns, "q")
    assert any(l == "warn" and "TOOLSET_V1" in m for l, m in ns._calls["log"])


def test_external_profile_pubmem_hooks():
    pm = _Pubmem()
    ns = _ns(_external_profile=lambda: True, _PUBMEM=pm)
    gra.run_agent(ns, "hello", sid="s")
    kinds = [x[0] for x in pm.calls]
    assert kinds == ["process", "learn", "ingest"]
    assert pm.calls[0][3] == "/proj"
    assert pm.calls[2][3] == "agent"


def test_p2_route_returns_result_and_skips_core():
    r2 = {"ok": True, "verified": True, "say": "p2 answer", "steps": 3}
    ns = _ns(_p2_mode=lambda t: "write", _p2_route_on=lambda m: True,
             _run_agent_p2=lambda text, sid, max_steps=None, model=None, mode=None: dict(r2, mode=mode, ms=max_steps, mdl=model))
    out = gra.run_agent(ns, "q", sid="s", max_steps=9, model="m")
    assert out["say"] == "p2 answer" and out["mode"] == "write" and out["ms"] == 9 and out["mdl"] == "m"
    assert ns._calls["core"] == []
    assert ns._EFFECTIVE_TEXT[0] == ""
    assert ("answering", "s") in ns._calls["phase"]
    assert ns._calls["done"] == [("s", True)]


def test_p2_harbor_forces_write_mode_unless_gui():
    modes = []

    def p2(text, sid, max_steps=None, model=None, mode=None):
        modes.append(mode)
        return {"ok": True, "verified": True, "say": ""}

    ns = _ns(_p2_mode=lambda t: "off", _p2_route_on=lambda m: True, _run_agent_p2=p2,
             _harbor_bridge_active=lambda sid: True)
    gra.run_agent(ns, "fix the bug", sid="s")
    gra.run_agent(ns, "open the GUI window", sid="s")
    assert modes == ["write", "off"]


def test_p2_fallback_when_empty_unverified_marks_fallback_from():
    ns = _ns(_p2_mode=lambda t: "write", _p2_route_on=lambda m: True,
             _run_agent_p2=lambda *a, **k: {"ok": False, "verified": False, "steps": 0, "reason": "llm_no_message"})
    out = gra.run_agent(ns, "q", sid="s")
    assert ns._calls["core"] and out["fallback_from"] == "agent-p2"
    assert any("P2_FALLBACK_V1" in m for _, m in ns._calls["log"])


def test_p2_none_and_exception_fall_back():
    ns = _ns(_p2_mode=lambda t: "write", _p2_route_on=lambda m: True, _run_agent_p2=lambda *a, **k: None)
    assert gra.run_agent(ns, "q")["fallback_from"] == "agent-p2"

    def boom(*a, **k):
        raise RuntimeError("p2")

    ns2 = _ns(_p2_mode=lambda t: "write", _p2_route_on=lambda m: True, _run_agent_p2=boom)
    assert gra.run_agent(ns2, "q")["fallback_from"] == "agent-p2"
    assert any("P2_FALLBACK_V1" in m for _, m in ns2._calls["log"])


def test_p2_unverified_with_work_is_returned():
    r2 = {"ok": False, "verified": False, "steps": 0, "reason": "timeout", "say": "partial"}
    ns = _ns(_p2_mode=lambda t: "write", _p2_route_on=lambda m: True,
             _run_agent_p2=lambda *a, **k: r2, _p2_did_work=lambda r: True)
    assert gra.run_agent(ns, "q") is r2
    assert ns._calls["core"] == []


def test_continue_on_cap_merges_and_clears_freeze():
    calls = []

    def core(text, sid=None, max_steps=30, model=None):
        calls.append(text)
        if len(calls) == 1:
            return {"ok": False, "note": "max_steps_partial", "say": "half", "steps": 4,
                    "gate": "g1", "trajectory": [{"tool": "run", "ok": True, "args": {"cmd": "ls"}}]}
        return {"ok": True, "say": "done", "steps": 2, "note": "x",
                "trajectory": [{"tool": "read", "ok": True}]}

    ns = _ns(core=core)
    out = gra.run_agent(ns, "task", sid="s")
    assert len(calls) == 2
    assert calls[1].startswith("NASTAVI od mjesta") and "- ls" in calls[1] and "half" in calls[1]
    assert out["continued"] == 1 and out["steps_total"] == 6
    assert out["gate"] == "g1" and out["ok"] is False  # gate carried -> ok forced False
    assert len(out["trajectory"]) == 2
    assert ns._calls["freeze"] == ["s"]


def test_continue_on_cap_disabled_by_env_and_p0():
    def core(*a, **k):
        return {"ok": False, "note": "max_steps_partial", "say": "", "trajectory": []}

    ns = _ns(core=core)
    ns.os = types.SimpleNamespace(environ={"GAMA_CONTINUE_ON_CAP": "0"}, getcwd=lambda: "/")
    out = gra.run_agent(ns, "q")
    assert "continued" not in out and out["note"] == "max_steps_partial"

    sys.modules["gama_p0"].enabled = lambda: True
    ns2 = _ns(core=core)
    assert "continued" not in gra.run_agent(ns2, "q")


def test_continue_on_cap_no_progress_stops():
    n = []

    def core(*a, **k):
        n.append(1)
        if len(n) == 1:
            return {"ok": False, "note": "unverified_partial", "say": "s", "trajectory": []}
        return {"ok": False, "trajectory": []}

    ns = _ns(core=core)
    out = gra.run_agent(ns, "q")
    assert out["no_progress"] is True and len(n) == 2


def test_continue_skipped_on_side_effect():
    n = []

    def core(*a, **k):
        n.append(1)
        return {"ok": False, "note": "max_steps_partial", "say": "",
                "trajectory": [{"tool": "mail", "ok": True}]}

    ns = _ns(core=core)
    gra.run_agent(ns, "q")
    assert len(n) == 1


def test_model_escalate_receives_args_and_result_used():
    ns = _ns()
    ns._model_escalate = lambda text, sid, ms, model, out: {"ok": True, "say": "esc", "escalated": True}
    assert gra.run_agent(ns, "q", sid="s", max_steps=3, model="m")["say"] == "esc"

    def bad(*a):
        raise RuntimeError("e")

    ns2 = _ns(_model_escalate=bad)
    assert gra.run_agent(ns2, "q")["say"] == "answer"
    assert any("MODEL_ESCALATE_V1 skip" in m for _, m in ns2._calls["log"])


def test_nbest_on_fail_uses_alt_model_skipping_dead():
    models = []

    def core(text, sid=None, max_steps=30, model=None):
        models.append((sid, model))
        if model == "good/m":
            return {"ok": True, "verified": True, "say": "alt"}
        return {"ok": False, "say": "bad", "engine": "e1", "trajectory": []}

    ns = _ns(core=core, _code_like=lambda t: True)
    ns.os = types.SimpleNamespace(environ={"GAMA_NBEST": "2", "GAMA_NBEST_MODELS": "dead/x, good/m",
                                           "GAMA_DEAD_PROVIDERS": "DEAD", "GAMA_CONTINUE_ON_CAP": "0"},
                                  getcwd=lambda: "/")
    out = gra.run_agent(ns, "code", sid="s", max_steps=5)
    assert out["say"] == "alt" and out["nbest"] == {"tried": "good/m", "first_engine": "e1"}
    assert models == [("s", None), ("s-nb", "good/m")]


def test_nbest_off_by_default_and_not_for_non_code():
    n = []

    def core(*a, **k):
        n.append(1)
        return {"ok": False, "say": "", "trajectory": []}

    ns = _ns(core=core, _code_like=lambda t: True)
    gra.run_agent(ns, "q")
    assert len(n) == 1
