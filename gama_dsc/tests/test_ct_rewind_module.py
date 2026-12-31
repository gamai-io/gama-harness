"""Offline characterization tests for gama_ct_rewind and its harness wrapper."""
import json
import os
import re
import threading
import types

import pytest

import gama_ct_rewind as m
import gama_harness as g

RID = "rw_20240101_120000_deadbeef"
RE = re.compile(r'^rw_\d{8}_\d{6}_[0-9a-f]{8}$')


class _Lock:
    def __init__(self):
        self.depth = 0
        self.enters = 0

    def __enter__(self):
        self.depth += 1
        self.enters += 1
        return self

    def __exit__(self, *a):
        self.depth -= 1
        return False


class _Time:
    def __init__(self, t=1000.5):
        self.t = t

    def time(self):
        return self.t


def _ns(tmp_path, *, index=(), restore=None, manifests=None, lock=None, t=1000.5):
    lock = lock or _Lock()
    log = types.SimpleNamespace(restore=[], writes=[], puts=[], reads=[], lock_depths=[], loads=0)
    manifests = {} if manifests is None else manifests
    restore = restore if restore is not None else {"ok": True, "restored": ["a"], "removed": ["b"]}

    def index_load():
        log.loads += 1
        log.lock_depths.append(("load", getattr(lock, "depth", 0)))
        return list(index)

    def do_restore(targets):
        log.restore.append(targets)
        if isinstance(restore, BaseException):
            raise restore
        return restore

    def read_manifest(i):
        log.reads.append(i)
        log.lock_depths.append(("read", getattr(lock, "depth", 0)))
        return manifests.get(i)

    def write_manifest(i, mm):
        log.writes.append((i, dict(mm)))
        log.lock_depths.append(("write", getattr(lock, "depth", 0)))

    def put(mm):
        log.puts.append(dict(mm))
        log.lock_depths.append(("put", getattr(lock, "depth", 0)))

    ns = types.SimpleNamespace(
        _CHANGES_LOCK=lock, _CT_RW_RE=RE, _ct_base=lambda: str(tmp_path),
        _ct_index_load=index_load, _ct_index_put=put, _ct_read_manifest=read_manifest,
        _ct_restore=do_restore, _ct_write_manifest=write_manifest,
        json=json, os=os, time=_Time(t))
    ns.log = log
    ns.lock = lock
    return ns


def _entry(i, ts, files, rid=RID):
    return {"id": i, "request_id": rid, "ts": ts, "files": files}


# ---- rid validation ----

@pytest.mark.parametrize("rid,echo", [
    (None, ""), ("", ""), (0, ""), (123, "123"), ("héllo✓", "héllo✓"),
    ("rw_bad", "rw_bad"), ("RW_20240101_120000_deadbeef", "RW_20240101_120000_deadbeef"),
    (RID + "\n", None), (" " + RID, " " + RID), ("rw_20240101_120000_DEADBEEF", "rw_20240101_120000_DEADBEEF"),
    ("../" + RID, "../" + RID),
])
def test_invalid_rid_shapes(tmp_path, rid, echo):
    ns = _ns(tmp_path)
    r = m.ct_rewind(ns, rid)
    if echo is None:
        # '$' matches before trailing newline: considered valid by regex, then no changes
        assert r["ok"] is False and r["err"] == "no changes for that checkpoint"
        return
    assert r == {"ok": False, "err": "neispravan checkpoint id", "id": echo}
    assert ns.log.loads == 0 and ns.lock.enters == 0 and ns.log.restore == []


def test_invalid_rid_truncated_to_64(tmp_path):
    r = m.ct_rewind(_ns(tmp_path), "x" * 200)
    assert r["id"] == "x" * 64


def test_regex_prefix_path_traversal_rejected(tmp_path):
    for bad in ("rw_20240101_120000_deadbeef/../x", "rw_20240101_120000_deadbeef.json", "a/rw_20240101_120000_deadbeef"):
        assert m.ct_rewind(_ns(tmp_path), bad)["err"] == "neispravan checkpoint id"


# ---- index lookup ----

def test_no_changes_for_checkpoint(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [], rid="rw_20240101_120000_00000000"), {"id": "x"}])
    r = m.ct_rewind(ns, RID)
    assert r == {"ok": False, "err": "no changes for that checkpoint", "id": RID, "changes": 0}
    assert ns.log.restore == []
    assert ns.log.lock_depths == [("load", 1)]
    assert ns.lock.depth == 0


