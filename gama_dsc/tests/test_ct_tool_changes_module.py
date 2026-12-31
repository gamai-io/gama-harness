# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_ct_tool_changes (offline, fake harness)."""
import os
import time as _time
import types

import pytest

import gama_harness as g
import gama_ct_tool_changes as m


class FakeHarness:
    def __init__(self, tmp_path, index=None, manifests=None, sid="S1", owners=None):
        self.calls = []
        self.index = list(index or [])
        self.manifests = dict(manifests or {})
        self.cur_sid = sid
        self.owners = owners or {}
        self.restore_result = {"ok": True, "files": []}
        self.written = []
        self.put = []
        self.safe_map = {}
        self.os = os
        self.time = types.SimpleNamespace(time=lambda: 123.5)
        self.copied = []
        self.hashes = {}
        self.tmp = tmp_path
        h = self
        self._ct_shutil = types.SimpleNamespace(copyfile=lambda a, b: (h.copied.append((a, b)), open(b, "wb").write(open(a, "rb").read())))

    def _ct_get(self, cid):
        self.calls.append(("get", cid))
        return {"ok": True, "got": cid}

    def _ct_index_load(self):
        self.calls.append(("index_load",))
        return list(self.index)

    def _ct_index_put(self, man):
        self.calls.append(("index_put", man.get("id")))
        self.put.append(dict(man))

    def _ct_list(self, limit):
        self.calls.append(("list", limit))
        return {"ok": True, "items": [], "limit": limit}

    def _ct_owner_for(self, sid):
        self.calls.append(("owner_for", sid))
        return self.owners.get(sid, "")

    def _ct_read_manifest(self, cid):
        self.calls.append(("read_manifest", cid))
        return self.manifests.get(cid)

    def _ct_restore(self, files):
        self.calls.append(("restore", files))
        return dict(self.restore_result)

    def _ct_safe_path(self, p):
        return self.safe_map.get(p, p)

    def _ct_write_manifest(self, cid, man):
        self.calls.append(("write_manifest", cid))
        self.written.append((cid, dict(man)))

    def _cur_sid_now(self):
        return self.cur_sid

    def _sha256_file(self, p):
        return self.hashes.get(p, "x")


def run(h, args):
    return m.ct_tool_changes(h, args)


@pytest.fixture
def h(tmp_path):
    return FakeHarness(tmp_path)


# ---- args / op dispatch
@pytest.mark.parametrize("args", [None, {}, {"op": ""}, {"op": None}, {"op": "  LIST "}])
def test_list_default(h, args):
    assert run(h, args) == {"ok": True, "items": [], "limit": 10}
    assert ("list", 10) in h.calls


def test_list_limit(h):
    assert run(h, {"limit": "3"})["limit"] == 3
    assert run(h, {"limit": 0})["limit"] == 10


def test_list_bad_limit_error(h):
    r = run(h, {"limit": "abc"})
    assert r["ok"] is False and r["err"].startswith("changes: ")


def test_string_args_error(h):
    r = run(h, "undo")
    assert r["ok"] is False and r["err"].startswith("changes: ")


def test_unknown_op(h):
    assert run(h, {"op": "zap"}) == {"ok": False, "err": "op must be list|get|undo|redo"}


def test_get(h):
    assert run(h, {"op": "get", "id": "c1"}) == {"ok": True, "got": "c1"}
    assert run(h, {"op": "get"}) == {"ok": True, "got": ""}


def test_error_truncated(h):
    def boom(limit):
        raise RuntimeError("x" * 500)
    h._ct_list = boom
    r = run(h, {})
    assert r["ok"] is False and r["err"] == "changes: " + "x" * 200


# ---- undo
def test_undo_no_candidates_empty_index(h):
    assert run(h, {"op": "undo"}) == {"ok": False, "err": "no changes in this session"}


def test_undo_picks_latest_for_sid_with_status(tmp_path):
    idx = [
        {"id": "a", "sid": "S1", "ts": 1, "status": "applied"},
        {"id": "b", "sid": "S1", "ts": 5, "status": "undone"},
        {"id": "c", "sid": "S2", "ts": 9, "status": "applied"},
        {"id": "d", "sid": "S1", "ts": 3, "status": "pending"},
    ]
    h = FakeHarness(tmp_path, index=idx, manifests={"d": {"id": "d", "sid": "S1", "files": []}})
    r = run(h, {"op": "undo"})
    assert r == {"ok": True, "files": [], "op": "undo", "id": "d"}
    assert h.written[0][0] == "d"
    assert h.written[0][1]["status"] == "undone" and h.written[0][1]["undone_ts"] == 123.5
    assert h.put[0]["id"] == "d"


