"""Offline characterization tests for gama_task_state_save.task_state_save and harness wrapper g._task_state_save."""
import sys
import types

import pytest

import gama_task_state_save as m
import gama_harness as g


class FakePub:
    def __init__(self, prev=None):
        self.prev = prev
        self.saved = []
        self.loaded = []

    def load_task(self, sid):
        self.loaded.append(sid)
        return self.prev

    def save_task(self, sid, st):
        self.saved.append((sid, st))


@pytest.fixture
def env(monkeypatch):
    store = {"prev": {}, "saved": [], "bundle": {}}
    ms = types.ModuleType("gama_memory_service")
    ms.task_load = lambda sid: store["prev"]
    ms.task_save = lambda sid, st: store["saved"].append((sid, st))
    ge = types.ModuleType("gama_evidence")
    ge.get = lambda sid: store["bundle"]
    monkeypatch.setitem(sys.modules, "gama_memory_service", ms)
    monkeypatch.setitem(sys.modules, "gama_evidence", ge)
    return store


def _h(**kw):
    d = dict(_PUBMEM=None, _external_profile=lambda: False,
             _secret_scrub=lambda s: s, _todo_read=lambda sid: {})
    d.update(kw)
    return types.SimpleNamespace(**d)


def test_internal_basic_save(env):
    st = m.task_state_save(_h(), "s1", "napravi X")
    assert st["goal"] == "napravi X"
    assert st["schema_version"] == 1 and st["type"] == "task_state"
    assert st["sid"] == "s1" and st["status"] == "running"
    assert st["plan"] == [] and st["files_touched"] == [] and st["last_test"] == {}
    assert st["last_tool"] is None and st["current_step"] == 0
    assert st["open_items"] == [] and st["created_at"] is None
    assert env["saved"] == [("s1", st)]


def test_no_goal_returns_none(env):
    assert m.task_state_save(_h(), "s1", "") is None
    assert env["saved"] == []


def test_bundle_text_wins_and_status(env):
    env["bundle"] = {"text": "bundle goal"}
    st = m.task_state_save(_h(), "s", "other", status="stopped")
    assert st["goal"] == "bundle goal" and st["status"] == "stopped"
    st = m.task_state_save(_h(), "s", "other", status="")
    assert st["status"] == "running"


def test_continuation_uses_prev_goal_and_fields(env):
    env["prev"] = {"goal": "old goal", "plan": [{"text": "a", "status": "open"}],
                   "files_touched": ["f.py"], "last_tool": {"name": "t", "ok": True, "args": "x"},
                   "last_test": {"cmd": "pytest", "rc": 0, "ok": True},
                   "current_step": 4, "open_items": ["zz"], "created_at": 123}
    for t in ("nastavi", "Nastavak rada"):
        st = m.task_state_save(_h(), "s", t)
        assert st["goal"] == "old goal"
        assert st["plan"] == env["prev"]["plan"]
        assert st["files_touched"] == ["f.py"]
        assert st["last_tool"]["name"] == "t"
        assert st["last_test"]["cmd"] == "pytest"
        assert st["current_step"] == 4
        assert st["open_items"] == ["a"]
        assert st["created_at"] == 123
    assert m.task_state_save(_h(), "s", "")["goal"] == "old goal"


def test_open_items_fallback_to_prev_when_plan_all_done(env):
    env["prev"] = {"goal": "g", "open_items": ["keep"]}
    h = _h(_todo_read=lambda sid: {"items": [{"text": "a", "done": True}]})
    st = m.task_state_save(h, "s", "g")
    assert st["plan"] == [{"text": "a", "status": "done"}]
    assert st["open_items"] == ["keep"]


def test_todo_read_shapes_and_limit(env):
    items = [{"text": "a", "done": True}, {"content": "b"}, {"text": "c", "status": "done"},
             {"text": "d", "status": "wip"}]
    items += [{"text": "x%d" % i} for i in range(30)]
    st = m.task_state_save(_h(_todo_read=lambda sid: {"items": items}), "s", "g")
    assert len(st["plan"]) == 20
    assert st["plan"][0] == {"text": "a", "status": "done"}
    assert st["plan"][1] == {"text": "b", "status": "open"}
    assert st["plan"][2]["status"] == "done"
    assert st["plan"][3]["status"] == "wip"
    assert st["open_items"][0] == "b" and len(st["open_items"]) == 10


def test_todo_text_truncated(env):
    st = m.task_state_save(_h(_todo_read=lambda sid: {"items": [{"text": "q" * 500}]}), "s", "g")
    assert len(st["plan"][0]["text"]) == 200


def test_todo_read_error_falls_back_to_prev_plan(env):
    env["prev"] = {"goal": "g", "plan": [{"text": "p", "status": "open"}]}

    def boom(sid):
        raise RuntimeError("x")
    st = m.task_state_save(_h(_todo_read=boom), "s", "g")
    assert st["plan"] == [{"text": "p", "status": "open"}]


def test_edits_last_20_and_error(env):
    env["bundle"] = {"edits": [{"path": "p%d" % i} for i in range(25)]}
    st = m.task_state_save(_h(), "s", "g")
    assert st["files_touched"] == ["p%d" % i for i in range(5, 25)]
    env["bundle"] = {"edits": [1], "text": "g"}
    env["prev"] = {"files_touched": ["old"]}
    st = m.task_state_save(_h(), "s", "g")
    assert st["files_touched"] == ["old"]


