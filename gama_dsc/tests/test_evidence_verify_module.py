"""Offline characterization tests for gama_evidence_verify.evidence_verify and harness wrapper g._evidence_verify."""
import json as _json
import os as _os
import re as _regex
import sys
import types

import pytest

import gama_evidence_verify as ev
import gama_harness as g

_TEST_RE = r"(?i)(\bpytest\b|python3?\s+-m\s+(?:pytest|unittest|py_compile)\b)"


def _ns(**kw):
    d = dict(
        _EVID_TEST_CMD_RE=_TEST_RE,
        _delete_intent=lambda text: False,
        _failed_test_after_last_green=lambda tr: False,
        _harbor_bridge_active=lambda: False,
        _harbor_bridge_file_stats=lambda paths: {},
        _re=_regex,
        json=_json,
        os=_os,
    )
    d.update(kw)
    return types.SimpleNamespace(**d)


def _w(path, tool="fs_write", ok=True, **extra):
    t = {"tool": tool, "ok": ok, "args": {"path": str(path)}}
    t.update(extra)
    return t


def _run(cmd, out="", rc=0, ok=True, tool="run", **extra):
    t = {"tool": tool, "ok": ok, "args": {"cmd": cmd}, "out": out, "rc": rc}
    t.update(extra)
    return t


# ---- empty / invalid trajectories ----

@pytest.mark.parametrize("traj", [None, [], ["x", 3, None]])
def test_empty_or_invalid_traj(traj):
    r = ev.evidence_verify(_ns(), "hi", traj)
    assert r["verified"] is False
    assert r["note"] == "no changes (Q&A or read-only)"
    assert r["checks"] == [] and r["edited"] == [] and r["cmd"] == "" and r["rc"] is None
    assert r["tools_ok"] == 0
    assert "denied" in r


def test_readonly_tools_not_changes():
    r = ev.evidence_verify(_ns(), "", [{"tool": "fs_read", "ok": True}, _w("/x", ok=False)])
    assert r["verified"] is False and r["tools_ok"] == 1
    assert r["note"].startswith("no changes")


# ---- tests green / failed ----

def test_green_pytest_after_change(tmp_path):
    traj = [_w(tmp_path / "a.py"), _run("pytest -q", out="3 passed in 0.1s")]
    r = ev.evidence_verify(_ns(), "", traj)
    assert r["verified"] is True and r["rc"] == 0
    assert r["cmd"] == "pytest -q"
    assert r["note"] == "test/check passed after the change"
    assert r["checks"] == [{"kind": "exec", "ok": True, "cmd": "pytest -q"}]
    assert r["edited"] == [str(tmp_path / "a.py")]


def test_failed_test_rc_nonzero():
    traj = [_w("/a.py"), _run("pytest", out="1 failed", rc=1)]
    r = ev.evidence_verify(_ns(), "", traj)
    assert r["verified"] is False and r["rc"] == 1
    assert r["note"] == "test/run poslije izmjene NIJE prosao"
    assert r["checks"][0]["kind"] == "exec" and r["checks"][0]["ok"] is False
    assert r["checks"][0]["tail"] == "1 failed"


def test_rc_echo_overrides_rc():
    traj = [_w("/a.py"), _run("pytest; echo rc=$?", out="3 passed\nrc=2\n", rc=0)]
    r = ev.evidence_verify(_ns(), "", traj)
    assert r["verified"] is False and r["rc"] == 2


def test_fail_regex_despite_rc0():
    traj = [_w("/a.py"), _run("pytest", out="3 passed\nTraceback (most recent call last)", rc=0)]
    assert ev.evidence_verify(_ns(), "", traj)["verified"] is False


def test_not_ok_test():
    traj = [_w("/a.py"), _run("pytest", out="3 passed", ok=False)]
    assert ev.evidence_verify(_ns(), "", traj)["verified"] is False


def test_no_positive_output_not_quiet_fails():
    traj = [_w("/a.py"), _run("pytest", out="nothing useful", rc=0)]
    assert ev.evidence_verify(_ns(), "", traj)["verified"] is False


def test_quiet_ok_with_rc0():
    traj = [_w("/a.py"), _run("python -m py_compile a.py", out="", rc=0)]
    r = ev.evidence_verify(_ns(), "", traj)
    assert r["verified"] is True and r["rc"] == 0


def test_rc_none_defaults_zero_when_positive():
    t = _run("pytest", out="2 passed")
    t["rc"] = None
    r = ev.evidence_verify(_ns(), "", [_w("/a.py"), t])
    assert r["verified"] is True and r["rc"] == 0


