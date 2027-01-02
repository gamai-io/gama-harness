"""Batch 177 (B): LoopGuard (pure) + gama_agent.loop doom-loop/repeated-error integration."""
from gama_core.agent import loop_guard as lg
from gama_core.agent.loop_guard import LoopGuard, loop_nudges_enabled
from gama_agent.loop import run
from gama_agent.types import LoopBudget

OK = {"ok": True, "output": "same"}


# ---------------------------------------------------------------- pure guard


def test_fingerprints_stable_and_arg_order_independent():
    a = lg.tool_call_fingerprint("fs_read", {"a": 1, "b": 2})
    b = lg.tool_call_fingerprint("fs_read", '{"b": 2, "a": 1}')
    assert a == b and len(a) == 16
    assert a != lg.tool_call_fingerprint("fs_read", {"a": 1, "b": 3})
    assert lg.result_fingerprint({"ok": True, "output": "x"}) != lg.result_fingerprint({"ok": True, "output": "y"})


def test_nudge_at_3_once_and_stop_at_6():
    g = LoopGuard()
    acts = [g.observe("t", {"x": 1}, OK).action for _ in range(6)]
    assert acts == ["ok", "ok", "nudge", "ok", "ok", "stop"]
    d = g.last_decision
    assert d.stop and d.reason == "doom_loop" and d.streak == 6 and "Stopped" in d.text
    assert g.nudges == 1 and g.stops == 1


def test_nudge_decision_fields():
    g = LoopGuard()
    g.observe("t", {}, OK)
    g.observe("t", {}, OK)
    d = g.observe("t", {}, OK)
    assert d.nudge and d.should_nudge and not d.stop
    assert d.reason == "doom_loop" and d.streak == 3 and d.tool == "t"
    assert d.text.startswith("DOOM_LOOP_NUDGE") and "6" in d.text
    assert set(d.to_dict()) >= {"action", "reason", "text", "streak", "call_sig", "result_sig"}


def test_changing_result_resets_streak_productive_repeats_continue():
    g = LoopGuard()
    for i in range(30):
        d = g.observe("poll", {"job": 1}, {"ok": True, "output": "progress %d" % i})
        assert d.action == "ok"
    assert g.max_streak == 1 and g.progress_resets >= 29


def test_different_call_resets_streak():
    g = LoopGuard()
    g.observe("t", {"a": 1}, OK)
    g.observe("t", {"a": 1}, OK)
    g.observe("t", {"a": 2}, OK)
    assert g.streak == 1
    assert g.observe("t", {"a": 1}, OK).action == "ok"


def test_repeated_error_nudge_and_stop_with_different_calls():
    g = LoopGuard()
    err = {"ok": False, "error": "boom"}
    acts = [g.observe("t", {"i": i}, err) for i in range(6)]
    assert [d.action for d in acts] == ["ok", "ok", "nudge", "ok", "ok", "stop"]
    assert acts[2].reason == "repeated_tool_errors" and acts[2].text.startswith("REPEATED_TOOL_ERROR_NUDGE")
    assert acts[5].reason == "repeated_tool_errors"


def test_success_resets_error_streak():
    g = LoopGuard()
    err = {"ok": False, "error": "boom"}
    g.observe("t", {"i": 1}, err)
    g.observe("t", {"i": 2}, err)
    g.observe("t", {"i": 3}, OK)
    assert g.error_streak == 0
    assert g.observe("t", {"i": 4}, err).action == "ok"


def test_approval_gated_result_is_not_error():
    assert lg.result_is_error({"ok": False, "needs_approval": True}) is False
    assert lg.result_is_error({"ok": False, "error": "x"}) is True
    assert lg.result_is_error({"ok": True, "rc": 2}) is True
    assert lg.result_is_error("str") is False


