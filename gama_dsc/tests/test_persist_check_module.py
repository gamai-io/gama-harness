"""Offline characterization tests for gama_persist_check.persist_check and harness wrapper g._persist_check."""
import os
import re
import time
import types

import pytest

import gama_persist_check as mod


def _ns(bridge=False, gate=None, logf=None):
    calls = {"gate": [], "log": []}

    def default_gate(out, reason):
        calls["gate"].append((out, reason))
        out["gate_reason"] = reason

    def default_log(msg, level="info"):
        calls["log"].append((msg, level))

    ns = types.SimpleNamespace(
        _gate_fail=gate or default_gate,
        _harbor_bridge_active=lambda: bridge,
        _re=re,
        log=logf or default_log,
        os=os,
    )
    return ns, calls


def _out(*traj, **kw):
    d = {"ok": True, "trajectory": list(traj), "say": "done"}
    d.update(kw)
    return d


def _step(tool, path, ok=True, key="path"):
    return {"tool": tool, "ok": ok, "args": {key: str(path)}}


def test_non_dict_passthrough():
    ns, calls = _ns()
    for v in (None, "x", [1], 5):
        assert mod.persist_check(ns, v, 0) is v
    assert calls["gate"] == []


def test_harbor_bridge_skips(tmp_path):
    ns, calls = _ns(bridge=True)
    out = _out(_step("fs_write", tmp_path / "missing.txt"))
    assert mod.persist_check(ns, out, time.time()) is out
    assert out["ok"] is True and "phantom_write" not in out
    assert calls["gate"] == []


def test_no_trajectory_or_empty():
    ns, _ = _ns()
    assert mod.persist_check(ns, {"ok": True}, 0) == {"ok": True}
    out = {"ok": True, "trajectory": None}
    assert mod.persist_check(ns, out, 0) == {"ok": True, "trajectory": None}


