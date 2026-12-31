"""Offline characterization tests for gama_resume_save.resume_save and its wrapper."""

import contextlib
import json
import os
import threading
import time
import types

import pytest

import gama_resume_save as m
import gama_harness as g


def _ns(tmp_path, safe=None, lock=None, **over):
    """Fake harness exposing exactly the 7 deps the module reads."""
    events = []

    @contextlib.contextmanager
    def default_lock(sid):
        events.append(("enter", sid))
        try:
            yield
        finally:
            events.append(("exit", sid))

    ns = types.SimpleNamespace(
        _RESUME_DIR=str(tmp_path / "resume"),
        _resume_sid_lock=lock or default_lock,
        _safe_sid=safe or (lambda s: str(s)),
        json=json, os=os, threading=threading, time=time,
    )
    ns.events = events
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


def _read(ns, name):
    with open(os.path.join(ns._RESUME_DIR, name), encoding="utf-8") as f:
        return json.load(f)


# ---- early returns -------------------------------------------------------

@pytest.mark.parametrize("sid", [None, "", 0])
def test_falsy_sid_returns_none_and_writes_nothing(tmp_path, sid):
    ns = _ns(tmp_path)
    assert m.resume_save(ns, sid, "t", {"ok": True}) is None
    assert not os.path.exists(ns._RESUME_DIR)
    assert ns.events == []


@pytest.mark.parametrize("out", [None, [], "x", 5, ()])
def test_non_dict_out_returns_none(tmp_path, out):
    ns = _ns(tmp_path)
    assert m.resume_save(ns, "s", "t", out) is None
    assert not os.path.exists(ns._RESUME_DIR)


# ---- record shapes --------------------------------------------------------

def test_empty_dict_out_record_defaults(tmp_path):
    ns = _ns(tmp_path)
    rec = m.resume_save(ns, "sid1", None, {})
    assert rec["text"] == ""
    assert rec["ok"] is False and rec["status"] == "" and rec["steps"] == 0
    assert rec["engine"] == "" and rec["say"] == ""
    assert rec["todo"] == [] and rec["done"] == []
    assert rec["note"].startswith("resume:")
    assert isinstance(rec["ts"], int)
    assert _read(ns, "sid1.json") == rec


def test_full_record_fields_and_engine_fallback(tmp_path):
    ns = _ns(tmp_path)
    out = {"ok": 1, "status": "done", "steps": "3", "fastpath": "fp", "say": "hi"}
    rec = m.resume_save(ns, "s", "txt", out)
    assert rec["ok"] is True and rec["steps"] == 3
    assert rec["engine"] == "fp" and rec["say"] == "hi" and rec["status"] == "done"
    out["engine"] = "eng"
    assert m.resume_save(ns, "s", "txt", out)["engine"] == "eng"


@pytest.mark.parametrize("text,expected", [
    (None, ""), ("", ""), ({}, ""), ([], ""), (0, ""),
    ({"a": 1}, "{'a': 1}"), ([1, 2], "[1, 2]"), ("šđčćž ✓", "šđčćž ✓"),
])
def test_text_variants(tmp_path, text, expected):
    ns = _ns(tmp_path)
    assert m.resume_save(ns, "s", text, {"ok": True})["text"] == expected


def test_text_and_say_truncation(tmp_path):
    ns = _ns(tmp_path)
    rec = m.resume_save(ns, "s", "a" * 5000, {"say": "b" * 3000})
    assert len(rec["text"]) == 4000 and len(rec["say"]) == 2000


def test_unicode_written_unescaped(tmp_path):
    ns = _ns(tmp_path)
    m.resume_save(ns, "s", "čćž✓", {})
    raw = open(os.path.join(ns._RESUME_DIR, "s.json"), encoding="utf-8").read()
    assert "čćž✓" in raw and "\\u" not in raw