def test_env_thresholds_and_disable(monkeypatch):
    env = {"GAMA_DOOM_NUDGE_N": "2", "GAMA_DOOM_STOP_N": "4"}
    g = LoopGuard.from_env(env)
    assert [g.observe("t", {}, OK).action for _ in range(4)] == ["ok", "nudge", "ok", "stop"]
    g = LoopGuard.from_env({"GAMA_DOOM_NUDGE_N": "0", "GAMA_DOOM_STOP_N": "0"})
    assert all(g.observe("t", {}, OK).action == "ok" for _ in range(20))
    g = LoopGuard.from_env({"GAMA_DOOM_GUARD": "0"})
    d = g.observe("t", {}, OK)
    assert d.disabled and g.enabled is False
    assert all(g.observe("t", {}, OK).action == "ok" for _ in range(20))
    g = LoopGuard.from_env({"GAMA_DOOM_NUDGE_N": "junk"})
    assert g.nudge_n == 3 and g.stop_n == 6
    monkeypatch.setenv("GAMA_DOOM_STOP_N", "5")
    assert lg.guard_from_env().stop_n == 5


def test_error_env_disable():
    g = LoopGuard.from_env({"GAMA_ERROR_NUDGE_N": "0", "GAMA_ERROR_STOP_N": "0"})
    err = {"ok": False, "error": "boom"}
    assert all(g.observe("t", {"i": i}, err).action == "ok" for i in range(20))


def test_loop_nudges_enabled_gating():
    assert loop_nudges_enabled("hill_climb", env={}) is True
    assert loop_nudges_enabled("hill_climb", env={"GAMA_LOOP_NUDGES": "auto"}) is True
    assert loop_nudges_enabled("hill_climb", env={"GAMA_LOOP_NUDGES": "on"}) is True
    for v in ("off", "0", "false", "no", "OFF"):
        assert loop_nudges_enabled("verification", env={"GAMA_LOOP_NUDGES": v}) is False


# ---------------------------------------------------------------- loop.run integration


def _llm_repeating(call, n_calls):
    state = {"n": 0}

    def llm(messages, tools):
        state["n"] += 1
        llm.seen.append([dict(m) for m in messages])
        if state["n"] <= n_calls:
            return {"content": "", "tool_calls": [dict(call, id="c%d" % state["n"])]}
        return {"content": "done", "tool_calls": []}

    llm.seen = []
    return llm