def test_index_loaded_under_lock_and_filtered(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [{"path": "/p"}]), _entry("c2", 2, [], rid="other"),
                              {"id": "c3", "request_id": None, "files": [{"path": "/q"}]}])
    r = m.ct_rewind(ns, RID)
    assert r["changes"] == 1 and r["files"] == 1
    assert ns.log.lock_depths[0] == ("load", 1)


def test_items_sorted_by_ts_and_missing_ts_zero(tmp_path):
    idx = [_entry("c2", 5, [{"path": "/a", "after_sha": "A2"}]),
           _entry("c0", None, [{"path": "/a", "existed": True, "before_sha": "B", "before_path": "/bp", "after_sha": "A0"}]),
           _entry("c1", "3", [{"path": "/a", "after_sha": "A1"}])]
    ns = _ns(tmp_path, index=idx)
    r = m.ct_rewind(ns, RID)
    t = ns.log.restore[0]
    assert t == [{"path": "/a", "existed": True, "before_sha": "B", "before_path": "/bp", "after_sha": "A2"}]
    assert r["changes"] == 3 and r["files"] == 1


def test_target_building_first_wins_order_and_skips(tmp_path):
    idx = [_entry("c1", 1, [{"path": "/b", "existed": 1, "before_sha": "s"}, None, {"path": ""}, {"nopath": 1},
                            {"path": "/a", "after_sha": "x"}]),
           _entry("c2", 2, [{"path": "/b", "existed": False, "before_sha": "other", "after_sha": "new"}]),
           _entry("c3", 3, None)]
    ns = _ns(tmp_path, index=idx)
    r = m.ct_rewind(ns, RID)
    t = ns.log.restore[0]
    assert [x["path"] for x in t] == ["/b", "/a"]
    assert t[0] == {"path": "/b", "existed": True, "before_sha": "s", "before_path": None, "after_sha": "new"}
    assert t[1]["existed"] is False and t[1]["after_sha"] == "x"
    assert r["changes"] == 3 and r["files"] == 2


# ---- restore outcomes ----

def test_conflict_result_and_no_manifest_updates(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [{"path": "/a"}])],
             restore={"ok": False, "restored": ["r"], "removed": None, "conflicts": [{"path": "/a"}]})
    r = m.ct_rewind(ns, RID)
    assert r == {"ok": False, "conflict": True, "id": RID, "changes": 1, "files": 1, "restored": ["r"],
                 "removed": [], "conflicts": [{"path": "/a"}],
                 "err": "conflict: some file changed after request (nothing was changed)"}
    assert ns.log.reads == [] and ns.log.writes == [] and ns.log.puts == []


def test_conflict_with_empty_restore_result(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [])], restore={})
    r = m.ct_rewind(ns, RID)
    assert r["conflict"] is True and r["files"] == 0
    assert r["restored"] == [] and r["removed"] == [] and r["conflicts"] == []


def test_restore_exception_propagates(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [{"path": "/a"}])], restore=RuntimeError("boom"))
    with pytest.raises(RuntimeError, match="boom"):
        m.ct_rewind(ns, RID)
    assert ns.lock.depth == 0
    assert ns.log.writes == []


def test_index_load_exception_releases_lock(tmp_path):
    ns = _ns(tmp_path)

    def bad():
        raise OSError("idx")
    ns._ct_index_load = bad
    with pytest.raises(OSError):
        m.ct_rewind(ns, RID)
    assert ns.lock.depth == 0


def test_success_result_shape(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [{"path": "/a"}])],
             restore={"ok": True, "restored": ["/a"], "removed": ["/z"]})
    r = m.ct_rewind(ns, RID)
    assert r == {"ok": True, "id": RID, "changes": 1, "files": 1, "restored": ["/a"],
                 "removed": ["/z"], "conflict": False}


def test_success_restore_missing_keys_gives_none(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [])], restore={"ok": True})
    r = m.ct_rewind(ns, RID)
    assert r["restored"] is None and r["removed"] is None and r["files"] == 0


# ---- manifests / timing / lock ----

def test_manifest_updates_under_lock_with_time(tmp_path):
    man = {"c1": {"id": "c1", "status": "active"}, "c2": {"id": "c2", "status": "active"}}
    ns = _ns(tmp_path, index=[_entry("c1", 1, [{"path": "/a"}]), _entry("c2", 2, [{"path": "/b"}]),
                              _entry(None, 3, [])],
             manifests=man, t=4242.25)
    m.ct_rewind(ns, RID)
    assert ns.log.reads == ["c1", "c2", None]
    assert [w[0] for w in ns.log.writes] == ["c1", "c2"]
    for _, mm in ns.log.writes:
        assert mm["status"] == "rewound" and mm["rewound_ts"] == 4242.25
    assert [p["id"] for p in ns.log.puts] == ["c1", "c2"]
    assert all(d == 1 for k, d in ns.log.lock_depths if k in ("read", "write", "put"))
    assert ns.lock.enters == 2 and ns.lock.depth == 0


