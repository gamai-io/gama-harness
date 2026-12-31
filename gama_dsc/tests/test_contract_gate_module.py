"""Offline characterization tests for gama_contract_gate.contract_gate and harness wrapper."""
import os
import re
import types

import pytest

import gama_contract_gate as m
import gama_harness as g


def H(contract=None, check=None, delprob=None, writes=None, **kw):
    d = dict(
        _contract_get=lambda sid: contract,
        _contract_check_files=check or (lambda files, c: []),
        _deliverable_problems=delprob or (lambda paths: []),
        _shell_cmd_writes=writes or (lambda cmd: True),
        _re=re,
        os=os,
    )
    d.update(kw)
    return types.SimpleNamespace(**d)


def test_no_contract():
    assert m.contract_gate(H(None), "s", {}) is None
    assert m.contract_gate(H({}), "s", {}) is None


def test_nothing_verifiable():
    assert m.contract_gate(H({"foo": 1}), "s", {"file": "/x"}) is None


def test_no_files_no_deliverables():
    assert m.contract_gate(H({"limits": [1]}), "s", {"trajectory": []}) is None
    assert m.contract_gate(H({"limits": [1]}), "s", None) is None


def test_file_from_out_and_shape(tmp_path):
    f = tmp_path / "a.csv"
    f.write_text("x")
    c = {"limits": [1, 2], "required": [3], "deliverables": []}
    seen = {}

    def chk(files, cc):
        seen["a"] = (files, cc)
        return []

    r = m.contract_gate(H(c, chk), "s", {"file": str(f)})
    assert r == {"ok": True, "violations": [], "files": ["a.csv"],
                 "checked": {"limits": 2, "required": 1, "deliverables": 0}}
    assert seen["a"] == ([str(f)], c)


def test_out_path_key_and_nonexistent(tmp_path):
    f = tmp_path / "b.txt"
    f.write_text("x")
    c = {"limits": [1]}
    assert m.contract_gate(H(c), "s", {"path": str(f)})["files"] == ["b.txt"]
    assert m.contract_gate(H(c), "s", {"path": str(tmp_path / "nope")}) is None


def test_violations_returned(tmp_path):
    f = tmp_path / "a.csv"
    f.write_text("x")
    v = [{"kind": "ext"}]
    r = m.contract_gate(H({"limits": [1]}, lambda fs, c: v), "s", {"file": str(f)})
    assert r["ok"] is False and r["violations"] == v


def test_missing_deliverable(tmp_path):
    p = str(tmp_path / "gone.pdf")
    r = m.contract_gate(H({"deliverables": [p]}), "s", {})
    assert r["ok"] is False
    assert r["violations"] == [{"kind": "deliverable", "where": "gone.pdf", "expected": p,
                                "actual": "nije nadjen",
                                "hint": "write the requested file to the specified path"}]
    assert r["files"] == []
    assert r["checked"]["deliverables"] == 1


def test_missing_deliverables_capped_at_3(tmp_path):
    ps = [str(tmp_path / ("d%d" % i)) for i in range(5)]
    r = m.contract_gate(H({"deliverables": ps}), "s", {})
    assert len(r["violations"]) == 3


def test_blank_deliverable_ignored():
    assert m.contract_gate(H({"deliverables": ["  "]}), "s", {}) is None


def test_stub_deliverable(tmp_path):
    f = tmp_path / "d.docx"
    f.write_text("x")
    got = {}

    def dp(paths):
        got["p"] = paths
        return [{"why": "prazan"}]

    r = m.contract_gate(H({"deliverables": [str(f)]}, delprob=dp), "s", {})
    assert got["p"] == [str(f)]
    assert r["violations"] == [{"kind": "deliverable", "where": "d.docx", "expected": str(f),
                                "actual": "stub/placeholder", "hint": "prazan"}]


def test_stub_default_hint(tmp_path):
    f = tmp_path / "d.docx"
    f.write_text("x")
    r = m.contract_gate(H({"deliverables": [str(f)]}, delprob=lambda p: [{}]), "s", {})
    assert r["violations"][0]["hint"] == "popuni deliverable sadrzajem"


