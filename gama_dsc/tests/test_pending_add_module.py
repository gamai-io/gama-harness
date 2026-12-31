"""Offline characterization tests for gama_pending_add.pending_add and the harness wrapper.

Fake harness namespaces supply all six dependencies:
_CUR_SID_V, _PENDING_EDITS, _PENDING_LOCK, _push_notify_async, emit_event, time.
No real network or filesystem side effects are used.
"""
import difflib
import os
import pathlib
import re
import sys
import types
import uuid

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_pending_add import pending_add  # noqa: E402


# ---------------------------------------------------------------- fakes


class FakeTime:
    def __init__(self, values=(1000.0,)):
        self.values = list(values)
        self.calls = 0

    def time(self):
        v = self.values[min(self.calls, len(self.values) - 1)]
        self.calls += 1
        return v


class FakeSid:
    def __init__(self, value=""):
        self.value = value
        self.get_calls = 0

    def get(self):
        self.get_calls += 1
        if isinstance(self.value, BaseException):
            raise self.value
        return self.value


class FakeLock:
    def __init__(self, events=None, enter_exc=None, exit_exc=None):
        self.events = [] if events is None else events
        self.enter_exc = enter_exc
        self.exit_exc = exit_exc
        self.enter = 0
        self.exit = 0
        self.held = False

    def __enter__(self):
        self.enter += 1
        if self.enter_exc is not None:
            raise self.enter_exc
        self.held = True
        self.events.append("lock_enter")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.exit += 1
        self.held = False
        self.events.append("lock_exit")
        if self.exit_exc is not None:
            raise self.exit_exc
        return False


class RecordingDict(dict):
    def __init__(self, lock, events):
        super().__init__()
        self._lock = lock
        self.events = events

    def __setitem__(self, key, value):
        self.events.append(("set", key, self._lock.held))
        super().__setitem__(key, value)


class LockCheckDict(dict):
    def __init__(self, lock, events, *a, **kw):
        super().__init__(*a, **kw)
        self._lock = lock
        self.events = events

    def update(self, *a, **kw):
        self.events.append(("update", self._lock.held))
        super().update(*a, **kw)


class RaisingDict(dict):
    def __init__(self, exc):
        super().__init__()
        self.exc = exc

    def __setitem__(self, key, value):
        raise self.exc

    def update(self, *a, **kw):
        raise self.exc


def make_harness(sid="S1", entries=None, events=None, now=(1000.0,), lock=None,
                 push_exc=None, emit_exc=None):
    events = [] if events is None else events
    lock = FakeLock(events) if lock is None else lock
    if entries is None:
        entries = RecordingDict(lock, events)
    h = types.SimpleNamespace()
    h._CUR_SID_V = FakeSid(sid)
    h._PENDING_EDITS = entries
    h._PENDING_LOCK = lock
    h.push_calls = []
    h.emit_calls = []

    def _push(*a, **kw):
        h.push_calls.append((a, kw, lock.held))
        events.append("push")
        if push_exc is not None:
            raise push_exc
        return "pushed"

    def _emit(ev):
        h.emit_calls.append((ev, lock.held))
        events.append("emit")
        if emit_exc is not None:
            raise emit_exc
        return "emitted"

    h._push_notify_async = _push
    h.emit_event = _emit
    h.time = FakeTime(now)
    return h


def set_uuid(monkeypatch, *hexes):
    it = iter(hexes)
    calls = []

    def _u():
        val = next(it, "ffffffffffffffff")
        calls.append(val)
        return types.SimpleNamespace(hex=val)

    monkeypatch.setattr(uuid, "uuid4", _u)
    return calls


def expected_diff(before, after, path):
    return "".join(difflib.unified_diff(
        str(before or "").splitlines(True), str(after or "").splitlines(True),
        fromfile="a/" + str(path), tofile="b/" + str(path), n=2))


SIMPLE_DIFF = "--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x\n+y\n"


# ---------------------------------------------------------------- new entry / result shapes


def test_new_entry_exact_shapes_and_side_effects(monkeypatch):
    calls = set_uuid(monkeypatch, "abcdef1234567890")
    events = []
    h = make_harness(sid="S1", events=events, now=[1000.0])
    r = pending_add(h, "a.py", "x\n", "y\n")

    _id = "ed_1000000_abcdef12"
    assert r == {
        "ok": False,
        "pending": "edit",
        "id": _id,
        "path": "a.py",
        "diff": SIMPLE_DIFF,
        "hint": "The edit was NOT saved. Awaiting approval: POST /approve_edit with id=%s and allow=true" % _id,
    }
    assert list(r) == ["ok", "pending", "id", "path", "diff", "hint"]
    assert type(r["ok"]) is bool

    e = h._PENDING_EDITS[_id]
    assert e == {
        "kind": "edit",
        "path": "a.py",
        "target": "a.py",
        "before": "x\n",
        "after": "y\n",
        "ts": 1000.0,
        "label": "edit",
        "sid": "S1",
    }
    assert list(e) == ["kind", "path", "target", "before", "after", "ts", "label", "sid"]
    assert calls == ["abcdef1234567890"]

    assert h.emit_calls == [({
        "type": "edit_pending",
        "id": _id,
        "path": "a.py",
        "diff": SIMPLE_DIFF,
        "sid": "S1",
    }, False)]
    assert list(h.emit_calls[0][0]) == ["type", "id", "path", "diff", "sid"]

    assert h.push_calls == [((
        "GAMACODE needs your input",
        "a.py",
    ), {"tag": "appr-" + _id, "url": "/ui?sid=S1"}, False)]

    assert events == ["lock_enter", ("set", _id, True), "lock_exit", "emit", "push"]
    assert h._PENDING_LOCK.enter == 1 and h._PENDING_LOCK.exit == 1
    assert h._PENDING_LOCK.held is False
    assert h.time.calls == 2
    assert h._CUR_SID_V.get_calls == 3


