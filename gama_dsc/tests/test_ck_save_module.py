"""Offline characterization tests for gama_ck_save.ck_save and harness wrapper g._ck_save."""
import json
import os
import sys
import threading
import types

import gama_harness as g
import gama_ck_save as mod

RESUME = "STANJE IZ PRETHODNOG TOKA\nfoo"


def _ns(tmp_path, **over):
    h = types.SimpleNamespace()
    h.store = {}          # sid -> previous checkpoint
    h.logs = []
    h.pruned = []
    h.writes = []
    h.fh_calls = []
    h._ck_load = lambda sid: h.store.get(sid)
    h._ck_path = lambda sid: str(tmp_path / ("ck_%s.json" % sid))
    h._ck_prune = lambda: h.pruned.append(1)
    h._fh = lambda f: (h.fh_calls.append(f), "a" * 40)[1]
    h._secret_scrub = lambda s: s
    h._threading = threading

    def _uow(path, data):
        h.writes.append((path, data))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(data)

    h._undo_open_write = _uow
    h._written_files = lambda traj: []
    h.json = json
    h.log = lambda msg, lvl="info": h.logs.append((msg, lvl))
    h.os = os
    h.time = types.SimpleNamespace(time=lambda: 1234.9)
    for k, v in over.items():
        setattr(h, k, v)
    return h


def _read(h, sid):
    return json.loads(open(h._ck_path(sid), encoding="utf-8").read())


def test_empty_sid_returns_false_no_write(tmp_path):
    h = _ns(tmp_path)
    assert mod.ck_save(h, "") is False
    assert mod.ck_save(h, None) is False
    assert h.writes == []


def test_basic_save_shape(tmp_path):
    h = _ns(tmp_path)
    assert mod.ck_save(h, "s1", task="hello", step=3) is True
    rec = _read(h, "s1")
    assert rec == {"sid": "s1", "ts": 1234, "task": "hello", "step": 3}
    assert h.pruned == [1]
    tmp = h.writes[0][0]
    assert tmp.endswith(".%d.%d.tmp" % (os.getpid(), threading.get_ident()))
    assert not os.path.exists(tmp)  # replaced


def test_sid_coerced_to_str(tmp_path):
    h = _ns(tmp_path)
    assert mod.ck_save(h, 42) is True
    assert _read(h, "42")["sid"] == "42"


def test_task_truncated_and_original_extracted(tmp_path):
    h = _ns(tmp_path)
    mod.ck_save(h, "a", task="x" * 5000)
    assert len(_read(h, "a")["task"]) == 4000
    mod.ck_save(h, "b", task="pre ORIGINALNI ZADATAK: real one\nrest")
    assert _read(h, "b")["task"] == "real one"
    mod.ck_save(h, "c", task="ORIGINALNI ZADATAK: \nrest")
    assert _read(h, "c")["task"].startswith("ORIGINALNI ZADATAK:")


def test_resume_task_keeps_old_task(tmp_path):
    h = _ns(tmp_path)
    h.store["s"] = {"task": "orig", "step": 1}
    mod.ck_save(h, "s", task=RESUME)
    rec = _read(h, "s")
    assert rec["task"] == "orig" and rec["step"] == 1


def test_resume_task_without_old_task_uses_new(tmp_path):
    h = _ns(tmp_path)
    mod.ck_save(h, "s", task=RESUME)
    assert _read(h, "s")["task"] == RESUME


def test_load_existing_merged_and_extra(tmp_path):
    h = _ns(tmp_path)
    h.store["s"] = {"task": "t", "keep": 1, "step": 2}
    mod.ck_save(h, "s", extra={"foo": "bar", "keep": 9})
    rec = _read(h, "s")
    assert rec["task"] == "t" and rec["step"] == 2
    assert rec["foo"] == "bar" and rec["keep"] == 9
    mod.ck_save(h, "s", extra="notdict")
    assert "notdict" not in json.dumps(_read(h, "s"))


def test_task_change_drops_missing_written_and_last_tools(tmp_path):
    h = _ns(tmp_path)
    exist = tmp_path / "e.txt"
    exist.write_text("x")
    h.store["s"] = {"task": "old", "written": [{"path": str(exist)}, {"path": "/nonexistent/zz"}],
                    "last_tools": [{"tool": "t"}]}
    mod.ck_save(h, "s", task="new")
    rec = _read(h, "s")
    assert rec["written"] == [{"path": str(exist)}]
    assert "last_tools" not in rec


