"""Offline characterization tests for gama_nt7_plan.nt7_plan and g._nt7_plan."""
import types

import gama_harness as g
import gama_nt7_plan as mod


def _ns(tmp_path, sid_now="current", todo_result=None, plan_result=None):
    calls = []

    def todo_write(args):
        calls.append(("todo", args))
        return {"ok": True, "items": args["items"]} if todo_result is None else todo_result

    def plan_make(sid, text):
        calls.append(("plan", sid, text))
        return {"ok": True, "path": str(tmp_path / "plan.md")} if plan_result is None else plan_result

    h = types.SimpleNamespace(
        _TODO_FILE=str(tmp_path / "todos.json"),
        _cur_sid_now=lambda: sid_now,
        _nt_todo_write=todo_write,
        _plan_make=plan_make,
    )
    h.calls = calls
    return h


def test_non_dict_args_require_goal(tmp_path):
    h = _ns(tmp_path)
    for args in (None, "goal text", []):
        assert mod.nt7_plan(h, args) == {"ok": False, "err": "goal je obavezan"}
    assert h.calls == []


def test_goal_is_normalized_and_title_is_ignored(tmp_path):
    h = _ns(tmp_path, sid_now="fallback")
    result = mod.nt7_plan(h, {"goal": "  do   the\nthing ", "title": "Different title"})
    assert result["goal"] == "do the thing"
    assert result["sid"] == "fallback"
    assert result["plan_mode"] == "plan"
    assert result["todos"] == h._TODO_FILE
    assert h.calls[0][1]["sid"] == "fallback"
    assert h.calls[1][2].startswith("do the thing\n")


def test_explicit_sid_and_step_normalization(tmp_path):
    h = _ns(tmp_path, sid_now="unused")
    result = mod.nt7_plan(h, {
        "goal": "G",
        "sid": "  explicit  ",
        "steps": [
            {"text": " done step ", "status": "DONE"},
            {"task": "doing step", "status": "doing"},
            {"text": "bad status", "status": "blocked"},
            "plain step",
            {"text": ""},
            7,
        ],
    })
    expected = [
        {"text": "done step", "status": "done"},
        {"text": "doing step", "status": "doing"},
        {"text": "bad status", "status": "todo"},
        {"text": "plain step", "status": "todo"},
        {"text": "7", "status": "todo"},
    ]
    assert result["sid"] == "explicit"
    assert result["steps"] == expected
    assert result["items"] == expected
    assert result["count"] == 5 and result["done"] == 1
    assert result["next"] == "doing step"
    assert h.calls[1] == ("plan", "explicit", "G\ndone step\ndoing step\nbad status\nplain step\n7")


def test_default_steps_and_limits(tmp_path):
    h = _ns(tmp_path)
    result = mod.nt7_plan(h, {"goal": "G", "steps": []})
    assert [item["text"] for item in result["steps"]] == [
        "Procitati relevantne fajlove i utvrditi trenutno stanje.",
        "Definisati opseg i fajlove za izmjenu.",
        "Izvesti izmjene i verifikovati dokazom (test/komanda).",
    ]
    assert result["count"] == 3

    many = [{"text": "x%d" % i, "status": "todo"} for i in range(101)]
    result = mod.nt7_plan(h, {"goal": "G", "steps": many})
    assert result["count"] == 100

    result = mod.nt7_plan(h, {"goal": "x" * 1200, "steps": [" y "]})
    assert len(result["goal"]) == 1000
    assert result["steps"] == [{"text": "y", "status": "todo"}]


def test_sid_fallbacks_and_truncation(tmp_path):
    assert mod.nt7_plan(_ns(tmp_path, sid_now=None), {"goal": "G"})["sid"] == "default"

    def boom():
        raise RuntimeError("sid unavailable")

    h = _ns(tmp_path)
    h._cur_sid_now = boom
    assert mod.nt7_plan(h, {"goal": "G"})["sid"] == "default"
    result = mod.nt7_plan(_ns(tmp_path, sid_now="current"), {"goal": "G", "sid": "s" * 200})
    assert len(result["sid"]) == 120


def test_todo_failure_short_circuits_plan(tmp_path):
    h = _ns(tmp_path, todo_result={"ok": False, "err": "E" * 500})
    assert mod.nt7_plan(h, {"goal": "G"}) == {"ok": False, "err": "todo_write: " + "E" * 200}
    assert [call[0] for call in h.calls] == ["todo"]


def test_dependency_errors_propagate_and_plan_failure_is_not_fatal(tmp_path):
    def todo_error(_args):
        raise ValueError("todo boom")

    h = _ns(tmp_path)
    h._nt_todo_write = todo_error
    try:
        mod.nt7_plan(h, {"goal": "G"})
    except ValueError as exc:
        assert str(exc) == "todo boom"
    else:
        raise AssertionError("todo exception was swallowed")

    def plan_error(_sid, _text):
        raise RuntimeError("plan boom")

    h = _ns(tmp_path)
    h._plan_make = plan_error
    try:
        mod.nt7_plan(h, {"goal": "G"})
    except RuntimeError as exc:
        assert str(exc) == "plan boom"
    else:
        raise AssertionError("plan exception was swallowed")

    result = mod.nt7_plan(_ns(tmp_path, plan_result={"ok": False, "err": "write failed"}), {"goal": "G"})
    assert result["ok"] is True
    assert result["path"] == ""
    assert result["plan_note"] == "write failed"


def test_none_dependency_results_raise_attribute_error(tmp_path):
    h = _ns(tmp_path, todo_result=None)
    h._nt_todo_write = lambda _args: None
    try:
        mod.nt7_plan(h, {"goal": "G"})
    except AttributeError:
        pass
    else:
        raise AssertionError("None todo result unexpectedly accepted")

    h = _ns(tmp_path)
    h._plan_make = lambda _sid, _text: None
    try:
        mod.nt7_plan(h, {"goal": "G"})
    except AttributeError:
        pass
    else:
        raise AssertionError("None plan result unexpectedly accepted")


def test_wrapper_forwards_live_harness_and_args(monkeypatch):
    calls = []

    def fake_core(harness, args):
        calls.append((harness, args))
        return {"ok": "forwarded"}

    monkeypatch.setattr(g, "_nt7_plan_core", fake_core)
    args = {"goal": "G"}
    assert g._nt7_plan(args) == {"ok": "forwarded"}
    assert calls == [(g, args)]