def test_undo_explicit_sid_arg_overrides_current(tmp_path):
    idx = [{"id": "a", "sid": "S9", "ts": 1, "status": "ok"}]
    h = FakeHarness(tmp_path, index=idx, manifests={"a": {"id": "a", "sid": "S9", "files": []}})
    assert run(h, {"op": "undo", "sid": "S9"})["id"] == "a"


def test_undo_no_sid_accepts_any(tmp_path):
    idx = [{"id": "a", "sid": "Z", "ts": 1, "status": "done"}]
    h = FakeHarness(tmp_path, index=idx, sid="", manifests={"a": {"id": "a", "files": []}})
    assert run(h, {"op": "undo"})["id"] == "a"


def test_undo_manifest_missing(h):
    assert run(h, {"op": "undo", "id": "zz"}) == {"ok": False, "err": "change does not exist", "id": "zz"}


def test_undo_other_session_manifest_sid(tmp_path):
    h = FakeHarness(tmp_path, manifests={"c": {"sid": "OTHER", "files": []}})
    r = run(h, {"op": "undo", "id": "c"})
    assert r == {"ok": False, "err": "change pripada drugoj sesiji", "id": "c"}
    assert not h.written


def test_undo_other_owner(tmp_path):
    h = FakeHarness(tmp_path, manifests={"c": {"owner": "bob", "sid": "S1", "files": []}}, owners={"S1": "alice"})
    r = run(h, {"op": "undo", "id": "c"})
    assert r["err"] == "change pripada drugoj sesiji"
    assert ("owner_for", "S1") in h.calls


def test_undo_same_owner_ok(tmp_path):
    h = FakeHarness(tmp_path, manifests={"c": {"owner": "alice", "files": [{"path": "p"}]}}, owners={"S1": "alice"})
    r = run(h, {"op": "undo", "id": "c"})
    assert r["ok"] is True
    assert ("restore", [{"path": "p"}]) in h.calls


def test_undo_restore_failure_no_write(tmp_path):
    h = FakeHarness(tmp_path, manifests={"c": {"files": []}})
    h.restore_result = {"ok": False, "err": "bad"}
    r = run(h, {"op": "undo", "id": "c"})
    assert r == {"ok": False, "err": "bad", "op": "undo", "id": "c"}
    assert not h.written and not h.put


def test_undo_files_none(tmp_path):
    h = FakeHarness(tmp_path, manifests={"c": {"files": None}})
    run(h, {"op": "undo", "id": "c"})
    assert ("restore", []) in h.calls


def test_id_coerced_to_str(tmp_path):
    h = FakeHarness(tmp_path, manifests={"5": {"files": []}})
    assert run(h, {"op": "undo", "id": 5})["id"] == "5"


# ---- redo
def test_redo_candidates_only_undone(tmp_path):
    idx = [
        {"id": "a", "sid": "S1", "ts": 1, "status": "applied"},
        {"id": "b", "sid": "S1", "ts": 2, "status": "undone"},
    ]
    h = FakeHarness(tmp_path, index=idx, manifests={"b": {"id": "b", "sid": "S1", "files": []}})
    r = run(h, {"op": "redo"})
    assert r == {"ok": True, "op": "redo", "id": "b", "files": []}
    assert h.written[0][1]["status"] == "redone" and h.written[0][1]["redone_ts"] == 123.5
    assert h.put[0]["id"] == "b"


def test_redo_no_candidates(tmp_path):
    h = FakeHarness(tmp_path, index=[{"id": "a", "sid": "S1", "status": "applied"}])
    assert run(h, {"op": "redo"})["err"] == "no changes in this session"


def test_redo_copies_after_file(tmp_path):
    after = tmp_path / "after.txt"
    after.write_text("new")
    tgt = tmp_path / "t.txt"
    man = {"files": [{"path": str(tgt), "after_path": str(after)}]}
    h = FakeHarness(tmp_path, manifests={"c": man})
    r = run(h, {"op": "redo", "id": "c"})
    assert r["files"] == [str(tgt)] and tgt.read_text() == "new"
    assert h.copied == [(str(after), str(tgt))]