def test_same_task_prefix_keeps_written(tmp_path):
    h = _ns(tmp_path)
    h.store["s"] = {"task": "same", "written": [{"path": "/nonexistent/zz"}], "last_tools": [1]}
    mod.ck_save(h, "s", task="same")
    rec = _read(h, "s")
    assert rec["written"] == [{"path": "/nonexistent/zz"}]
    assert rec["last_tools"] == [1]


def test_traj_written_files_and_last_tools(tmp_path):
    h = _ns(tmp_path)
    f = tmp_path / "w.txt"
    f.write_text("hello")
    h._written_files = lambda traj: [str(f), str(tmp_path / "gone.txt")]
    traj = [{"tool": "a", "ok": 1, "args": {"path": "/p"}},
            "junk",
            {"tool": "b", "ok": 0, "args": {"cmd": "ls " + "x" * 300}},
            {"tool": None, "args": None}]
    mod.ck_save(h, "s", traj=traj)
    rec = _read(h, "s")
    assert len(rec["written"]) == 1
    w = rec["written"][0]
    assert w == {"path": str(f), "size": 5, "mtime": int(os.path.getmtime(f)),
                 "sha": "a" * 16, "missing": False}
    assert h.fh_calls == [str(f)]
    lt = rec["last_tools"]
    assert lt[0] == {"tool": "a", "ok": True, "arg": "/p"}
    assert lt[1]["tool"] == "b" and lt[1]["ok"] is False and len(lt[1]["arg"]) == 120
    assert lt[2] == {"tool": "", "ok": False, "arg": ""}


def test_traj_last_six_only(tmp_path):
    h = _ns(tmp_path)
    traj = [{"tool": "t%d" % i, "ok": True} for i in range(10)]
    mod.ck_save(h, "s", traj=traj)
    assert [x["tool"] for x in _read(h, "s")["last_tools"]] == ["t%d" % i for i in range(4, 10)]


def test_traj_reuses_sha_when_unchanged(tmp_path):
    h = _ns(tmp_path)
    f = tmp_path / "w.txt"
    f.write_text("hello")
    h._written_files = lambda traj: [str(f)]
    h.store["s"] = {"written": [{"path": str(f), "size": 5, "mtime": int(os.path.getmtime(f)), "sha": "cached"}]}
    mod.ck_save(h, "s", traj=[])
    assert _read(h, "s")["written"][0]["sha"] == "cached"
    assert h.fh_calls == []


def test_traj_large_file_size_marker(tmp_path):
    h = _ns(tmp_path)
    f = tmp_path / "big.bin"
    with open(f, "wb") as fh:
        fh.truncate(8 * 1024 * 1024 + 1)
    h._written_files = lambda traj: [str(f)]
    mod.ck_save(h, "s", traj=[])
    assert _read(h, "s")["written"][0]["sha"] == "size:%d" % (8 * 1024 * 1024 + 1)
    assert h.fh_calls == []


def test_traj_previous_written_carried_with_missing_flag(tmp_path):
    h = _ns(tmp_path)
    keep = tmp_path / "k.txt"
    keep.write_text("k")
    h.store["s"] = {"written": [{"path": str(keep)}, {"path": "/nonexistent/q"}, {"path": ""}]}
    mod.ck_save(h, "s", traj=[])
    w = _read(h, "s")["written"]
    assert w == [{"path": str(keep), "missing": False}, {"path": "/nonexistent/q", "missing": True}]


def test_traj_written_limits(tmp_path):
    h = _ns(tmp_path)
    files = []
    for i in range(14):
        p = tmp_path / ("f%d" % i)
        p.write_text("x")
        files.append(str(p))
    h._written_files = lambda traj: files
    h.store["s"] = {"written": [{"path": "/nonexistent/o%d" % i} for i in range(10)]}
    mod.ck_save(h, "s", traj=[])
    w = _read(h, "s")["written"]
    assert len(w) == 16
    assert [x["path"] for x in w[:12]] == files[:12]