def test_changed_file_ok(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("x")
    ns, calls = _ns()
    out = _out(_step("fs_write", p))
    res = mod.persist_check(ns, out, time.time() - 5)
    assert res is out and out["ok"] is True and "phantom_write" not in out
    assert calls["gate"] == []


def test_unchanged_file_phantom(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("x")
    old = time.time() - 1000
    os.utime(p, (old, old))
    ns, calls = _ns()
    out = _out(_step("fs_edit", p))
    mod.persist_check(ns, out, time.time())
    assert out["ok"] is False
    assert out["phantom_write"] == [str(p)]
    assert calls["gate"] == [(out, "phantom_write")]
    assert out["gate_reason"] == "phantom_write"
    assert out["say"].startswith("Izmjena NIJE perzistirana")
    assert out["say"].endswith("\ndone")
    assert str(p) in out["say"]
    assert calls["log"] == [("PERSIST_CHECK_V1: phantom write %s" % p, "warn")]


def test_mtime_tolerance_one_second(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("x")
    ns, _ = _ns()
    out = _out(_step("fs_write", p))
    mod.persist_check(ns, out, os.path.getmtime(p) + 0.5)
    assert out["ok"] is True
    out = _out(_step("fs_write", p))
    mod.persist_check(ns, out, os.path.getmtime(p) + 2.0)
    assert out["ok"] is False


def test_missing_file_phantom(tmp_path):
    p = tmp_path / "gone.txt"
    ns, _ = _ns()
    out = _out(_step("file_put", p, key="file"))
    mod.persist_check(ns, out, 0)
    assert out["ok"] is False and out["phantom_write"] == [str(p)]


def test_skipped_steps(tmp_path):
    p = tmp_path / "gone.txt"
    ns, calls = _ns()
    out = _out(
        _step("fs_write", p, ok=False),
        _step("fs_read", p),
        "junk",
        {"tool": "fs_write", "ok": True, "args": {"path": "relative.txt"}},
        {"tool": "fs_write", "ok": True, "args": {}},
        {"tool": "fs_write", "ok": True},
    )
    mod.persist_check(ns, out, 0)
    assert out["ok"] is True and calls["gate"] == []


def test_multi_file_edit_and_dedupe(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    b.write_text("x")
    ns, _ = _ns()
    out = _out(
        {"tool": "multi_file_edit", "ok": True,
         "args": {"edits": [{"path": str(a)}, {"path": str(a)}, "bad", {"path": str(b)}, {}]}},
        _step("apply_patch", a),
    )
    mod.persist_check(ns, out, time.time() - 5)
    assert out["phantom_write"] == [str(a)]


def test_phantom_truncated_to_five_msg_three(tmp_path):
    ps = [tmp_path / ("f%d" % i) for i in range(7)]
    ns, calls = _ns()
    out = _out(*[_step("fs_write", p) for p in ps])
    mod.persist_check(ns, out, 0)
    assert out["phantom_write"] == [str(p) for p in ps[:5]]
    assert str(ps[2]) in out["say"] and str(ps[3]) not in out["say"]
    assert calls["log"][0][0].count(",") == 2


def test_say_truncated(tmp_path):
    ns, _ = _ns()
    out = _out(_step("fs_write", tmp_path / "m"), say="z" * 9000)
    mod.persist_check(ns, out, 0)
    assert len(out["say"]) == 4000


def test_say_missing(tmp_path):
    ns, _ = _ns()
    out = _out(_step("fs_write", tmp_path / "m"))
    del out["say"]
    mod.persist_check(ns, out, 0)
    assert out["say"].startswith("Izmjena") and "\n" in out["say"]


def test_temp_removed_by_later_shell(tmp_path):
    p = tmp_path / "probe.tmp"
    ns, _ = _ns()
    for tool, key in (("shell", "cmd"), ("bash", "command")):
        out = _out(_step("fs_write", p),
                   {"tool": tool, "ok": True, "args": {key: "rm -f %s" % p}})
        mod.persist_check(ns, out, 0)
        assert out["ok"] is True and "phantom_write" not in out


def test_temp_removed_requires_name_verb_and_later(tmp_path):
    p = tmp_path / "probe.tmp"
    ns, _ = _ns()
    out = _out(_step("fs_write", p), {"tool": "shell", "args": {"cmd": "cat probe.tmp"}})
    mod.persist_check(ns, out, 0)
    assert out["ok"] is False
    out = _out({"tool": "shell", "args": {"cmd": "rm probe.tmp"}}, _step("fs_write", p))
    mod.persist_check(ns, out, 0)
    assert out["ok"] is False
    out = _out(_step("fs_write", p), "junk", {"tool": "fs_read", "args": {"cmd": "rm probe.tmp"}})
    mod.persist_check(ns, out, 0)
    assert out["ok"] is False


def test_gate_fail_raises_swallowed(tmp_path):
    def boom(out, reason):
        raise RuntimeError("x")
    ns, _ = _ns(gate=boom)
    out = _out(_step("fs_write", tmp_path / "m"))
    assert mod.persist_check(ns, out, 0) is out
    assert out["ok"] is False and out["say"] == "done"


def test_log_raises_swallowed(tmp_path):
    def boom(msg, level="info"):
        raise RuntimeError("x")
    ns, _ = _ns(logf=boom)
    out = _out(_step("fs_write", tmp_path / "m"))
    assert mod.persist_check(ns, out, 0) is out
    assert out["ok"] is False and out["say"].startswith("Izmjena")


def test_bad_t0_swallowed_per_path(tmp_path):
    p = tmp_path / "a"
    p.write_text("x")
    ns, _ = _ns()
    out = _out(_step("fs_write", p))
    assert mod.persist_check(ns, out, "notnum") is out
    assert out["ok"] is True


def test_bridge_exception_swallowed():
    def boom():
        raise RuntimeError("x")
    ns, _ = _ns()
    ns._harbor_bridge_active = boom
    out = _out()
    assert mod.persist_check(ns, out, 0) is out


def test_missing_namespace_attr_raises():
    with pytest.raises(AttributeError):
        mod.persist_check(types.SimpleNamespace(), {}, 0)


def test_wrapper_forwards(monkeypatch):
    import gama_harness as g
    seen = {}

    def fake(h, out, t0):
        seen["a"] = (h, out, t0)
        return "R"
    monkeypatch.setattr(g, "_persist_check_core", fake)
    assert g._persist_check({"o": 1}, 3.5) == "R"
    assert seen["a"][0] is g and seen["a"][1] == {"o": 1} and seen["a"][2] == 3.5