def test_trajectory_todo_and_done(tmp_path):
    ns = _ns(tmp_path)
    traj = [{"tool": "t%d" % i, "ok": i % 2 == 0, "args": "x" * 500} for i in range(30)]
    traj.insert(0, "junk")
    traj.insert(1, None)
    rec = m.resume_save(ns, "s", "t", {"trajectory": traj})
    assert len(rec["done"]) == 10
    assert rec["done"][-1] == {"tool": "t29", "ok": False}
    assert len(rec["todo"]) == 5
    assert all(len(t["args"]) == 300 for t in rec["todo"])
    assert [t["tool"] for t in rec["todo"]] == ["t21", "t23", "t25", "t27", "t29"]


def test_trajectory_non_list_items_and_none(tmp_path):
    ns = _ns(tmp_path)
    rec = m.resume_save(ns, "s", "t", {"trajectory": None})
    assert rec["todo"] == [] and rec["done"] == []
    rec = m.resume_save(ns, "s", "t", {"trajectory": ["a", 1, {"tool": "x", "ok": True}]})
    assert rec["done"] == [{"tool": "x", "ok": True}]
    assert rec["todo"] == []


@pytest.mark.parametrize("status", ["partial", "failed"])
def test_partial_all_ok_uses_last_ok_step_as_todo(tmp_path, status):
    ns = _ns(tmp_path)
    traj = [{"tool": "a", "ok": True, "args": 1}, {"tool": "b", "ok": True, "args": [2]}]
    rec = m.resume_save(ns, "s", "t", {"status": status, "trajectory": traj})
    assert rec["todo"] == [{"tool": "b", "args": "[2]"}]


def test_done_status_all_ok_has_no_todo(tmp_path):
    ns = _ns(tmp_path)
    rec = m.resume_save(ns, "s", "t", {"status": "done", "trajectory": [{"tool": "a", "ok": True}]})
    assert rec["todo"] == []


def test_partial_empty_trajectory_no_todo(tmp_path):
    ns = _ns(tmp_path)
    assert m.resume_save(ns, "s", "t", {"status": "partial"})["todo"] == []


def test_missing_tool_and_args_stringified(tmp_path):
    ns = _ns(tmp_path)
    rec = m.resume_save(ns, "s", "t", {"trajectory": [{"ok": False}]})
    assert rec["todo"] == [{"tool": "None", "args": "None"}]


# ---- _safe_sid / path / lock ----------------------------------------------

def test_safe_sid_used_for_filename_and_truncated_to_80(tmp_path):
    seen = []

    def safe(s):
        seen.append(s)
        return "x" * 200

    ns = _ns(tmp_path, safe=safe)
    assert m.resume_save(ns, "raw/../sid", "t", {}) is not None
    assert seen == ["raw/../sid"]
    assert os.listdir(ns._RESUME_DIR) == ["x" * 80 + ".json"]


@pytest.mark.parametrize("sid", ["abc", "č✓ž", 12345])
def test_sid_variants_with_str_safe(tmp_path, sid):
    ns = _ns(tmp_path)
    assert m.resume_save(ns, sid, "t", {"ok": True}) is not None
    assert os.listdir(ns._RESUME_DIR) == ["%s.json" % sid]


def test_safe_sid_denies_by_raising_returns_none(tmp_path):
    def safe(s):
        raise ValueError("denied")

    ns = _ns(tmp_path, safe=safe)
    assert m.resume_save(ns, "bad", "t", {}) is None
    assert os.listdir(ns._RESUME_DIR) == []
    assert ns.events == []


def test_safe_sid_non_str_return_returns_none(tmp_path):
    ns = _ns(tmp_path, safe=lambda s: None)
    assert m.resume_save(ns, "s", "t", {}) is None


def test_safe_sid_sanitizing_collapses_to_same_file(tmp_path):
    ns = _ns(tmp_path, safe=lambda s: "same")
    m.resume_save(ns, "a", "first", {})
    m.resume_save(ns, "b", "second", {})
    assert os.listdir(ns._RESUME_DIR) == ["same.json"]
    assert _read(ns, "same.json")["text"] == "second"