def test_masked_test_ignored_and_test_before_change_ignored(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("data")
    traj = [_run("pytest", out="1 passed"), _w(p), _run("pytest", out="1 passed", masked=True)]
    r = ev.evidence_verify(_ns(), "", traj)
    assert r["verified"] is True
    assert r["checks"][0]["kind"] == "exists"  # fell through to file evidence


def test_last_test_wins():
    traj = [_w("/a.py"), _run("pytest", out="1 passed"), _run("pytest", out="1 failed", rc=1)]
    assert ev.evidence_verify(_ns(), "", traj)["verified"] is False


def test_out_tail_n_preferred():
    t = _run("pytest", out="1 failed", out_tail_n="5 passed")
    assert ev.evidence_verify(_ns(), "", [_w("/a.py"), t])["verified"] is True


def test_cmd_truncated():
    cmd = "pytest " + "x" * 400
    r = ev.evidence_verify(_ns(), "", [_w("/a.py"), _run(cmd, out="1 passed")])
    assert len(r["cmd"]) == 300 and len(r["checks"][0]["cmd"]) == 160


# ---- delete intent ----

def test_delete_intent_with_fs_delete():
    ns = _ns(_delete_intent=lambda t: True)
    r = ev.evidence_verify(ns, "delete it", [_w("/a.py"), {"tool": "fs_delete", "ok": True}])
    assert r["verified"] is True and r["rc"] == 0
    assert r["note"] == "delete confirmed (final state: file absent)"


def test_delete_intent_with_rm_shell():
    ns = _ns(_delete_intent=lambda t: True)
    traj = [_w("/a.py"), {"tool": "bash", "ok": True, "args": {"command": "rm -f /a.py"}}]
    assert ev.evidence_verify(ns, "x", traj)["verified"] is True


def test_delete_intent_no_delete_falls_through(tmp_path):
    ns = _ns(_delete_intent=lambda t: True)
    traj = [_w("/missing/zzz.txt"), {"tool": "bash", "ok": True, "args": {"command": "ls"}}]
    r = ev.evidence_verify(ns, "x", traj)
    assert r["verified"] is False and "ne postoji" in r["note"]


def test_delete_intent_blocked_by_failed_test():
    ns = _ns(_delete_intent=lambda t: True, _failed_test_after_last_green=lambda tr: True)
    traj = [_w("/missing/a.txt"), {"tool": "fs_delete", "ok": True}]
    assert ev.evidence_verify(ns, "x", traj)["verified"] is False


def test_delete_intent_exception_swallowed(tmp_path):
    def boom(t):
        raise RuntimeError("x")
    p = tmp_path / "f.txt"
    p.write_text("abc")
    r = ev.evidence_verify(_ns(_delete_intent=boom), "x", [_w(p)])
    assert r["verified"] is True and r["checks"][0]["kind"] == "exists"


# ---- file evidence ----

def test_file_py_compile_ok(tmp_path):
    p = tmp_path / "a.py"
    p.write_text("x = 1\n")
    r = ev.evidence_verify(_ns(), "", [_w(p)])
    assert r["verified"] is True
    assert r["note"] == "files verified (syntax/parse/size)"
    assert r["checks"] == [{"kind": "compile", "path": str(p), "ok": True}]


def test_file_py_syntax_error(tmp_path):
    p = tmp_path / "a.py"
    p.write_text("def (:\n")
    r = ev.evidence_verify(_ns(), "", [_w(p)])
    assert r["verified"] is False
    assert r["errors"][0]["path"] == str(p) and r["errors"][0]["err"].startswith("syntax: linija 1")
    assert str(p) in r["note"]


def test_file_json_ok_and_bad(tmp_path):
    ok = tmp_path / "a.json"
    ok.write_text('{"a": 1}')
    bad = tmp_path / "b.json"
    bad.write_text("{nope")
    r = ev.evidence_verify(_ns(), "", [_w(ok)])
    assert r["verified"] is True and r["checks"][0]["kind"] == "json"
    r = ev.evidence_verify(_ns(), "", [_w(bad)])
    assert r["verified"] is False and r["errors"][0]["err"].startswith("json: ")


def test_file_empty_and_missing(tmp_path):
    e = tmp_path / "e.txt"
    e.write_text("")
    r = ev.evidence_verify(_ns(), "", [_w(e), _w(tmp_path / "gone.txt")])
    assert r["verified"] is False
    assert {x["err"] for x in r["errors"]} == {"prazan", "ne postoji"}


def test_file_other_extension_bytes(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("hello")
    r = ev.evidence_verify(_ns(), "", [_w(p)])
    assert r["checks"] == [{"kind": "exists", "path": str(p), "ok": True, "bytes": 5}]


def test_relative_path_skipped_unverified():
    r = ev.evidence_verify(_ns(), "", [_w("rel/a.py")])
    assert r["verified"] is False and r["checks"] == [] and r["edited"] == ["rel/a.py"]
    assert r["note"] == ""


def test_alt_arg_keys_and_tools(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("x")
    traj = [{"tool": "apply_patch", "ok": True, "args": {"file": str(p)}}]
    r = ev.evidence_verify(_ns(), "", traj)
    assert r["edited"] == [str(p)] and r["verified"] is True


def test_errors_capped_at_three():
    traj = [_w("/nonexist/%d.txt" % i) for i in range(5)]
    r = ev.evidence_verify(_ns(), "", traj)
    assert len(r["errors"]) == 3 and r["note"].count(";") == 2


# ---- harbor bridge ----

def test_harbor_stats_ok(tmp_path):
    ns = _ns(_harbor_bridge_active=lambda: True, _harbor_bridge_file_stats=lambda ps: {"/h/a.py": 42})
    r = ev.evidence_verify(ns, "", [_w("/h/a.py")])
    assert r["verified"] is True
    assert r["checks"] == [{"kind": "exists", "path": "/h/a.py", "ok": True, "bytes": 42, "via": "harbor_bridge"}]


def test_harbor_missing_and_empty():
    ns = _ns(_harbor_bridge_active=lambda: True,
             _harbor_bridge_file_stats=lambda ps: {"/h/e.py": 0})
    r = ev.evidence_verify(ns, "", [_w("/h/e.py"), _w("/h/m.py")])
    assert r["verified"] is False
    assert {x["err"] for x in r["errors"]} == {"prazan", "ne postoji"}


def test_harbor_stats_non_dict():
    ns = _ns(_harbor_bridge_active=lambda: True, _harbor_bridge_file_stats=lambda ps: None)
    r = ev.evidence_verify(ns, "", [_w("/h/a.py")])
    assert r["verified"] is False and "ne postoji" in r["note"]


def test_harbor_not_called_when_inactive():
    def boom(ps):
        raise AssertionError("no")
    r = ev.evidence_verify(_ns(_harbor_bridge_file_stats=boom), "", [_w("/nonexist/a.txt")])
    assert r["verified"] is False


# ---- exception paths ----

def test_outer_exception_note():
    class Bad:
        def get(self, *a):
            raise ValueError("kaboom")
    # dict subclass whose .get raises
    class BadD(dict):
        def get(self, *a, **k):
            raise ValueError("kaboom")
    r = ev.evidence_verify(_ns(), "", [BadD(tool="fs_write")])
    assert r["verified"] is False
    assert r["note"] == "provjera nije izvrsena: kaboom"


def test_denied_count_failure_defaults_zero(monkeypatch):
    import gama_p0
    monkeypatch.setattr(gama_p0, "denied_count", lambda t: (_ for _ in ()).throw(RuntimeError("x")))
    assert ev.evidence_verify(_ns(), "", [])["denied"] == 0


def test_denied_count_value(monkeypatch):
    import gama_p0
    monkeypatch.setattr(gama_p0, "denied_count", lambda t: 7)
    assert ev.evidence_verify(_ns(), "", [])["denied"] == 7


def test_missing_namespace_attr_raises():
    with pytest.raises(AttributeError):
        ev.evidence_verify(types.SimpleNamespace(), "", [])


# ---- wrapper ----

def test_wrapper_forwards_harness_module(monkeypatch):
    seen = {}

    def fake(h, text, traj):
        seen.update(h=h, text=text, traj=traj)
        return {"verified": True}

    monkeypatch.setattr(g, "_evidence_verify_core", fake)
    assert g._evidence_verify("t", [1]) == {"verified": True}
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["text"] == "t" and seen["traj"] == [1]


def test_wrapper_live_harness_shape():
    r = g._evidence_verify("hi", [])
    assert r["verified"] is False and r["note"] == "no changes (Q&A or read-only)"
    assert set(["verified", "checks", "edited", "cmd", "rc", "note", "denied", "tools_ok"]) <= set(r)


def test_wrapper_live_green(tmp_path):
    p = tmp_path / "ok.py"
    p.write_text("y = 2\n")
    r = g._evidence_verify("", [_w(p)])
    assert r["verified"] is True and r["checks"][0]["kind"] == "compile"