# ---------------------------------------------------------------- path variants


@pytest.mark.parametrize("path,expected", [
    ("simple.py", "simple.py"),
    ("", ""),
    (None, "None"),
    (123, "123"),
    ("документ/文件/😀.py", "документ/文件/😀.py"),
    ("dir with space/ć.txt", "dir with space/ć.txt"),
    (pathlib.Path("/tmp/a/b.py"), "/tmp/a/b.py"),
])
def test_path_variants_are_str_encoded(monkeypatch, path, expected):
    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(sid="S1", now=[1000.0])
    r = pending_add(h, path, "old\n", "new\n")
    _id = "ed_1000000_abcdef12"
    assert r["path"] == expected
    e = h._PENDING_EDITS[_id]
    assert e["path"] == expected and e["target"] == expected
    assert "--- a/%s\n" % expected in r["diff"]
    assert "+++ b/%s\n" % expected in r["diff"]
    assert h.emit_calls == [({
        "type": "edit_pending", "id": _id, "path": expected,
        "diff": expected_diff("old\n", "new\n", path), "sid": "S1",
    }, False)]
    assert h.push_calls == [((
        "GAMACODE needs your input", expected[:140],
    ), {"tag": "appr-" + _id, "url": "/ui?sid=S1"}, False)]


def test_path_custom_str_object(monkeypatch):
    class P:
        def __str__(self):
            return "custom/target.py"

    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(now=[1000.0])
    r = pending_add(h, P(), "a\n", "b\n")
    _id = "ed_1000000_abcdef12"
    assert r["path"] == "custom/target.py"
    assert h._PENDING_EDITS[_id]["path"] == "custom/target.py"
    assert h._PENDING_EDITS[_id]["target"] == "custom/target.py"
    assert "--- a/custom/target.py\n" in r["diff"]
    assert h.push_calls[0][0][1] == "custom/target.py"