def test_missing_manifest_skipped(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [])], manifests={})
    r = m.ct_rewind(ns, RID)
    assert r["ok"] is True and ns.log.writes == [] and ns.log.puts == []


def test_manifest_write_error_propagates(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [])], manifests={"c1": {"id": "c1"}})

    def bad(i, mm):
        raise OSError("disk")
    ns._ct_write_manifest = bad
    with pytest.raises(OSError):
        m.ct_rewind(ns, RID)
    assert ns.lock.depth == 0


def test_real_lock_not_held_after(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [])], manifests={"c1": {"id": "c1"}}, lock=threading.Lock())
    assert m.ct_rewind(ns, RID)["ok"] is True
    assert ns._CHANGES_LOCK.acquire(blocking=False)
    ns._CHANGES_LOCK.release()


# ---- rewind record file ----

def _rewind_file(tmp_path, content):
    d = tmp_path / "rewind"
    d.mkdir()
    p = d / (RID + ".json")
    p.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return p


def test_rewind_file_updated(tmp_path):
    p = _rewind_file(tmp_path, {"keep": "é"})
    ns = _ns(tmp_path, index=[_entry("c1", 1, []), _entry("c2", 2, [])], t=77.5)
    m.ct_rewind(ns, RID)
    d = json.loads(p.read_text(encoding="utf-8"))
    assert d == {"keep": "é", "rewound_ts": 77.5, "changes": ["c1", "c2"]}
    assert "é" in p.read_text(encoding="utf-8")  # ensure_ascii False
    assert "\n " in p.read_text(encoding="utf-8")  # indent=1


def test_rewind_file_absent_not_created(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [])])
    assert m.ct_rewind(ns, RID)["ok"] is True
    assert not (tmp_path / "rewind").exists()


def test_rewind_file_corrupt_swallowed(tmp_path):
    p = _rewind_file(tmp_path, "{not json")
    ns = _ns(tmp_path, index=[_entry("c1", 1, [])])
    assert m.ct_rewind(ns, RID)["ok"] is True
    assert p.read_text(encoding="utf-8") == "{not json"


def test_rewind_file_non_dict_swallowed(tmp_path):
    p = _rewind_file(tmp_path, "[1]")
    ns = _ns(tmp_path, index=[_entry("c1", 1, [])])
    assert m.ct_rewind(ns, RID)["ok"] is True
    assert p.read_text(encoding="utf-8") == "[1]"


def test_ct_base_error_swallowed(tmp_path):
    ns = _ns(tmp_path, index=[_entry("c1", 1, [])])

    def bad():
        raise RuntimeError("nobase")
    ns._ct_base = bad
    assert m.ct_rewind(ns, RID)["ok"] is True


def test_conflict_does_not_touch_rewind_file(tmp_path):
    p = _rewind_file(tmp_path, {"a": 1})
    ns = _ns(tmp_path, index=[_entry("c1", 1, [])], restore={"ok": False})
    m.ct_rewind(ns, RID)
    assert json.loads(p.read_text()) == {"a": 1}


# ---- wrapper ----

def test_wrapper_forwards_harness_module(monkeypatch):
    seen = []

    def fake(h, rid):
        seen.append((h, rid))
        return {"sentinel": rid}
    monkeypatch.setattr(g, "_ct_rewind_core", fake)
    assert g._ct_rewind("abc") == {"sentinel": "abc"}
    assert seen == [(g, "abc")]


def test_wrapper_invalid_id_real_harness():
    assert g._ct_rewind(None) == {"ok": False, "err": "neispravan checkpoint id", "id": ""}
    assert g._ct_rewind("zzz")["id"] == "zzz"


def test_harness_exposes_required_deps():
    for n in ("_CHANGES_LOCK", "_CT_RW_RE", "_ct_base", "_ct_index_load", "_ct_index_put",
              "_ct_read_manifest", "_ct_restore", "_ct_write_manifest", "json", "os", "time"):
        assert hasattr(g, n), n
    assert g._CT_RW_RE.match(RID)