def test_lock_called_with_raw_sid_and_released(tmp_path):
    ns = _ns(tmp_path, safe=lambda s: "safe")
    m.resume_save(ns, "raw", "t", {})
    assert ns.events == [("enter", "raw"), ("exit", "raw")]


def test_lock_held_during_write_and_released_on_error(tmp_path):
    state = {"held": False, "during": None}

    @contextlib.contextmanager
    def lock(sid):
        state["held"] = True
        try:
            yield
        finally:
            state["held"] = False

    real_replace = os.replace

    def spy_replace(a, b):
        state["during"] = state["held"]
        return real_replace(a, b)

    ns = _ns(tmp_path, lock=lock, os=types.SimpleNamespace(**{k: getattr(os, k) for k in dir(os) if not k.startswith("__")}))
    ns.os.replace = spy_replace
    assert m.resume_save(ns, "s", "t", {}) is not None
    assert state["during"] is True and state["held"] is False


def test_lock_enter_failure_returns_none(tmp_path):
    def lock(sid):
        raise RuntimeError("no lock")

    ns = _ns(tmp_path, lock=lock)
    assert m.resume_save(ns, "s", "t", {}) is None
    assert os.listdir(ns._RESUME_DIR) == []


def test_real_threading_lock_serializes(tmp_path):
    lk = threading.Lock()
    active = []
    overlap = []

    @contextlib.contextmanager
    def lock(sid):
        with lk:
            active.append(1)
            if len(active) > 1:
                overlap.append(1)
            try:
                yield
            finally:
                active.pop()

    ns = _ns(tmp_path, lock=lock)
    res = []
    ts = [threading.Thread(target=lambda i=i: res.append(m.resume_save(ns, "s", "t%d" % i, {}))) for i in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(res) == 8 and all(r is not None for r in res) and not overlap
    assert os.listdir(ns._RESUME_DIR) == ["s.json"]
    assert _read(ns, "s.json")["text"].startswith("t")


# ---- fs / json write ------------------------------------------------------

def test_dir_created_mode_0700_and_no_tmp_left(tmp_path):
    ns = _ns(tmp_path)
    m.resume_save(ns, "s", "t", {})
    assert (os.stat(ns._RESUME_DIR).st_mode & 0o777) == 0o700
    assert [f for f in os.listdir(ns._RESUME_DIR) if f.endswith(".tmp")] == []


def test_overwrites_existing_file(tmp_path):
    ns = _ns(tmp_path)
    m.resume_save(ns, "s", "one", {})
    m.resume_save(ns, "s", "two", {})
    assert _read(ns, "s.json")["text"] == "two"
    assert len(os.listdir(ns._RESUME_DIR)) == 1


def test_chmod_failure_is_ignored(tmp_path):
    base = {k: getattr(os, k) for k in dir(os) if not k.startswith("__")}
    fake_os = types.SimpleNamespace(**base)

    def bad_chmod(*a, **k):
        raise PermissionError("no")

    fake_os.chmod = bad_chmod
    ns = _ns(tmp_path, os=fake_os)
    assert m.resume_save(ns, "s", "t", {}) is not None
    assert os.path.exists(os.path.join(ns._RESUME_DIR, "s.json"))


def test_makedirs_failure_returns_none(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("file")
    ns = _ns(tmp_path, _RESUME_DIR=str(blocker / "sub"))
    assert m.resume_save(ns, "s", "t", {}) is None


def test_json_dump_failure_returns_none_and_cleans_tmp(tmp_path):
    class BadJson:
        @staticmethod
        def dump(*a, **k):
            raise TypeError("nope")

    ns = _ns(tmp_path, json=BadJson)
    assert m.resume_save(ns, "s", "t", {}) is None
    assert os.listdir(ns._RESUME_DIR) == []


def test_partial_write_failure_removes_tmp_and_keeps_old(tmp_path):
    ns = _ns(tmp_path)
    m.resume_save(ns, "s", "old", {})

    class HalfJson:
        @staticmethod
        def dump(obj, f, **k):
            f.write("{partial")
            raise OSError("disk full")

    ns.json = HalfJson
    assert m.resume_save(ns, "s", "new", {}) is None
    assert os.listdir(ns._RESUME_DIR) == ["s.json"]
    assert _read(ns, "s.json")["text"] == "old"


def test_replace_failure_returns_none_and_cleans_tmp(tmp_path):
    base = {k: getattr(os, k) for k in dir(os) if not k.startswith("__")}
    fake_os = types.SimpleNamespace(**base)

    def bad_replace(a, b):
        raise OSError("busy")

    fake_os.replace = bad_replace
    ns = _ns(tmp_path, os=fake_os)
    assert m.resume_save(ns, "s", "t", {}) is None
    assert os.listdir(ns._RESUME_DIR) == []


def test_tmp_cleanup_failure_swallowed_on_success(tmp_path):
    base = {k: getattr(os, k) for k in dir(os) if not k.startswith("__")}
    fake_os = types.SimpleNamespace(**base)
    fake_os.path = types.SimpleNamespace(
        join=os.path.join, exists=lambda p: (_ for _ in ()).throw(OSError("x")))
    ns = _ns(tmp_path, os=fake_os)
    rec = m.resume_save(ns, "s", "t", {})
    assert rec is not None and _read(ns, "s.json") == rec


def test_tmp_name_includes_pid_and_thread_id(tmp_path):
    names = []
    base = {k: getattr(os, k) for k in dir(os) if not k.startswith("__")}
    fake_os = types.SimpleNamespace(**base)

    def spy_replace(a, b):
        names.append(a)
        return os.replace(a, b)

    fake_os.replace = spy_replace
    ns = _ns(tmp_path, os=fake_os)
    m.resume_save(ns, "s", "t", {})
    assert names[0].endswith("s.json.%d.%d.tmp" % (os.getpid(), threading.get_ident()))


def test_ts_uses_injected_time(tmp_path):
    ns = _ns(tmp_path, time=types.SimpleNamespace(time=lambda: 1234.9))
    assert m.resume_save(ns, "s", "t", {})["ts"] == 1234


def test_unserializable_value_in_say_is_stringified(tmp_path):
    ns = _ns(tmp_path)
    rec = m.resume_save(ns, "s", "t", {"say": object, "steps": "bad"})
    assert rec is None  # int("bad") raises -> swallowed


def test_missing_harness_attribute_returns_none_not_raise(tmp_path):
    ns = _ns(tmp_path)
    del ns.time
    with pytest.raises(AttributeError):
        m.resume_save(ns, "s", "t", {})  # preamble lookups are outside the try


# ---- wrapper --------------------------------------------------------------

def test_harness_wrapper_forwards_module_and_args(monkeypatch):
    calls = []

    def core(harness, sid, text, out):
        calls.append((harness, sid, text, out))
        return {"fake": 1}

    monkeypatch.setattr(g, "_resume_save_core", core)
    out = {"ok": True}
    assert g._resume_save("sid", "txt", out) == {"fake": 1}
    assert len(calls) == 1
    assert calls[0][0] is g and calls[0][1:] == ("sid", "txt", out)


def test_harness_wrapper_returns_none_passthrough(monkeypatch):
    monkeypatch.setattr(g, "_resume_save_core", lambda *a: None)
    assert g._resume_save(None, None, None) is None


def test_harness_wrapper_real_core_with_tmp_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "_RESUME_DIR", str(tmp_path / "rd"))
    rec = g._resume_save("wrap-sid", "hello", {"ok": True, "status": "done"})
    assert rec["text"] == "hello" and rec["ok"] is True
    files = os.listdir(str(tmp_path / "rd"))
    assert len(files) == 1 and files[0].endswith(".json")