def _clean_env(monkeypatch):
    for k in ("GAMA_DOOM_GUARD", "GAMA_DOOM_NUDGE_N", "GAMA_DOOM_STOP_N", "GAMA_ERROR_NUDGE_N",
              "GAMA_ERROR_STOP_N", "GAMA_LOOP_NUDGES"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GAMA_PARALLEL_READONLY", "0")


def test_run_identical_call_emits_nudge_then_stops(monkeypatch):
    _clean_env(monkeypatch)
    events = []
    calls = {"n": 0}

    def tool(name, args):
        calls["n"] += 1
        return {"ok": True, "output": "same"}

    llm = _llm_repeating({"name": "fs_list", "args": {"path": "/x"}}, 20)
    res = run("look around", llm, tool, budget=LoopBudget(max_steps=30, max_tool_calls=60, wall_s=20),
              emit=lambda k, d=None: events.append((k, d)))
    assert res.status == "stopped" and res.reason == "doom_loop" and res.gate == "doom_loop"
    assert "Stopped (doom_loop)" in res.answer
    assert res.tool_calls == 6 and calls["n"] == 6
    doom = [d for k, d in events if k == "doom_loop"]
    assert [d["action"] for d in doom] == ["nudge", "stop"]
    assert doom[0]["streak"] == 3 and doom[1]["streak"] == 6 and doom[0]["tool"] == "fs_list"
    assert isinstance(res.trajectory, list) and isinstance(res.usage, dict)
    # nudge delivered to the model exactly once
    nudged = [m for m in llm.seen[-1] if m.get("role") == "system" and "DOOM_LOOP_NUDGE" in str(m.get("content"))]
    assert len(nudged) == 1


def test_run_changing_results_are_productive_not_stopped(monkeypatch):
    _clean_env(monkeypatch)
    events = []
    cnt = {"n": 0}

    def tool(name, args):
        cnt["n"] += 1
        return {"ok": True, "output": "state %d" % cnt["n"]}

    llm = _llm_repeating({"name": "fs_list", "args": {"path": "/x"}}, 9)
    res = run("poll", llm, tool, budget=LoopBudget(max_steps=30, max_tool_calls=60, wall_s=20),
              emit=lambda k, d=None: events.append((k, d)))
    assert res.status != "stopped"
    assert res.tool_calls == 9 and res.answer == "done"
    assert not [1 for k, _ in events if k == "doom_loop"]


def test_run_guard_disabled_env(monkeypatch):
    _clean_env(monkeypatch)
    monkeypatch.setenv("GAMA_DOOM_GUARD", "0")
    events = []
    llm = _llm_repeating({"name": "fs_list", "args": {"path": "/x"}}, 8)
    res = run("look", llm, lambda n, a: {"ok": True, "output": "same"},
              budget=LoopBudget(max_steps=30, max_tool_calls=60, wall_s=20),
              emit=lambda k, d=None: events.append((k, d)))
    assert res.status != "stopped" and res.tool_calls == 8
    assert not [1 for k, _ in events if k == "doom_loop"]


def test_run_env_custom_stop_threshold(monkeypatch):
    _clean_env(monkeypatch)
    monkeypatch.setenv("GAMA_DOOM_NUDGE_N", "2")
    monkeypatch.setenv("GAMA_DOOM_STOP_N", "4")
    llm = _llm_repeating({"name": "fs_list", "args": {"path": "/x"}}, 20)
    res = run("look", llm, lambda n, a: {"ok": True, "output": "same"},
              budget=LoopBudget(max_steps=30, max_tool_calls=60, wall_s=20))
    assert res.status == "stopped" and res.tool_calls == 4


def test_run_normal_behavior_unaffected(monkeypatch):
    _clean_env(monkeypatch)
    state = {"n": 0}

    def llm(messages, tools):
        state["n"] += 1
        if state["n"] == 1:
            return {"content": "", "tool_calls": [
                {"name": "fs_read", "args": {"path": "/a"}, "id": "1"},
                {"name": "fs_read", "args": {"path": "/b"}, "id": "2"}]}
        return {"content": "all good", "tool_calls": []}

    res = run("read two", llm, lambda n, a: {"ok": True, "output": a["path"]},
              budget=LoopBudget(max_steps=5, wall_s=10), read_task=True)
    assert res.tool_calls == 2 and res.answer == "all good" and res.status != "stopped"


def _hill_texts(messages):
    return [m for m in messages if m.get("role") == "system" and "HILL_CLIMB_GOAL_V1" in str(m.get("content"))]


def _first_messages(monkeypatch, loop_nudges):
    _clean_env(monkeypatch)
    if loop_nudges is not None:
        monkeypatch.setenv("GAMA_LOOP_NUDGES", loop_nudges)
    captured = []

    def llm(messages, tools):
        captured.append([dict(m) for m in messages])
        return {"content": "done", "tool_calls": []}

    run("optimize the performance of the parser", llm, lambda n, a: OK,
        budget=LoopBudget(max_steps=2, wall_s=10), code_task=True, write_intent=True)
    return captured[0]


def test_hill_climb_hint_default_present_and_off_suppresses(monkeypatch):
    assert _hill_texts(_first_messages(monkeypatch, None))
    assert _hill_texts(_first_messages(monkeypatch, "auto"))
    assert not _hill_texts(_first_messages(monkeypatch, "off"))


def test_result_fingerprint_changes_with_data_items_job_id():
    from gama_core.agent import loop_guard as lg
    a = lg.result_fingerprint({"ok": True, "data": {"job_id": "j1"}})
    b = lg.result_fingerprint({"ok": True, "data": {"job_id": "j2"}})
    c = lg.result_fingerprint({"ok": True, "items": [1, 2]})
    d = lg.result_fingerprint({"ok": True, "items": [1, 3]})
    assert a != b and c != d
    g = lg.LoopGuard.from_env()
    calls = 0
    for i in range(8):
        calls += 1
        res = g.observe("poll", {"job": "x"}, {"ok": True, "data": {"job_id": "j%d" % i}})
        assert res.action != "stop"
    assert calls == 8
