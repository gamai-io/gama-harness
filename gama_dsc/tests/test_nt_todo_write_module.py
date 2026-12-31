"""Offline characterization tests for gama_nt_todo_write.nt_todo_write and harness wrapper g._nt_todo_write."""
import json
import os
import threading
import time
import types

import gama_nt_todo_write as m
import gama_harness as g


def _ns(tmp_path, sid_now="cursid", **kw):
    calls = []
    ns = types.SimpleNamespace(
        _TODO_FILE=str(tmp_path / "todos.json"),
        _TODO_LOCK=threading.Lock(),
        _cur_sid_now=lambda: sid_now,
        _nt_iso=lambda: "2020-01-01T00:00:00",
        _todo_write=lambda sid, items: calls.append((sid, items)),
        json=json, os=os, time=time,
    )
    ns.calls = calls
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


def _load(ns):
    with open(ns._TODO_FILE, encoding="utf-8") as f:
        return json.load(f)


def test_sid_explicit_and_result_shape(tmp_path):
    ns = _ns(tmp_path)
    r = m.nt_todo_write(ns, {"sid": " abc ", "items": ["a", "b"]})
    assert r["ok"] is True and r["sid"] == "abc"
    assert r["texts"] == ["a", "b"] and r["count"] == 2 and r["done"] == 0
    assert r["path"] == ns._TODO_FILE
    assert r["items"] == [{"text": "a", "status": "todo", "i": 0},
                          {"text": "b", "status": "todo", "i": 1}]
    d = _load(ns)
    assert d["abc"]["ts"] == "2020-01-01T00:00:00"
    assert isinstance(d["abc"]["updated"], float)
    assert not os.path.exists(ns._TODO_FILE + ".tmp")


def test_sid_fallbacks(tmp_path):
    assert m.nt_todo_write(_ns(tmp_path), {"items": ["x"]})["sid"] == "cursid"

    def boom():
        raise RuntimeError("x")
    assert m.nt_todo_write(_ns(tmp_path, _cur_sid_now=boom), {})["sid"] == "default"
    assert m.nt_todo_write(_ns(tmp_path, sid_now=None), {"sid": ""})["sid"] == "default"
    long = m.nt_todo_write(_ns(tmp_path), {"sid": "s" * 300})
    assert len(long["sid"]) == 120


def test_text_fallback_and_string_items(tmp_path):
    ns = _ns(tmp_path)
    r = m.nt_todo_write(ns, {"text": "  single  "})
    assert r["texts"] == ["single"]
    r = m.nt_todo_write(ns, {"items": "plain"})
    assert r["texts"] == ["plain"]
    # items=None-less empty string: keeps existing items
    r = m.nt_todo_write(ns, {"items": "   "})
    assert r["texts"] == ["plain"]


def test_read_only_preserves_and_clear(tmp_path):
    ns = _ns(tmp_path)
    m.nt_todo_write(ns, {"items": ["a"]})
    r = m.nt_todo_write(ns, {})
    assert r["texts"] == ["a"]
    r = m.nt_todo_write(ns, {"items": []})  # empty list does not clear
    assert r["texts"] == ["a"]


def test_dict_items_validation(tmp_path):
    ns = _ns(tmp_path)
    items = [
        {"text": "t1", "status": "DONE", "confidence": "Verified"},
        {"task": "t2", "status": "bogus", "confidence": "nope"},
        {"title": "t3", "status": "doing"},
        {"text": "", "status": "done"},
        {"status": "done"},
        "   ",
        5,
    ]
    r = m.nt_todo_write(ns, {"items": items})
    assert r["items"] == [
        {"text": "t1", "status": "done", "i": 0, "confidence": "verified"},
        {"text": "t2", "status": "todo", "i": 1},
        {"text": "t3", "status": "doing", "i": 2},
        {"text": "5", "status": "todo", "i": 6},
    ]
    assert r["done"] == 1 and r["count"] == 4


def test_limits(tmp_path):
    ns = _ns(tmp_path)
    r = m.nt_todo_write(ns, {"items": ["x" * 600] + ["y"] * 300})
    assert r["count"] == 200
    assert len(r["items"][0]["text"]) == 500


def test_replace_semantics_and_sid_isolation(tmp_path):
    ns = _ns(tmp_path)
    m.nt_todo_write(ns, {"sid": "a", "items": ["1", "2"]})
    m.nt_todo_write(ns, {"sid": "b", "items": ["z"]})
    r = m.nt_todo_write(ns, {"sid": "a", "items": ["3"]})
    assert r["texts"] == ["3"]
    d = _load(ns)
    assert set(d) == {"a", "b"} and d["b"]["items"][0]["text"] == "z"


def test_sync_call(tmp_path):
    ns = _ns(tmp_path)
    m.nt_todo_write(ns, {"sid": "s", "items": [{"text": "a", "status": "done"}, "b"]})
    assert ns.calls == [("s", [{"text": "a", "status": "done", "done": True},
                               {"text": "b", "status": "todo", "done": False}])]


def test_sync_exception_swallowed(tmp_path):
    def bad(sid, items):
        raise ValueError("no")
    r = m.nt_todo_write(_ns(tmp_path, _todo_write=bad), {"items": ["a"]})
    assert r["ok"] is True


def test_corrupt_or_nondict_file_reset(tmp_path):
    ns = _ns(tmp_path)
    with open(ns._TODO_FILE, "w") as f:
        f.write("{not json")
    r = m.nt_todo_write(ns, {"sid": "a", "items": ["x"]})
    assert r["ok"] and _load(ns)["a"]["items"][0]["text"] == "x"
    with open(ns._TODO_FILE, "w") as f:
        f.write("[1,2]")
    r = m.nt_todo_write(ns, {"sid": "a"})
    assert r["ok"] and r["items"] == []
    with open(ns._TODO_FILE, "w") as f:
        f.write(json.dumps({"a": "notdict"}))
    assert m.nt_todo_write(ns, {"sid": "a"})["items"] == []


def test_write_error(tmp_path):
    ns = _ns(tmp_path)
    ns._TODO_FILE = str(tmp_path / "nodir" / "todos.json")
    r = m.nt_todo_write(ns, {"items": ["a"]})
    assert r["ok"] is False and r["err"].startswith("todo_write: ")
    assert len(r["err"]) <= len("todo_write: ") + 150
    assert ns.calls == []


def test_replace_failure(tmp_path):
    ns = _ns(tmp_path)

    class _OS:
        path = os.path

        @staticmethod
        def replace(a, b):
            raise OSError("rep fail")
    ns.os = _OS
    r = m.nt_todo_write(ns, {"items": ["a"]})
    assert r["ok"] is False and "rep fail" in r["err"]


def test_lock_held_during_write(tmp_path):
    ns = _ns(tmp_path)
    seen = []

    class _Lock:
        def __enter__(self):
            seen.append("enter")

        def __exit__(self, *a):
            seen.append("exit")
    ns._TODO_LOCK = _Lock()
    ns._todo_write = lambda sid, items: seen.append("sync")
    m.nt_todo_write(ns, {"items": ["a"]})
    assert seen == ["enter", "exit", "sync"]


def test_wrapper_forwarding(monkeypatch):
    got = []
    monkeypatch.setattr(g, "_nt_todo_write_core",
                        lambda h, a: got.append((h, a)) or {"ok": "fwd"}, raising=False)
    # wrapper resolves module-level name at call time
    r = g._nt_todo_write({"x": 1})
    assert r == {"ok": "fwd"}
    assert got[0][0] is g and got[0][1] == {"x": 1}