def test_stub_check_exception_swallowed(tmp_path):
    f = tmp_path / "d.docx"
    f.write_text("x")

    def boom(p):
        raise RuntimeError

    assert m.contract_gate(H({"deliverables": [str(f)]}, delprob=boom), "s", {}) is None


def test_trajectory_write_tool_path(tmp_path):
    f = tmp_path / "w.md"
    f.write_text("x")
    traj = [{"ok": True, "tool": "fs_write", "args": {"path": str(f)}},
            {"ok": False, "tool": "fs_write", "args": {"path": "/etc/passwd"}},
            {"ok": True, "tool": "fs_read", "args": {"path": "/etc/hostname"}},
            "junk"]
    r = m.contract_gate(H({"limits": [1]}), "s", {"trajectory": traj})
    assert r["files"] == ["w.md"]


def test_trajectory_dedup(tmp_path):
    f = tmp_path / "w.md"
    f.write_text("x")
    traj = [{"ok": True, "name": "fs_write", "arg": {"file": str(f), "dst": str(f)}}]
    r = m.contract_gate(H({"limits": [1]}), "s", {"trajectory": traj, "file": str(f)})
    assert r["files"] == ["w.md"]


def test_shell_writes(tmp_path):
    f = tmp_path / "o.csv"
    f.write_text("x")
    cmds = []

    def w(cmd):
        cmds.append(cmd)
        return "echo" in cmd

    traj = [{"ok": True, "tool": "shell", "args": {"cmd": "echo hi > " + str(f)}},
            {"ok": True, "tool": "bash", "args": {"command": "cat " + str(tmp_path) + "/zzz.csv"}}]
    r = m.contract_gate(H({"limits": [1]}, writes=w), "s", {"trajectory": traj})
    assert r["files"] == ["o.csv"]
    assert len(cmds) == 2


def test_shell_non_writing_skipped(tmp_path):
    f = tmp_path / "o.csv"
    f.write_text("x")
    traj = [{"ok": True, "tool": "run", "args": {"cmd": "cat " + str(f)}}]
    assert m.contract_gate(H({"limits": [1]}, writes=lambda c: False), "s", {"trajectory": traj}) is None


def test_non_dict_args_ignored():
    traj = [{"ok": True, "tool": "fs_write", "args": "str"}]
    assert m.contract_gate(H({"limits": [1]}), "s", {"trajectory": traj}) is None


def test_regex_extension_and_cap(tmp_path):
    fs = []
    for i in range(8):
        p = tmp_path / ("f%d.json" % i)
        p.write_text("x")
        fs.append(str(p))
    traj = [{"ok": True, "tool": "write_file", "args": {"script": " ".join(fs)}}]
    r = m.contract_gate(H({"limits": [1]}), "s", {"trajectory": traj})
    assert len(r["files"]) == 5  # 6 regex hits, truncated to 5 in result


def test_unknown_extension_not_matched(tmp_path):
    p = tmp_path / "x.exe"
    p.write_text("x")
    traj = [{"ok": True, "tool": "write_file", "args": {"cmd": str(p)}}]
    assert m.contract_gate(H({"limits": [1]}), "s", {"trajectory": traj}) is None


def test_files_truncated_to_5_in_result(tmp_path):
    fs = []
    for i in range(7):
        p = tmp_path / ("g%d.txt" % i)
        p.write_text("x")
        fs.append(str(p))
    traj = [{"ok": True, "tool": "fs_write", "args": {"path": q}} for q in fs]
    r = m.contract_gate(H({"limits": [1]}), "s", {"trajectory": traj})
    assert len(r["files"]) == 5


def test_error_returns_none():
    def boom(sid):
        raise RuntimeError

    assert m.contract_gate(H(_contract_get=boom), "s", {}) is None
    with pytest.raises(AttributeError):
        m.contract_gate(types.SimpleNamespace(), "s", {})


def test_wrapper_forwarding(monkeypatch):
    calls = []

    def fake(h, sid, out):
        calls.append((h, sid, out))
        return {"ok": True}

    monkeypatch.setattr(g, "_contract_gate_core", fake)
    assert g._contract_gate("sid", {"a": 1}) == {"ok": True}
    assert calls[0][0] is g and calls[0][1:] == ("sid", {"a": 1})