def test_redo_conflict(tmp_path):
    after = tmp_path / "after.txt"
    after.write_text("new")
    tgt = tmp_path / "t.txt"
    tgt.write_text("cur")
    man = {"files": [{"path": str(tgt), "after_path": str(after), "existed": True, "before_sha": "AAA"}]}
    h = FakeHarness(tmp_path, manifests={"c": man})
    h.hashes[str(tgt)] = "BBB"
    r = run(h, {"op": "redo", "id": "c"})
    assert r == {"ok": False, "conflict": True, "path": str(tgt), "err": "file changed after undo"}
    assert not h.written and tgt.read_text() == "cur"


def test_redo_no_conflict_when_sha_matches(tmp_path):
    after = tmp_path / "after.txt"
    after.write_text("new")
    tgt = tmp_path / "t.txt"
    tgt.write_text("cur")
    man = {"files": [{"path": str(tgt), "after_path": str(after), "existed": True, "before_sha": "AAA"}]}
    h = FakeHarness(tmp_path, manifests={"c": man})
    h.hashes[str(tgt)] = "AAA"
    assert run(h, {"op": "redo", "id": "c"})["files"] == [str(tgt)]
    assert tgt.read_text() == "new"


def test_redo_removes_file_when_no_after(tmp_path):
    tgt = tmp_path / "t.txt"
    tgt.write_text("cur")
    h = FakeHarness(tmp_path, manifests={"c": {"files": [{"path": str(tgt)}]}})
    r = run(h, {"op": "redo", "id": "c"})
    assert r["files"] == [str(tgt)] and not tgt.exists()


def test_redo_missing_target_no_after_skips(tmp_path):
    tgt = tmp_path / "gone.txt"
    h = FakeHarness(tmp_path, manifests={"c": {"files": [{"path": str(tgt), "after_path": str(tmp_path / "nope")}]}})
    assert run(h, {"op": "redo", "id": "c"})["files"] == []


def test_redo_remove_error_swallowed(tmp_path, monkeypatch):
    tgt = tmp_path / "t.txt"
    tgt.write_text("x")
    h = FakeHarness(tmp_path, manifests={"c": {"files": [{"path": str(tgt)}]}})

    def bad(p):
        raise OSError("no")
    h.os = types.SimpleNamespace(path=os.path, remove=bad)
    r = run(h, {"op": "redo", "id": "c"})
    assert r["ok"] is True and r["files"] == []


def test_redo_unsafe_path_skipped(tmp_path):
    h = FakeHarness(tmp_path, manifests={"c": {"files": [{"path": "bad"}, {"path": None}]}})
    h.safe_map = {"bad": None, None: ""}
    assert run(h, {"op": "redo", "id": "c"})["files"] == []
    assert h.written[0][1]["status"] == "redone"


def test_redo_other_session(tmp_path):
    h = FakeHarness(tmp_path, manifests={"c": {"sid": "Q", "files": []}})
    assert run(h, {"op": "redo", "id": "c"})["err"] == "change pripada drugoj sesiji"


def test_redo_copy_error_returns_changes_err(tmp_path):
    after = tmp_path / "a"
    after.write_text("1")
    h = FakeHarness(tmp_path, manifests={"c": {"files": [{"path": str(tmp_path / "t"), "after_path": str(after)}]}})

    def bad(a, b):
        raise OSError("disk")
    h._ct_shutil = types.SimpleNamespace(copyfile=bad)
    assert run(h, {"op": "redo", "id": "c"}) == {"ok": False, "err": "changes: disk"}


def test_index_sort_missing_ts(tmp_path):
    idx = [{"id": "a", "sid": "S1", "status": "applied"}, {"id": "b", "sid": "S1", "ts": None, "status": "applied"}]
    h = FakeHarness(tmp_path, index=idx, manifests={"a": {"files": []}, "b": {"files": []}})
    assert run(h, {"op": "undo"})["id"] == "a"


def test_index_bad_ts_error(tmp_path):
    h = FakeHarness(tmp_path, index=[{"id": "a", "ts": "zz"}])
    assert run(h, {"op": "undo"})["err"].startswith("changes: ")


# ---- wrapper
def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen.update(h=harness, a=args)
        return {"ok": "fwd"}
    monkeypatch.setattr(g, "_ct_tool_changes_core", fake)
    assert g._ct_tool_changes({"op": "list"}) == {"ok": "fwd"}
    assert seen["a"] == {"op": "list"}
    assert seen["h"] is g


def test_wrapper_is_module_function():
    assert g._ct_tool_changes_core is m.ct_tool_changes
