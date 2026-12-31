"""Offline characterization tests for gama_pending_apply.pending_apply and harness wrapper g._pending_apply."""
import os
import sys
import threading
import types

import gama_pending_apply as pa
import gama_harness as g


def _ns(**kw):
    calls = {"sid": [], "write": [], "diff": [], "journal": [], "exec": []}
    cur = types.SimpleNamespace(v="orig")

    def set_sid(s):
        calls["sid"].append(s)
        cur.v = s

    def fs_write(p, b):
        calls["write"].append((p, b))
        with open(p, "wb") as f:
            f.write(b)

    def exec_tool(name, args):
        calls["exec"].append((name, args))
        return {"ok": True, "out": "hi", "rc": 0}

    ns = types.SimpleNamespace(
        _CUR_SID=cur,
        _PENDING_EDITS={},
        _PENDING_LOCK=threading.Lock(),
        _emit_diff_event=lambda p, b, a: calls["diff"].append((p, b, a)),
        _fs_atomic_write=fs_write,
        _journal_add=lambda p, b, a: calls["journal"].append((p, b, a)),
        _set_cur_sid=set_sid,
        exec_tool=exec_tool,
        os=os,
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    ns.calls = calls
    return ns


def _edit(tmp_path, before="old", after="new", sid="s1", exists=True):
    p = tmp_path / "sub" / "f.txt"
    if exists:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(before)
    return {"path": str(p), "before": before, "after": after, "sid": sid}


def test_missing_and_unknown_eid():
    h = _ns()
    r = pa.pending_apply(h, "nope", True)
    assert r == {"ok": False, "err": "no pending changes: nope"}
    r = pa.pending_apply(h, "x" * 200, True)
    assert r["err"] == "no pending changes: " + "x" * 80
    r = pa.pending_apply(h, None, True)
    assert r["err"] == "no pending changes: None"


def test_deny_removes_pending(tmp_path):
    h = _ns()
    it = _edit(tmp_path)
    h._PENDING_EDITS["e1"] = it
    r = pa.pending_apply(h, "e1", False)
    assert r == {"ok": True, "denied": True, "id": "e1", "path": it["path"]}
    assert "e1" not in h._PENDING_EDITS
    assert h.calls["write"] == []
    assert open(it["path"]).read() == "old"


def test_deny_without_path():
    h = _ns()
    h._PENDING_EDITS["e"] = {"kind": "cmd", "cmd": "ls"}
    assert pa.pending_apply(h, "e", False)["path"] == ""


def test_numeric_eid_stringified(tmp_path):
    h = _ns()
    h._PENDING_EDITS["7"] = _edit(tmp_path)
    r = pa.pending_apply(h, 7, True)
    assert r["ok"] and r["id"] == "7"


def test_allow_writes_and_records(tmp_path):
    h = _ns()
    it = _edit(tmp_path, after="nové")
    h._PENDING_EDITS["e1"] = it
    r = pa.pending_apply(h, "e1", True)
    assert r == {"ok": True, "id": "e1", "path": it["path"], "bytes": len("nové".encode("utf-8"))}
    assert open(it["path"], encoding="utf-8").read() == "nové"
    assert h.calls["write"] == [(it["path"], "nové".encode("utf-8"))]
    assert h.calls["diff"] == [(it["path"], "old", "nové")]
    assert h.calls["journal"] == [(it["path"], "old", "nové")]
    assert "e1" not in h._PENDING_EDITS
    # sid set from item and restored
    assert h.calls["sid"] == ["s1", "orig"]
    assert h._CUR_SID.v == "orig"


def test_new_file_creates_dirs(tmp_path):
    h = _ns()
    it = _edit(tmp_path, before="", after="x", exists=False)
    h._PENDING_EDITS["e"] = it
    r = pa.pending_apply(h, "e", True)
    assert r["ok"] and os.path.isfile(it["path"])


def test_sid_default_uses_arg_when_item_has_none(tmp_path):
    h = _ns()
    h._PENDING_EDITS["e"] = _edit(tmp_path, sid="")
    pa.pending_apply(h, "e", True, sid="argsid")
    assert h.calls["sid"] == ["argsid", "orig"]


def test_no_sid_anywhere_only_restores_prev(tmp_path):
    h = _ns()
    h._PENDING_EDITS["e"] = _edit(tmp_path, sid="")
    pa.pending_apply(h, "e", True)
    assert h.calls["sid"] == ["orig"]
    assert h._CUR_SID.v == "orig"


def test_prev_sid_none_not_restored(tmp_path):
    h = _ns(_CUR_SID=types.SimpleNamespace())
    h._PENDING_EDITS["e"] = _edit(tmp_path)
    pa.pending_apply(h, "e", True)
    assert h.calls["sid"] == ["s1"]


def test_set_sid_failure_tolerated(tmp_path):
    def boom(s):
        raise RuntimeError("x")

    h = _ns(_set_cur_sid=boom)
    h._PENDING_EDITS["e"] = _edit(tmp_path)
    assert pa.pending_apply(h, "e", True)["ok"] is True


def test_other_session_rejected_and_kept(tmp_path):
    h = _ns()
    h._PENDING_EDITS["e"] = _edit(tmp_path, sid="s1")
    r = pa.pending_apply(h, "e", True, sid="other")
    assert r == {"ok": False, "err": "ta izmjena pripada drugoj sesiji"}
    assert "e" in h._PENDING_EDITS
    assert h.calls["write"] == []


def test_same_session_and_empty_item_sid_allowed(tmp_path):
    h = _ns()
    h._PENDING_EDITS["a"] = _edit(tmp_path, sid="s1")
    assert pa.pending_apply(h, "a", True, sid="s1")["ok"]
    h._PENDING_EDITS["b"] = _edit(tmp_path, before="new", after="z", sid="")
    assert pa.pending_apply(h, "b", True, sid="whatever")["ok"]


def test_conflict_restores_pending(tmp_path):
    h = _ns()
    it = _edit(tmp_path)
    (tmp_path / "sub" / "f.txt").write_text("changed")
    h._PENDING_EDITS["e"] = it
    r = pa.pending_apply(h, "e", True)
    assert r["ok"] is False and r["code"] == 409 and r["conflict"] is True
    assert r["id"] == "e" and r["path"] == it["path"] and "CAS" in r["err"]
    assert h._PENDING_EDITS["e"] is it
    assert h.calls["write"] == [] and h.calls["sid"] == []


def test_missing_file_with_empty_before_ok(tmp_path):
    h = _ns()
    h._PENDING_EDITS["e"] = _edit(tmp_path, before="", after="a", exists=False)
    assert pa.pending_apply(h, "e", True)["ok"]


def test_missing_file_with_nonempty_before_conflicts(tmp_path):
    h = _ns()
    it = _edit(tmp_path, before="old", exists=False)
    h._PENDING_EDITS["e"] = it
    assert pa.pending_apply(h, "e", True)["code"] == 409


def test_write_failure(tmp_path):
    def bad(p, b):
        raise OSError("disk full")

    h = _ns(_fs_atomic_write=bad)
    h._PENDING_EDITS["e"] = _edit(tmp_path)
    r = pa.pending_apply(h, "e", True)
    assert r == {"ok": False, "err": "write failed: disk full"}
    assert h.calls["diff"] == [] and h.calls["journal"] == []
    assert h.calls["sid"] == ["s1", "orig"]
    assert "e" not in h._PENDING_EDITS  # popped, not restored


def test_diff_and_journal_errors_swallowed(tmp_path):
    def boom(*a):
        raise RuntimeError("x")

    h = _ns(_emit_diff_event=boom, _journal_add=boom)
    h._PENDING_EDITS["e"] = _edit(tmp_path)
    assert pa.pending_apply(h, "e", True)["ok"] is True


def test_missing_after_key_outer_error(tmp_path):
    h = _ns()
    it = _edit(tmp_path)
    del it["after"]
    h._PENDING_EDITS["e"] = it
    r = pa.pending_apply(h, "e", True)
    assert r["ok"] is False and r["err"].startswith("write failed:") or r["err"].startswith("approve:")


def test_missing_path_key_outer_error():
    h = _ns()
    h._PENDING_EDITS["e"] = {"after": "a"}
    r = pa.pending_apply(h, "e", True)
    assert r["ok"] is False and r["err"].startswith("approve:")


def test_lock_released_after_calls(tmp_path):
    h = _ns()
    h._PENDING_EDITS["e"] = _edit(tmp_path)
    pa.pending_apply(h, "e", True)
    assert h._PENDING_LOCK.acquire(blocking=False)
    h._PENDING_LOCK.release()


def test_lock_held_during_lookup_and_not_during_write(tmp_path):
    seen = {}

    class L:
        def __init__(self):
            self.depth = 0

        def __enter__(self):
            self.depth += 1

        def __exit__(self, *a):
            self.depth -= 1

    lock = L()

    def w(p, b):
        seen["depth"] = lock.depth
        open(p, "wb").write(b)

    h = _ns(_PENDING_LOCK=lock, _fs_atomic_write=w)
    h._PENDING_EDITS["e"] = _edit(tmp_path)
    assert pa.pending_apply(h, "e", True)["ok"]
    assert seen["depth"] == 0 and lock.depth == 0


def test_lock_released_on_conflict(tmp_path):
    h = _ns()
    h._PENDING_EDITS["e"] = _edit(tmp_path, before="zzz")
    pa.pending_apply(h, "e", True)
    assert h._PENDING_LOCK.acquire(blocking=False)


def test_cmd_success(tmp_path):
    h = _ns()
    h._PENDING_EDITS["c"] = {"kind": "cmd", "cmd": "echo hi", "sid": "s9"}
    r = pa.pending_apply(h, "c", True)
    assert r == {"ok": True, "id": "c", "cmd": "echo hi", "rc": 0, "out": "hi",
                 "blocked": None, "denied": None, "gated": None, "err": None}
    assert h.calls["exec"] == [("run", {"cmd": "echo hi", "timeout": 180})]
    assert h.calls["sid"] == ["s9", "orig"]
    assert "c" not in h._PENDING_EDITS
    assert h.calls["write"] == []


def test_cmd_denied_not_executed():
    h = _ns()
    h._PENDING_EDITS["c"] = {"kind": "cmd", "cmd": "rm -rf x"}
    r = pa.pending_apply(h, "c", False)
    assert r["denied"] is True and h.calls["exec"] == []


def test_cmd_result_err_appended_and_flags():
    h = _ns(exec_tool=lambda n, a: {"ok": False, "out": "o", "err": "bad", "rc": 2,
                                    "blocked": True, "denied": False, "gated": True})
    h._PENDING_EDITS["c"] = {"kind": "cmd", "cmd": "x"}
    r = pa.pending_apply(h, "c", True)
    assert r["ok"] is False and r["out"] == "o\nbad" and r["err"] == "bad"
    assert r["rc"] == 2 and r["blocked"] is True and r["gated"] is True


def test_cmd_err_only_no_newline():
    h = _ns(exec_tool=lambda n, a: {"ok": False, "err": "bad"})
    h._PENDING_EDITS["c"] = {"kind": "cmd", "cmd": "x"}
    assert pa.pending_apply(h, "c", True)["out"] == "bad"


def test_cmd_non_dict_result():
    h = _ns(exec_tool=lambda n, a: "weird" * 100)
    h._PENDING_EDITS["c"] = {"kind": "cmd", "cmd": "x"}
    r = pa.pending_apply(h, "c", True)
    assert r["ok"] is False and r["err"] == ("weird" * 100)[:200]
    assert r["out"] == ("weird" * 100)[:200]


def test_cmd_output_and_cmd_truncated():
    h = _ns(exec_tool=lambda n, a: {"ok": True, "out": "a" * 5000})
    h._PENDING_EDITS["c"] = {"kind": "cmd", "cmd": "y" * 500}
    r = pa.pending_apply(h, "c", True)
    assert len(r["out"]) == 4000 and len(r["cmd"]) == 300


def test_cmd_exec_exception_restores_sid():
    def boom(n, a):
        raise RuntimeError("kaboom")

    h = _ns(exec_tool=boom)
    h._PENDING_EDITS["c"] = {"kind": "cmd", "cmd": "x", "sid": "s2"}
    r = pa.pending_apply(h, "c", True)
    assert r == {"ok": False, "err": "cmd approve: kaboom"}
    assert h.calls["sid"] == ["s2", "orig"]


def test_cmd_sid_falls_back_to_arg():
    h = _ns()
    h._PENDING_EDITS["c"] = {"kind": "cmd", "cmd": "x"}
    pa.pending_apply(h, "c", True, sid="argsid")
    assert h.calls["sid"] == ["argsid", "orig"]


def test_cmd_other_session_rejected():
    h = _ns()
    h._PENDING_EDITS["c"] = {"kind": "cmd", "cmd": "x", "sid": "a"}
    r = pa.pending_apply(h, "c", True, sid="b")
    assert r["err"] == "ta izmjena pripada drugoj sesiji" and h.calls["exec"] == []
    assert "c" in h._PENDING_EDITS


def test_outer_exception_wrapped():
    h = _ns(_PENDING_EDITS=None)
    r = pa.pending_apply(h, "e", True)
    assert r["ok"] is False and r["err"].startswith("approve: ")


def test_wrapper_default_sid_none(monkeypatch):
    seen = []

    def core(harness, eid, allow, sid=None):
        seen.append((harness, eid, allow, sid))
        return {"ok": "x"}

    monkeypatch.setattr(g, "_pending_apply_core", core)
    assert g._pending_apply("e", True) == {"ok": "x"}
    assert seen == [(sys.modules[g.__name__], "e", True, None)]


def test_wrapper_keyword_and_positional_sid(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_pending_apply_core",
                        lambda h, e, a, sid=None: seen.append((e, a, sid)) or {})
    g._pending_apply("e", False, sid="S")
    g._pending_apply("f", True, "T")
    assert seen == [("e", False, "S"), ("f", True, "T")]


def test_wrapper_real_unknown_eid():
    r = g._pending_apply("definitely-no-such-id-xyz", True)
    assert r["ok"] is False and r["err"].startswith("no pending changes:")