def test_scrub_applied_to_task_and_last_tools(tmp_path):
    h = _ns(tmp_path, _secret_scrub=lambda s: s.replace("SECRET", "***"))
    mod.ck_save(h, "s", task="use SECRET now", traj=[{"tool": "t", "ok": True, "args": {"cmd": "curl SECRET"}}])
    rec = _read(h, "s")
    assert rec["task"] == "use *** now"
    assert rec["last_tools"][0]["arg"] == "curl ***"


def test_scrub_failure_ignored(tmp_path):
    def boom(s):
        raise RuntimeError("x")
    h = _ns(tmp_path, _secret_scrub=boom)
    assert mod.ck_save(h, "s", task="t") is True
    assert _read(h, "s")["task"] == "t"


def test_non_json_extra_uses_default_str(tmp_path):
    h = _ns(tmp_path)
    assert mod.ck_save(h, "s", extra={"b": b"bytes"}) is True
    assert _read(h, "s")["b"] == "b'bytes'"


def test_oversize_record_compacted(tmp_path):
    h = _ns(tmp_path)
    h.store["s"] = {"written": [{"path": "/nonexistent/%d" % i, "size": 1, "sha": "s", "extra": "e"}
                                for i in range(12)]}
    mod.ck_save(h, "s", task="t", step=4, extra={"blob": "z" * 250000, "other": 1})
    rec = _read(h, "s")
    assert set(rec) == {"sid", "ts", "task", "step", "written"}
    assert rec["step"] == 4 and rec["task"] == "t"
    assert len(rec["written"]) == 8
    assert set(rec["written"][0]) == {"path", "size", "sha", "missing"}


def test_write_error_returns_false_and_logs(tmp_path):
    def bad(path, data):
        raise OSError("disk full " + "x" * 300)
    h = _ns(tmp_path, _undo_open_write=bad)
    assert mod.ck_save(h, "s", task="t") is False
    assert h.pruned == []
    assert len(h.logs) == 1
    msg, lvl = h.logs[0]
    assert msg.startswith("CHECKPOINT_V1 save FAIL: disk full") and lvl == "warn"
    assert len(msg) <= len("CHECKPOINT_V1 save FAIL: ") + 120


def test_log_failure_swallowed(tmp_path):
    def bad(path, data):
        raise OSError("x")

    def badlog(*a, **k):
        raise RuntimeError("log")
    h = _ns(tmp_path, _undo_open_write=bad, log=badlog)
    assert mod.ck_save(h, "s") is False


def test_replace_error_returns_false(tmp_path):
    h = _ns(tmp_path)
    h.os = types.SimpleNamespace(getpid=os.getpid, replace=lambda a, b: (_ for _ in ()).throw(OSError("r")),
                                 path=os.path)
    assert mod.ck_save(h, "s") is False
    assert h.logs and h.pruned == []


def test_ck_load_error_returns_false(tmp_path):
    def bad(sid):
        raise ValueError("load")
    h = _ns(tmp_path, _ck_load=bad)
    assert mod.ck_save(h, "s") is False


def test_ck_load_none_treated_as_empty(tmp_path):
    h = _ns(tmp_path, _ck_load=lambda sid: None)
    assert mod.ck_save(h, "s", step="7") is True
    assert _read(h, "s")["step"] == 7


def test_bad_step_returns_false(tmp_path):
    h = _ns(tmp_path)
    assert mod.ck_save(h, "s", step="abc") is False


def test_wrapper_defaults_and_forwarding(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_ck_save_core",
                        lambda harness, *a, **k: calls.append((harness, a, k)) or "R")
    assert g._ck_save("sid", "task") == "R"
    harness, a, k = calls[0]
    assert harness is sys.modules[g.__name__]
    assert a == ("sid", "task")
    assert k == {"step": None, "traj": None, "extra": None}
    g._ck_save("s2", "t2", step=5, traj=[1], extra={"a": 1})
    assert calls[1][2] == {"step": 5, "traj": [1], "extra": {"a": 1}}
    g._ck_save("s3", None, 2, [2], {"b": 2})
    assert calls[2][1] == ("s3", None)
    assert calls[2][2] == {"step": 2, "traj": [2], "extra": {"b": 2}}
    assert g._ck_save("s4") == "R"
    assert calls[3][1] == ("s4", None)
    assert calls[3][2] == {"step": None, "traj": None, "extra": None}