def test_last_tool_from_traj(env):
    traj = [{"tool": "a", "ok": 1, "args": "1"}, "junk", {"tool": "b", "ok": 0, "args": "z" * 400}, {"nope": 1}]
    st = m.task_state_save(_h(), "s", "g", traj=traj)
    assert st["last_tool"]["name"] == "b" and st["last_tool"]["ok"] is False
    assert len(st["last_tool"]["args"]) == 200


def test_last_tool_from_commands_then_prev(env):
    env["bundle"] = {"commands": [{"cmd": "ls", "ok": 1}, {"cmd": "pwd", "ok": 0}]}
    st = m.task_state_save(_h(), "s", "g", traj=[{"x": 1}])
    assert st["last_tool"] == {"name": "run", "ok": False, "args": "pwd"}
    env["bundle"] = {}
    env["prev"] = {"last_tool": {"name": "p", "ok": True, "args": "a"}}
    assert m.task_state_save(_h(), "s", "g")["last_tool"]["name"] == "p"


def test_tests_ran_and_prev(env):
    env["bundle"] = {"tests": {"ran": True, "cmd": "pytest -q", "rc": 1, "ok": False}}
    st = m.task_state_save(_h(), "s", "g")
    assert st["last_test"] == {"cmd": "pytest -q", "rc": 1, "ok": False}
    env["bundle"] = {"tests": {"ran": False}}
    env["prev"] = {"last_test": {"cmd": "old", "rc": 0, "ok": True}}
    assert m.task_state_save(_h(), "s", "g")["last_test"]["cmd"] == "old"


def test_extra_step(env):
    env["prev"] = {"current_step": 3}
    assert m.task_state_save(_h(), "s", "g", extra={"step": 7})["current_step"] == 7
    assert m.task_state_save(_h(), "s", "g", extra={})["current_step"] == 3
    assert m.task_state_save(_h(), "s", "g", extra=None)["current_step"] == 3


def test_secret_scrub_applied_and_truncated(env):
    env["bundle"] = {"tests": {"ran": True, "cmd": "run SECRET", "rc": 0, "ok": True}}
    h = _h(_secret_scrub=lambda s: s.replace("SECRET", "***"))
    st = m.task_state_save(h, "s", "goal SECRET " + "a" * 2000,
                           traj=[{"tool": "t", "ok": 1, "args": "tok SECRET"}])
    assert "SECRET" not in st["goal"] and len(st["goal"]) == 1000
    assert st["last_tool"]["args"] == "tok ***"
    assert st["last_test"]["cmd"] == "run ***"


def test_secret_scrub_error_ignored(env):
    def boom(s):
        raise ValueError
    st = m.task_state_save(_h(_secret_scrub=boom), "s", "g")
    assert st["goal"] == "g"


def test_external_backend(env):
    env["prev"] = {"goal": "INTERNAL"}
    pub = FakePub(prev={"goal": "ext goal", "created_at": 5})
    h = _h(_PUBMEM=pub, _external_profile=lambda: True)
    st = m.task_state_save(h, "s", "nastavi")
    assert st["goal"] == "ext goal" and st["created_at"] == 5
    assert pub.loaded == ["s"] and pub.saved == [("s", st)]
    assert env["saved"] == []


def test_external_without_pubmem(env):
    h = _h(_PUBMEM=None, _external_profile=lambda: True)
    st = m.task_state_save(h, "s", "goal")
    assert st["goal"] == "goal"
    assert env["saved"] == []


def test_external_load_returns_none(env):
    pub = FakePub(prev=None)
    st = m.task_state_save(_h(_PUBMEM=pub, _external_profile=lambda: True), "s", "goal")
    assert st["goal"] == "goal" and pub.saved


def test_save_error_returns_none(env, monkeypatch):
    def boom(sid, st):
        raise OSError
    monkeypatch.setattr(sys.modules["gama_memory_service"], "task_save", boom)
    assert m.task_state_save(_h(), "s", "g") is None


def test_missing_dep_raises(env):
    with pytest.raises(AttributeError):
        m.task_state_save(types.SimpleNamespace(), "s", "g")


def test_external_profile_error_returns_none(env):
    def boom():
        raise RuntimeError
    assert m.task_state_save(_h(_external_profile=boom), "s", "g") is None


def test_sid_stringified(env):
    assert m.task_state_save(_h(), 42, "g")["sid"] == "42"


def test_wrapper_defaults_and_forwarding(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_task_state_save_core",
                        lambda h, sid, **kw: seen.append((h, sid, kw)) or "R")
    assert g._task_state_save("sid") == "R"
    h, sid, kw = seen[-1]
    assert h is sys.modules[g.__name__] and sid == "sid"
    assert kw == {"text": "", "status": "running", "traj": None, "extra": None}
    g._task_state_save("s2", "t", "done", [1], {"step": 2})
    assert seen[-1][2] == {"text": "t", "status": "done", "traj": [1], "extra": {"step": 2}}
    g._task_state_save("s3", text="a", status="x", traj=[], extra={"k": 1})
    assert seen[-1][2] == {"text": "a", "status": "x", "traj": [], "extra": {"k": 1}}