def test_long_path_full_in_entry_result_diff_but_push_truncated_to_140(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    path = "p" * 200
    h = make_harness(now=[1000.0])
    r = pending_add(h, path, "a\n", "b\n")
    _id = "ed_1000000_abcdef12"
    assert r["path"] == path
    assert h._PENDING_EDITS[_id]["path"] == path
    assert h._PENDING_EDITS[_id]["target"] == path
    assert "--- a/%s\n" % path in r["diff"]
    assert h.emit_calls[0][0]["path"] == path
    assert h.push_calls[0][0] == ("GAMACODE needs your input", "p" * 140)
    assert len(h.push_calls[0][0][1]) == 140


# ---------------------------------------------------------------- before/after variants


@pytest.mark.parametrize("before,after,exp_before,exp_after,exp_diff", [
    (None, None, "", "", ""),
    ("", "", "", "", ""),
    (None, "new\n", "", "new\n",
     "--- a/f\n+++ b/f\n@@ -0,0 +1 @@\n+new\n"),
    ("old\n", None, "old\n", "",
     "--- a/f\n+++ b/f\n@@ -1 +0,0 @@\n-old\n"),
    (0, False, "", "", ""),
    ([], {}, "", "", ""),
    (123, 4.5, "123", "4.5",
     "--- a/f\n+++ b/f\n@@ -1 +1 @@\n-123+4.5"),
    ("ćčžšđ\n", "ž\n", "ćčžšđ\n", "ž\n",
     "--- a/f\n+++ b/f\n@@ -1 +1 @@\n-ćčžšđ\n+ž\n"),
])
def test_before_after_variants(monkeypatch, before, after, exp_before, exp_after, exp_diff):
    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(now=[1000.0])
    r = pending_add(h, "f", before, after)
    _id = "ed_1000000_abcdef12"
    e = h._PENDING_EDITS[_id]
    assert e["before"] == exp_before
    assert e["after"] == exp_after
    assert r["diff"] == exp_diff
    assert h.emit_calls[0][0]["diff"] == exp_diff


def test_large_before_after_stored_full_diff_truncated_to_8000(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    before = "L" * 50000
    after = "R" * 50000
    h = make_harness(now=[1000.0])
    r = pending_add(h, "f", before, after)
    _id = "ed_1000000_abcdef12"
    e = h._PENDING_EDITS[_id]
    assert e["before"] == before and len(e["before"]) == 50000
    assert e["after"] == after and len(e["after"]) == 50000
    full = expected_diff(before, after, "f")
    assert len(full) > 8000
    assert r["diff"] == full[:8000]
    assert len(r["diff"]) == 8000
    assert r["diff"].startswith("--- a/f\n+++ b/f\n")
    assert h.emit_calls[0][0]["diff"] == r["diff"]


def test_large_identical_before_after_produce_empty_diff(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    big = "same line\n" * 5000
    h = make_harness(now=[1000.0])
    r = pending_add(h, "f", big, big)
    _id = "ed_1000000_abcdef12"
    assert h._PENDING_EDITS[_id]["before"] == big
    assert h._PENDING_EDITS[_id]["after"] == big
    assert r["diff"] == "" and h.emit_calls[0][0]["diff"] == ""


def test_difflib_error_swallowed_diff_empty(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")

    def boom(*a, **kw):
        raise RuntimeError("diff boom")

    monkeypatch.setattr(difflib, "unified_diff", boom)
    h = make_harness(now=[1000.0])
    r = pending_add(h, "a.py", "x", "y")
    _id = "ed_1000000_abcdef12"
    assert r["ok"] is False and r["pending"] == "edit" and r["id"] == _id
    assert r["diff"] == ""
    assert h._PENDING_EDITS[_id]["before"] == "x"
    assert h._PENDING_EDITS[_id]["after"] == "y"
    assert h.emit_calls[0][0]["diff"] == ""
    assert len(h.push_calls) == 1


# ---------------------------------------------------------------- label variants


@pytest.mark.parametrize("call_kwargs,expected", [
    ({}, "edit"),
    ({"label": "edit"}, "edit"),
    ({"label": ""}, ""),
    ({"label": "fs_write"}, "fs_write"),
    ({"label": None}, "None"),
    ({"label": 123}, "123"),
    ({"label": ["a", "b"]}, "['a', 'b']"),
    ({"label": "ć" * 100}, "ć" * 80),
    ({"label": "x" * 80}, "x" * 80),
    ({"label": "x" * 81}, "x" * 80),
])
def test_label_variants_and_80_char_limit(monkeypatch, call_kwargs, expected):
    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(now=[1000.0])
    r = pending_add(h, "f.py", "a", "b", **call_kwargs)
    _id = "ed_1000000_abcdef12"
    assert h._PENDING_EDITS[_id]["label"] == expected
    assert len(h._PENDING_EDITS[_id]["label"]) <= 80
    # label does not change result shape/diff/id
    assert r["id"] == _id and r["diff"] == expected_diff("a", "b", "f.py")


# ---------------------------------------------------------------- sid variants


@pytest.mark.parametrize("sid,expected", [
    ("S1", "S1"),
    ("", ""),
    (None, ""),
    (0, ""),
    (False, ""),
    (123, "123"),
    (True, "True"),
    ("ć-😀", "ć-😀"),
])
def test_sid_variants(monkeypatch, sid, expected):
    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(sid=sid, now=[1000.0])
    r = pending_add(h, "f.py", "a", "b")
    _id = "ed_1000000_abcdef12"
    assert h._PENDING_EDITS[_id]["sid"] == expected
    assert h.emit_calls == [({
        "type": "edit_pending", "id": _id, "path": "f.py",
        "diff": expected_diff("a", "b", "f.py"), "sid": expected,
    }, False)]
    assert h.push_calls[0][1] == {
        "tag": "appr-" + _id,
        "url": "/ui?sid=" + expected,
    }
    assert h._CUR_SID_V.get_calls == 3
    assert "sid" not in r


# ---------------------------------------------------------------- id generation


def test_id_uses_millisecond_timestamp_and_first_8_uuid_hex(monkeypatch):
    calls = set_uuid(monkeypatch, "0123456789abcdef")
    h = make_harness(now=[1700000000.1239, 5.0])
    r = pending_add(h, "f.py", "a", "b")
    assert r["id"] == "ed_1700000000123_01234567"
    assert calls == ["0123456789abcdef"]
    assert h._PENDING_EDITS[r["id"]]["ts"] == 5.0


def test_id_real_uuid_format_and_uniqueness(monkeypatch):
    h = make_harness(now=[1700000000.9999, 1.0, 1700000000.9999, 1.0])
    r1 = pending_add(h, "f1.py", "a", "b")
    r2 = pending_add(h, "f2.py", "a", "b")
    assert re.match(r"^ed_1700000000999_[0-9a-f]{8}$", r1["id"])
    assert re.match(r"^ed_1700000000999_[0-9a-f]{8}$", r2["id"])
    assert r1["id"] != r2["id"]
    assert len(h._PENDING_EDITS) == 2


def test_id_zero_time(monkeypatch):
    set_uuid(monkeypatch, "deadbeefcafebabe")
    h = make_harness(now=[0.0, 0.0])
    r = pending_add(h, "f.py", "a", "b")
    assert r["id"] == "ed_0_deadbeef"
    assert h._PENDING_EDITS[r["id"]]["ts"] == 0.0


def test_time_called_twice_and_ts_is_second_value(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(now=[1000.0, 2000.25])
    r = pending_add(h, "f.py", "a", "b")
    assert r["id"] == "ed_1000000_abcdef12"
    assert h._PENDING_EDITS[r["id"]]["ts"] == 2000.25
    assert h.time.calls == 2


# ---------------------------------------------------------------- duplicates


def test_duplicate_same_sid_and_path_reuses_id_and_updates_entry(monkeypatch):
    calls = set_uuid(monkeypatch, "11111111aaaa", "22222222bbbb")
    events = []
    h = make_harness(sid="S1", events=events,
                     now=[1000.0, 1000.0, 2000.5, 3000.0])

    r1 = pending_add(h, "f.py", "a", "b")
    assert r1["id"] == "ed_1000000_11111111"
    assert h._PENDING_EDITS["ed_1000000_11111111"]["ts"] == 1000.0
    events.clear()
    emit_before = len(h.emit_calls)
    push_before = len(h.push_calls)

    r2 = pending_add(h, "f.py", "c", "d", label="second")

    # uuid generated before lookup even though the existing id is reused
    assert calls == ["11111111aaaa", "22222222bbbb"]
    assert r2["id"] == "ed_1000000_11111111"
    assert r2["hint"] == (
        "The edit was NOT saved. Awaiting approval: POST /approve_edit with id="
        "ed_1000000_11111111 and allow=true"
    )
    assert r2["diff"] == expected_diff("c", "d", "f.py")
    assert list(h._PENDING_EDITS) == ["ed_1000000_11111111"]
    e = h._PENDING_EDITS["ed_1000000_11111111"]
    assert e == {
        "kind": "edit", "path": "f.py", "target": "f.py",
        "before": "c", "after": "d", "ts": 3000.0,
        "label": "second", "sid": "S1",
    }
    assert h.time.calls == 4
    assert h._CUR_SID_V.get_calls == 6
    assert h.emit_calls[emit_before] == ({
        "type": "edit_pending", "id": "ed_1000000_11111111",
        "path": "f.py", "diff": r2["diff"], "sid": "S1",
    }, False)
    assert h.push_calls[push_before] == ((
        "GAMACODE needs your input", "f.py",
    ), {"tag": "appr-ed_1000000_11111111", "url": "/ui?sid=S1"}, False)
    # update path does not assign a new key
    assert events == ["lock_enter", "lock_exit", "emit", "push"]


def test_duplicate_update_happens_under_lock_and_preserves_extra_and_sid(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    events = []
    lock = FakeLock(events)
    entries = RecordingDict(lock, events)
    entries["old-id"] = LockCheckDict(lock, events, {
        "kind": "legacy", "path": "other.py", "target": "f.py",
        "before": "old-b", "after": "old-a", "ts": 1.0,
        "label": "old-label", "sid": "S1", "extra": "keep",
    })
    events.clear()
    h = make_harness(sid="S1", entries=entries, events=events, lock=lock,
                     now=[1000.0, 5000.0])

    r = pending_add(h, "f.py", None, "new", label="new-label")

    assert r["id"] == "old-id"
    e = entries["old-id"]
    assert e == {
        "kind": "edit", "path": "f.py", "target": "f.py",
        "before": "", "after": "new", "ts": 5000.0,
        "label": "new-label", "sid": "S1", "extra": "keep",
    }
    assert events == ["lock_enter", ("update", True), "lock_exit", "emit", "push"]
    assert h.emit_calls[0][1] is False
    assert h.push_calls[0][2] is False
    assert h.time.calls == 2


@pytest.mark.parametrize("existing,new_sid,expect_reuse", [
    ({"target": "f.py", "path": "z.py", "sid": "S1", "ts": 1.0}, "S1", True),
    ({"target": "z.py", "path": "f.py", "sid": "S1", "ts": 1.0}, "S1", True),
    ({"target": "f.py", "path": "f.py", "sid": "S1", "ts": 1.0}, "S1", True),
    ({"target": "f.py", "path": "f.py", "sid": "OTHER", "ts": 1.0}, "S1", False),
    ({"target": "f.py", "path": "f.py", "sid": None, "ts": 1.0}, "", False),
    ({"target": "f.py", "path": "f.py", "ts": 1.0}, "", True),
    ({"target": "f.py", "path": "f.py", "ts": 1.0}, "S1", False),
    ({"target": "f.py", "path": "f.py", "sid": "", "ts": 1.0}, "", True),
    ({"target": "f.py", "path": "f.py", "sid": "", "ts": 1.0}, "S1", False),
    ({"target": "f.py", "path": "f.py", "sid": "S1", "ts": 1.0}, "", False),
    ({"target": "other.py", "path": "other.py", "sid": "S1", "ts": 1.0}, "S1", False),
])
def test_duplicate_matching_by_target_or_path_and_sid(monkeypatch, existing, new_sid, expect_reuse):
    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(sid=new_sid, now=[1000.0, 2000.0])
    h._PENDING_EDITS["existing-id"] = dict(existing)
    r = pending_add(h, "f.py", "b", "a", label="lbl")
    expected_sid = str(new_sid or "")
    if expect_reuse:
        assert r["id"] == "existing-id"
        assert list(h._PENDING_EDITS) == ["existing-id"]
    else:
        assert r["id"] == "ed_1000000_abcdef12"
        assert set(h._PENDING_EDITS) == {"existing-id", "ed_1000000_abcdef12"}
        assert h._PENDING_EDITS["existing-id"] == existing
        assert h._PENDING_EDITS["ed_1000000_abcdef12"]["sid"] == expected_sid
    e = h._PENDING_EDITS[r["id"]]
    assert e["path"] == "f.py" and e["target"] == "f.py"
    assert e["before"] == "b" and e["after"] == "a"
    assert e["ts"] == 2000.0 and e["label"] == "lbl" and e["kind"] == "edit"
    if expect_reuse:
        # update() never rewrites sid: existing sid (or absence of the key) survives
        assert e.get("sid", "") == existing.get("sid", "")
        assert e.get("sid", "") == expected_sid


def test_duplicate_first_matching_entry_in_insertion_order_is_reused(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    entries = {
        "first-match": {"target": "f.py", "path": "z.py", "sid": "S1", "ts": 1.0,
                        "kind": "edit", "before": "", "after": "", "label": ""},
        "second-match": {"target": "f.py", "path": "f.py", "sid": "S1", "ts": 2.0,
                         "kind": "edit", "before": "", "after": "", "label": ""},
    }
    h = make_harness(sid="S1", entries=entries, now=[1000.0, 2000.0])
    r = pending_add(h, "f.py", "a", "b")
    assert r["id"] == "first-match"
    assert set(entries) == {"first-match", "second-match"}
    assert entries["first-match"]["path"] == "f.py"
    assert entries["second-match"]["ts"] == 2.0  # untouched


def test_different_path_same_sid_creates_new_entry(monkeypatch):
    set_uuid(monkeypatch, "11111111aaaa", "22222222bbbb")
    h = make_harness(sid="S1", now=[1000.0, 1000.0, 2000.0, 2000.0])
    r1 = pending_add(h, "a.py", "1", "2")
    r2 = pending_add(h, "b.py", "3", "4")
    assert r1["id"] == "ed_1000000_11111111"
    assert r2["id"] == "ed_2000000_22222222"
    assert set(h._PENDING_EDITS) == {r1["id"], r2["id"]}


# ---------------------------------------------------------------- lock behavior


def test_lock_released_and_entry_mutated_before_emit_and_push(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    events = []
    h = make_harness(events=events, now=[1000.0])
    pending_add(h, "f.py", "a", "b")
    assert h._PENDING_LOCK.enter == 1
    assert h._PENDING_LOCK.exit == 1
    assert h._PENDING_LOCK.held is False
    assert events.index("lock_exit") < events.index("emit") < events.index("push")
    assert h.emit_calls[0][1] is False
    assert h.push_calls[0][2] is False


def test_lock_enter_error_returns_err_dict_and_skips_side_effects(monkeypatch):
    calls = set_uuid(monkeypatch, "abcdef1234567890")
    events = []
    lock = FakeLock(events, enter_exc=RuntimeError("no lock"))
    entries = RecordingDict(lock, events)
    h = make_harness(entries=entries, events=events, lock=lock, now=[1000.0])
    r = pending_add(h, "f.py", "a", "b")
    assert r == {"ok": False, "err": "pending: no lock"}
    assert list(r) == ["ok", "err"]
    assert lock.enter == 1 and lock.exit == 0 and lock.held is False
    assert events == []
    assert entries == {}
    assert h.emit_calls == [] and h.push_calls == []
    assert h.time.calls == 1
    assert calls == ["abcdef1234567890"]


def test_lock_exit_error_returns_err_dict_after_mutation(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    events = []
    lock = FakeLock(events, exit_exc=RuntimeError("exit boom"))
    entries = RecordingDict(lock, events)
    h = make_harness(entries=entries, events=events, lock=lock, now=[1000.0])
    r = pending_add(h, "f.py", "a", "b")
    assert r == {"ok": False, "err": "pending: exit boom"}
    assert lock.enter == 1 and lock.exit == 1 and lock.held is False
    assert list(entries) == ["ed_1000000_abcdef12"]
    assert events == ["lock_enter", ("set", "ed_1000000_abcdef12", True), "lock_exit"]
    assert h.emit_calls == [] and h.push_calls == []


def test_dict_mutation_error_returns_err_dict_and_releases_lock(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    events = []
    lock = FakeLock(events)
    entries = RaisingDict(RuntimeError("boom"))
    h = make_harness(entries=entries, events=events, lock=lock, now=[1000.0])
    r = pending_add(h, "f.py", "a", "b")
    assert r == {"ok": False, "err": "pending: boom"}
    assert list(r) == ["ok", "err"]
    assert events == ["lock_enter", "lock_exit"]
    assert lock.held is False
    assert h.emit_calls == [] and h.push_calls == []
    assert h.time.calls == 2


def test_eviction_error_returns_err_dict_and_releases_lock(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    events = []
    lock = FakeLock(events)
    entries = RecordingDict(lock, events)
    for i in range(50):
        entries["old-%d" % i] = {"sid": "old", "path": "p%d" % i, "ts": i}
    entries["no-ts"] = {"sid": "old", "path": "p_no_ts"}
    events.clear()
    h = make_harness(sid="S1", entries=entries, events=events, lock=lock, now=[1000.0])
    r = pending_add(h, "f.py", "a", "b")
    assert r["ok"] is False
    assert r["err"].startswith("pending: ")
    assert "ts" in r["err"]
    assert set(r) == {"ok", "err"}
    assert events == ["lock_enter", ("set", "ed_1000000_abcdef12", True), "lock_exit"]
    assert lock.exit == 1 and lock.held is False
    assert "ed_1000000_abcdef12" in entries
    assert h.emit_calls == [] and h.push_calls == []


# ---------------------------------------------------------------- limits / eviction


def _prefill_entry(ts, sid="old", path=None, marker=None):
    return {
        "kind": "edit", "path": path, "target": path,
        "before": "", "after": "", "ts": ts, "label": "edit",
        "sid": sid, "marker": marker,
    }


def test_limit_50_new_insert_evicts_entry_with_lowest_ts_not_first_inserted(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    entries = {}
    for i in range(50):
        # ts strictly decreasing with insertion order: last inserted is oldest
        entries["old-%d" % i] = _prefill_entry(100 - i, path="p%d" % i, marker=i)
    h = make_harness(sid="S1", entries=entries, now=[2000.0, 2000.0])
    r = pending_add(h, "new.py", "a", "b")
    _id = "ed_2000000_abcdef12"
    assert r["id"] == _id
    assert len(entries) == 50
    assert "old-49" not in entries  # ts 51, minimum
    assert "old-0" in entries      # ts 100, first inserted but not oldest by ts
    assert entries[_id]["ts"] == 2000.0
    assert sum(1 for k in entries if k.startswith("old-")) == 49


def test_limit_over_50_existing_trims_all_oldest_to_50(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    entries = {}
    # insert order deliberately shuffled relative to ts
    order = list(range(40, 52)) + list(range(0, 40))
    for i in order:
        ts = 10 + i
        entries["k%02d" % ts] = _prefill_entry(ts, path="p%d" % i)
    h = make_harness(sid="S1", entries=entries, now=[5000.0, 5000.0])
    r = pending_add(h, "new.py", "a", "b")
    _id = "ed_5000000_abcdef12"
    assert len(entries) == 50
    assert r["id"] in entries
    for ts in (10, 11, 12):
        assert "k%02d" % ts not in entries
    assert "k13" in entries and "k61" in entries
    assert sum(1 for k in entries if k.startswith("k")) == 49


def test_new_entry_itself_evicted_if_it_has_lowest_ts(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    entries = {}
    for i in range(50):
        entries["old-%d" % i] = _prefill_entry(10 + i, path="p%d" % i, marker=i)
    # id timestamp from first time, entry ts from second time
    h = make_harness(sid="S1", entries=entries, now=[5000.0, 1.0])
    r = pending_add(h, "new.py", "a", "b")
    _id = "ed_5000000_abcdef12"
    assert r["ok"] is False and r["id"] == _id
    assert len(entries) == 50
    assert _id not in entries
    assert set(entries) == {"old-%d" % i for i in range(50)}
    assert len(h.emit_calls) == 1 and len(h.push_calls) == 1


def test_duplicate_update_at_50_does_not_evict(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    entries = {
        "existing": {
            "kind": "edit", "path": "f.py", "target": "f.py",
            "before": "x", "after": "y", "ts": 1.0, "label": "old", "sid": "S1",
        }
    }
    for i in range(1, 50):
        entries["old-%d" % i] = _prefill_entry(100 + i, path="p%d" % i)
    h = make_harness(sid="S1", entries=entries, now=[1000.0, 5000.0])
    r = pending_add(h, "f.py", "new-b", "new-a", label="new")
    assert r["id"] == "existing"
    assert len(entries) == 50
    assert set(entries) == {"existing"} | {"old-%d" % i for i in range(1, 50)}
    assert entries["existing"]["ts"] == 5000.0
    assert entries["existing"]["label"] == "new"


# ---------------------------------------------------------------- emit_event / push calls / errors


def test_emit_event_and_push_errors_are_swallowed(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(emit_exc=RuntimeError("emit boom"),
                     push_exc=RuntimeError("push boom"), now=[1000.0])
    r = pending_add(h, "a.py", "x\n", "y\n")
    assert r == {
        "ok": False,
        "pending": "edit",
        "id": "ed_1000000_abcdef12",
        "path": "a.py",
        "diff": SIMPLE_DIFF,
        "hint": "The edit was NOT saved. Awaiting approval: POST /approve_edit with id=ed_1000000_abcdef12 and allow=true",
    }
    assert len(h._PENDING_EDITS) == 1
    assert len(h.emit_calls) == 1 and len(h.push_calls) == 1
    assert h._PENDING_LOCK.held is False


def test_emit_error_does_not_skip_push(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(emit_exc=RuntimeError("emit boom"), now=[1000.0])
    r = pending_add(h, "a.py", "x", "y")
    assert r["ok"] is False and r["pending"] == "edit"
    assert len(h.emit_calls) == 1
    assert h.push_calls == [((
        "GAMACODE needs your input", "a.py",
    ), {"tag": "appr-ed_1000000_abcdef12", "url": "/ui?sid=S1"}, False)]


def test_push_error_does_not_affect_result(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(push_exc=RuntimeError("push boom"), now=[1000.0])
    r = pending_add(h, "a.py", "x", "y")
    assert r["ok"] is False and r["pending"] == "edit"
    assert r["id"] == "ed_1000000_abcdef12"
    assert len(h._PENDING_EDITS) == 1 and len(h.emit_calls) == 1
    assert len(h.push_calls) == 1


# ---------------------------------------------------------------- dependency / error paths


@pytest.mark.parametrize("attr", [
    "_CUR_SID_V", "_PENDING_EDITS", "_PENDING_LOCK",
    "_push_notify_async", "emit_event", "time",
])
def test_missing_harness_attribute_propagates_attribute_error(monkeypatch, attr):
    # Dependency extraction (lines 7-12) sits BEFORE the function's try block,
    # so a missing harness attribute raises AttributeError instead of returning
    # the {"ok": False, "err": ...} dict, and nothing is mutated or called.
    calls = set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(now=[1000.0])
    lock = h._PENDING_LOCK
    entries = h._PENDING_EDITS
    delattr(h, attr)
    with pytest.raises(AttributeError) as ei:
        pending_add(h, "f.py", "a", "b")
    assert attr in str(ei.value)
    assert entries == {}
    assert lock.enter == 0 and lock.exit == 0
    assert h.emit_calls == [] and h.push_calls == []
    assert calls == []
    if hasattr(h, "time"):
        assert h.time.calls == 0
    if hasattr(h, "_CUR_SID_V"):
        assert h._CUR_SID_V.get_calls == 0


def test_sid_get_error_returns_err_dict_before_lock(monkeypatch):
    calls = set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(now=[1000.0])
    h._CUR_SID_V = FakeSid(ValueError("sid fail"))
    r = pending_add(h, "f.py", "a", "b")
    assert r == {"ok": False, "err": "pending: sid fail"}
    assert h._PENDING_EDITS == {}
    assert h._PENDING_LOCK.enter == 0
    assert h.emit_calls == [] and h.push_calls == []
    assert h.time.calls == 1
    assert calls == ["abcdef1234567890"]


def test_sid_missing_get_returns_err_dict(monkeypatch):
    calls = set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(now=[1000.0])
    h._CUR_SID_V = types.SimpleNamespace()
    r = pending_add(h, "f.py", "a", "b")
    assert set(r) == {"ok", "err"}
    assert r["ok"] is False
    assert r["err"].startswith("pending: ")
    assert "get" in r["err"]
    assert h._PENDING_EDITS == {}
    assert h._PENDING_LOCK.enter == 0
    assert h.emit_calls == [] and h.push_calls == []
    assert calls == ["abcdef1234567890"]


def test_path_str_error_returns_err_dict(monkeypatch):
    class BadPath:
        def __str__(self):
            raise RuntimeError("bad path")

    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(now=[1000.0])
    r = pending_add(h, BadPath(), "a", "b")
    assert r == {"ok": False, "err": "pending: bad path"}
    assert h._PENDING_EDITS == {}
    assert h._PENDING_LOCK.enter == 0
    assert h.emit_calls == [] and h.push_calls == []


def test_error_message_truncated_to_150_chars(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(entries=RaisingDict(RuntimeError("x" * 300)), now=[1000.0])
    r = pending_add(h, "f.py", "a", "b")
    assert r == {"ok": False, "err": "pending: " + "x" * 150}
    assert len(r["err"]) == len("pending: ") + 150


def test_emit_and_push_errors_keep_pending_result_not_err(monkeypatch):
    # Both errors are swallowed individually; outer result is the pending dict, not err.
    set_uuid(monkeypatch, "abcdef1234567890")
    h = make_harness(emit_exc=ValueError("e"), push_exc=ValueError("p"), now=[1000.0])
    r = pending_add(h, "f.py", "a", "b")
    assert r["pending"] == "edit" and "err" not in r


# ---------------------------------------------------------------- harness wrapper


def _load_wrapper(core):
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    assert "from gama_pending_add import pending_add as _pending_add_core" in src
    m = re.search(r"^def _pending_add\(.*?(?=^\S)", src, re.S | re.M)
    assert m, "wrapper not found"
    ns = {
        "sys": sys,
        "__name__": "fake_pending_harness_mod",
        "_pending_add_core": core,
    }
    fake = types.ModuleType("fake_pending_harness_mod")
    sys.modules["fake_pending_harness_mod"] = fake
    try:
        exec(m.group(0), ns)
    except BaseException:
        sys.modules.pop("fake_pending_harness_mod", None)
        raise
    return ns["_pending_add"], fake


def test_wrapper_default_label_edit_and_positional_forwarding():
    seen = []
    sentinel = {"ok": True, "sentinel": 1}

    def core(h, *a, **kw):
        seen.append((h, a, kw))
        return sentinel

    w, fake = _load_wrapper(core)
    try:
        assert w("a.py", "before", "after") is sentinel
        h, a, kw = seen[0]
        assert h is fake
        assert a == ("a.py", "before", "after")
        assert kw == {"label": "edit"}

        assert w("b.py", None, "") is sentinel
        h, a, kw = seen[1]
        assert h is fake
        assert a == ("b.py", None, "")
        assert kw == {"label": "edit"}
    finally:
        sys.modules.pop("fake_pending_harness_mod", None)


def test_wrapper_explicit_label_positional_and_keyword_forwarding():
    seen = []
    sentinel = {"result": "x"}

    def core(h, *a, **kw):
        seen.append((h, a, kw))
        return sentinel

    w, fake = _load_wrapper(core)
    try:
        assert w("a.py", "b", "c", "fs_write") is sentinel
        assert w("a.py", "b", "c", label="fs_edit") is sentinel
        assert w(path="p.py", before="x", after="y", label="kw") is sentinel
    finally:
        sys.modules.pop("fake_pending_harness_mod", None)

    assert seen[0] == (fake, ("a.py", "b", "c"), {"label": "fs_write"})
    assert seen[1] == (fake, ("a.py", "b", "c"), {"label": "fs_edit"})
    assert seen[2] == (fake, ("p.py", "x", "y"), {"label": "kw"})


def test_wrapper_returns_none_and_propagates_core_exception():
    def core_none(h, *a, **kw):
        return None

    w, _ = _load_wrapper(core_none)
    try:
        assert w("a.py", "b", "c") is None
    finally:
        sys.modules.pop("fake_pending_harness_mod", None)

    def core_boom(h, *a, **kw):
        raise RuntimeError("core boom")

    w, _ = _load_wrapper(core_boom)
    try:
        with pytest.raises(RuntimeError, match="core boom"):
            w("a.py", "b", "c")
    finally:
        sys.modules.pop("fake_pending_harness_mod", None)


def test_wrapper_rejects_unexpected_or_missing_arguments():
    seen = []

    def core(h, *a, **kw):
        seen.append((a, kw))
        return "R"

    w, _ = _load_wrapper(core)
    try:
        with pytest.raises(TypeError):
            w("a.py", "b", "c", extra=1)
        with pytest.raises(TypeError):
            w("a.py", "b")
    finally:
        sys.modules.pop("fake_pending_harness_mod", None)
    assert seen == []


def test_wrapper_end_to_end_with_real_core_and_fake_harness_module(monkeypatch):
    set_uuid(monkeypatch, "abcdef1234567890", "abcdef1234567890")
    h = make_harness(sid="S9", now=[1000.0, 2000.0, 3000.0, 4000.0])
    w, fake = _load_wrapper(pending_add)
    for k, v in vars(h).items():
        setattr(fake, k, v)
    try:
        r1 = w("f.py", "a", "b")
        r2 = w("g.py", "x", "y", label="fs_write")
    finally:
        sys.modules.pop("fake_pending_harness_mod", None)

    assert r1["pending"] == "edit" and r1["id"] == "ed_1000000_abcdef12"
    assert r1["hint"].endswith("id=ed_1000000_abcdef12 and allow=true")
    assert r2["pending"] == "edit" and r2["id"] == "ed_3000000_abcdef12"
    assert fake._PENDING_EDITS["ed_1000000_abcdef12"] == {
        "kind": "edit", "path": "f.py", "target": "f.py",
        "before": "a", "after": "b", "ts": 2000.0,
        "label": "edit", "sid": "S9",
    }
    assert fake._PENDING_EDITS["ed_3000000_abcdef12"] == {
        "kind": "edit", "path": "g.py", "target": "g.py",
        "before": "x", "after": "y", "ts": 4000.0,
        "label": "fs_write", "sid": "S9",
    }
    assert h.time.calls == 4
    assert h._CUR_SID_V.get_calls == 6
    assert len(fake.emit_calls) == 2 and len(fake.push_calls) == 2
    assert fake.push_calls[0][1]["tag"] == "appr-ed_1000000_abcdef12"
    assert fake.push_calls[1][1]["tag"] == "appr-ed_3000000_abcdef12"
    assert fake.push_calls[1][1]["url"] == "/ui?sid=S9"
