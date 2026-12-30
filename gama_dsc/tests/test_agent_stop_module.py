"""Offline characterization tests for gama_agent_stop.agent_stop_check and harness wrapper g._agent_stop_check."""
import os
import re
import sys
import types

import pytest

import gama_agent_stop as ags
import gama_harness as g


class _TLS:
    pass


class _StickyTLS:
    """TLS whose skip_bad cannot be reset to False (to exercise the gate's skip branch)."""

    def __init__(self):
        object.__setattr__(self, "skip_bad", True)

    def __setattr__(self, k, v):
        if k == "skip_bad" and not v:
            return
        object.__setattr__(self, k, v)


def _ns(**kw):
    logs, hooks = [], []
    hook_result = kw.pop("hook_result", {})

    def _run_hooks(event, payload, tool=""):
        hooks.append((event, payload, tool))
        return hook_result

    ns = types.SimpleNamespace(
        _UNC_TLS=kw.pop("tls", _TLS()),
        _harbor_bridge_active=kw.pop("harbor", lambda sid: False),
        _re=re,
        _repo_loop_repo_dir=kw.pop("repo_loop", lambda text, tr: False),
        _run_hooks=_run_hooks,
        _test_output_failed=kw.pop("tof", lambda s: False),
        log=lambda m: logs.append(m),
        os=os,
    )
    ns.logs, ns.hooks = logs, hooks
    return ns


def _fake_mod(monkeypatch, name, **attrs):
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    monkeypatch.setitem(sys.modules, name, m)
    return m


def _cv(monkeypatch, result):
    _fake_mod(monkeypatch, "gama_claim_verify",
              verify_claim=lambda traj, ok=None: result,
              _text_of=lambda t: str(t.get("result") or t.get("out") or ""),
              _FAIL_RX=re.compile("FAIL"))
    return result


@pytest.fixture(autouse=True)
def _defaults(monkeypatch):
    monkeypatch.delenv("GAMA_AGENT_STOP_HOOK", raising=False)
    monkeypatch.setenv("GAMA_UNCERTAINTY_GATE", "0")
    _fake_mod(monkeypatch, "gama_turnplan", classify=lambda text, sid="": {})
    _cv(monkeypatch, {"verified": True, "last_edit": -1, "last_test": -1})


def _w(tool, path, ok=True):
    return {"tool": tool, "ok": ok, "args": {"path": str(path)}}


# (1)
def test_harbor_bridge_returns_empty_and_skips_everything():
    ns = _ns(harbor=lambda sid: True, tls=_StickyTLS())
    assert ags.agent_stop_check(ns, {"ok": True}, "x", "s") == ""
    assert ns.hooks == []
    assert ns._UNC_TLS.skip_bad is True  # untouched: returned before reset


# (2)
def test_skip_bad_reset_to_false():
    tls = _TLS()
    tls.skip_bad = True
    ns = _ns(tls=tls)
    assert ags.agent_stop_check(ns, {"ok": True}, "x", "s") == ""
    assert tls.skip_bad is False
    assert len(ns.hooks) == 1


# (3)
def test_write_only_proof_compiling_py(tmp_path):
    p = tmp_path / "a.py"
    p.write_text("x = 1\n")
    ns = _ns()
    out = {"ok": True, "trajectory": [_w("fs_write", p)]}
    assert ags.agent_stop_check(ns, out, "napravi fajl", "s") == ""
    assert ns.hooks == []
    assert any("WRITE_ONLY_PROOF_V1" in m for m in ns.logs)


def test_write_only_proof_non_compiling_falls_through(tmp_path):
    p = tmp_path / "a.py"
    p.write_text("def (:\n")
    ns = _ns()
    out = {"ok": True, "trajectory": [_w("fs_write", p)]}
    assert ags.agent_stop_check(ns, out, "napravi fajl", "s") == ""
    assert len(ns.hooks) == 1
    assert not any("WRITE_ONLY_PROOF_V1" in m for m in ns.logs)


def test_write_only_proof_missing_file_falls_through(tmp_path):
    ns = _ns()
    out = {"ok": True, "trajectory": [_w("fs_edit", tmp_path / "nope.py")]}
    assert ags.agent_stop_check(ns, out, "napravi fajl", "s") == ""
    assert len(ns.hooks) == 1


def test_write_only_proof_skipped_when_tests_asked_or_repo_loop(tmp_path):
    p = tmp_path / "a.py"
    p.write_text("x = 1\n")
    out = {"ok": True, "trajectory": [_w("fs_write", p)]}
    ns = _ns()
    ags.agent_stop_check(ns, out, "pokreni pytest", "s")
    assert len(ns.hooks) == 1
    ns = _ns(repo_loop=lambda t, tr: True)
    ags.agent_stop_check(ns, out, "napravi fajl", "s")
    assert len(ns.hooks) == 1


# (4)
def test_app_build_stop_ok(monkeypatch, tmp_path):
    _fake_mod(monkeypatch, "gama_turnplan", classify=lambda text, sid="": {"artifact": "app"})
    p = tmp_path / "app.py"
    p.write_text("print(1)\n")
    ns = _ns(repo_loop=lambda t, tr: True)  # bypass WRITE_ONLY_PROOF
    out = {"ok": True, "trajectory": [_w("fs_write", p), {"tool": "run", "ok": True}]}
    assert ags.agent_stop_check(ns, out, "build app", "s") == ""
    assert ns.hooks == []
    assert any("APP_BUILD_STOP_OK_V1" in m for m in ns.logs)


def test_app_build_no_check_after_edit_falls_through(monkeypatch, tmp_path):
    _fake_mod(monkeypatch, "gama_turnplan", classify=lambda text, sid="": {"artifact": "app"})
    p = tmp_path / "app.py"
    p.write_text("print(1)\n")
    ns = _ns(repo_loop=lambda t, tr: True)
    out = {"ok": True, "trajectory": [{"tool": "run", "ok": True}, _w("fs_write", p)]}
    assert ags.agent_stop_check(ns, out, "build app", "s") == ""
    assert len(ns.hooks) == 1


def test_app_build_empty_file_falls_through(monkeypatch, tmp_path):
    _fake_mod(monkeypatch, "gama_turnplan", classify=lambda text, sid="": {"artifact": "app"})
    p = tmp_path / "app.py"
    p.write_text("")
    ns = _ns(repo_loop=lambda t, tr: True)
    out = {"ok": True, "trajectory": [_w("fs_write", p), {"tool": "run", "ok": True}]}
    ags.agent_stop_check(ns, out, "build app", "s")
    assert len(ns.hooks) == 1


# (5)
@pytest.mark.parametrize("name", ["r.md", "d.json"])
def test_doc_deliverable_verified(tmp_path, name):
    p = tmp_path / name
    p.write_text("{}\n")
    tls = _TLS()
    ns = _ns(tls=tls)
    out = {"ok": True, "trajectory": [_w("fs_write", p), {"tool": "fs_read", "ok": True}]}
    assert ags.agent_stop_check(ns, out, "napisi", "s") == ""
    assert tls.skip_bad is True
    assert ns.hooks == []
    assert any("DOC_DELIVERABLE_VERIFY_V1" in m for m in ns.logs)


def test_doc_deliverable_without_check_falls_through(tmp_path):
    p = tmp_path / "r.md"
    p.write_text("hi\n")
    ns = _ns()
    out = {"ok": True, "trajectory": [_w("fs_write", p)]}
    ags.agent_stop_check(ns, out, "napisi", "s")
    assert len(ns.hooks) == 1


# (6)
@pytest.mark.parametrize("v", ["0", "false", "off", "no", " OFF "])
def test_env_disables_hook(monkeypatch, v):
    monkeypatch.setenv("GAMA_AGENT_STOP_HOOK", v)
    ns = _ns(hook_result={"blocked": True, "reason": "x"})
    assert ags.agent_stop_check(ns, {"ok": True}, "t", "s") == ""
    assert ns.hooks == []


# (7)
def test_claim_verified_proceeds_to_hook(monkeypatch):
    _cv(monkeypatch, {"verified": True, "last_edit": 0, "last_test": 1})
    ns = _ns()
    assert ags.agent_stop_check(ns, {"ok": True, "trajectory": []}, "t", "s") == ""
    assert len(ns.hooks) == 1


def test_claim_unverified_blocks_with_prefix(monkeypatch):
    _cv(monkeypatch, {"verified": False, "last_edit": 0, "last_test": -1, "reason": "no test"})
    ns = _ns()
    out = {"ok": True, "trajectory": [_w("fs_write", "/nonexistent/zz.py")]}
    assert ags.agent_stop_check(ns, out, "t", "s") == "CLAIM_VERIFY: no test"
    assert ns.hooks == []


def test_claim_unverified_not_ok_does_not_block(monkeypatch):
    _cv(monkeypatch, {"verified": False, "last_edit": 0, "last_test": -1, "reason": "r"})
    ns = _ns()
    assert ags.agent_stop_check(ns, {"ok": False, "trajectory": []}, "t", "s") == ""
    assert len(ns.hooks) == 1


def test_claim_structural_test_run_marks_verified(monkeypatch):
    cv = _cv(monkeypatch, {"verified": False, "last_edit": 0, "last_test": 1,
                           "test_ok": None, "reason": "r"})
    ns = _ns()
    traj = [_w("fs_write", "/nonexistent/zz.py"),
            {"tool": "test_run", "ok": True, "result": {"rc": 0, "out": "all fine"}}]
    assert ags.agent_stop_check(ns, {"ok": True, "trajectory": traj}, "t", "s") == ""
    assert cv["verified"] is True
    assert "strukturni" in cv["reason"]
    assert len(ns.hooks) == 1


def test_claim_structural_not_applied_on_failure(monkeypatch):
    cv = _cv(monkeypatch, {"verified": False, "last_edit": 0, "last_test": 1,
                           "test_ok": None, "reason": "r"})
    ns = _ns()
    traj = [_w("fs_write", "/nonexistent/zz.py"),
            {"tool": "test_run", "ok": True, "result": {"rc": 1, "out": "boom"}}]
    assert ags.agent_stop_check(ns, {"ok": True, "trajectory": traj}, "t", "s") == "CLAIM_VERIFY: r"
    assert cv["verified"] is False


def test_claim_verify_script_rc0_returns_empty(monkeypatch):
    _cv(monkeypatch, {"verified": False, "last_edit": 0, "last_test": -1, "reason": "r"})
    ns = _ns()
    traj = [_w("fs_write", "/nonexistent/zz.py"),
            {"tool": "run", "ok": True, "args": {"cmd": "python3 x.py"}, "result": {"rc": 0, "out": "ok"}}]
    assert ags.agent_stop_check(ns, {"ok": True, "trajectory": traj}, "t", "s") == ""
    assert ns.hooks == []
    assert any("CLAIM_VERIFY_SCRIPT_V1" in m for m in ns.logs)


def test_claim_verify_script_rc_nonzero_blocks(monkeypatch):
    _cv(monkeypatch, {"verified": False, "last_edit": 0, "last_test": -1, "reason": "r"})
    ns = _ns()
    traj = [_w("fs_write", "/nonexistent/zz.py"),
            {"tool": "run", "ok": True, "args": {"cmd": "python3 x.py"}, "result": {"rc": 2, "out": ""}}]
    assert ags.agent_stop_check(ns, {"ok": True, "trajectory": traj}, "t", "s") == "CLAIM_VERIFY: r"


def test_write_only_compile_returns_empty_and_skip_bad(monkeypatch, tmp_path):
    _cv(monkeypatch, {"verified": False, "last_edit": 0, "last_test": -1, "reason": "r"})
    p = tmp_path / "n.txt"  # .txt: not .py (no PROOF) and no check after edit (no DOC)
    p.write_text("hello\n")
    tls = _TLS()
    ns = _ns(tls=tls)
    out = {"ok": True, "trajectory": [_w("fs_write", p)]}
    assert ags.agent_stop_check(ns, out, "napisi", "s") == ""
    assert tls.skip_bad is True
    assert ns.hooks == []
    assert any("WRITE_ONLY_COMPILE_V1" in m for m in ns.logs)


def test_write_only_compile_not_applied_when_tests_asked(monkeypatch, tmp_path):
    _cv(monkeypatch, {"verified": False, "last_edit": 0, "last_test": -1, "reason": "r"})
    p = tmp_path / "n.txt"
    p.write_text("hello\n")
    ns = _ns()
    out = {"ok": True, "trajectory": [_w("fs_write", p)]}
    assert ags.agent_stop_check(ns, out, "pokreni pytest", "s") == "CLAIM_VERIFY: r"


# (8)
def _gate(monkeypatch, level="bad"):
    _fake_mod(monkeypatch, "gama_uncertainty",
              verdict=lambda traj, text="": {"level": level, "say": "NIJE SIGURNO"})


def test_uncertainty_bad_returns_say(monkeypatch):
    monkeypatch.setenv("GAMA_UNCERTAINTY_GATE", "1")
    _gate(monkeypatch)
    ns = _ns()
    assert ags.agent_stop_check(ns, {"ok": True, "trajectory": []}, "t", "s") == "NIJE SIGURNO"
    assert ns.hooks == []


def test_uncertainty_good_level_falls_to_hook(monkeypatch):
    monkeypatch.setenv("GAMA_UNCERTAINTY_GATE", "1")
    _gate(monkeypatch, "ok")
    ns = _ns()
    assert ags.agent_stop_check(ns, {"ok": True, "trajectory": []}, "t", "s") == ""
    assert len(ns.hooks) == 1


def test_uncertainty_skip_bad_suppresses(monkeypatch):
    monkeypatch.setenv("GAMA_UNCERTAINTY_GATE", "1")
    _gate(monkeypatch)
    ns = _ns(tls=_StickyTLS())
    assert ags.agent_stop_check(ns, {"ok": True, "trajectory": []}, "t", "s") == ""
    assert any("UNCERTAINTY_GATE_V1: preskocen" in m for m in ns.logs)
    assert len(ns.hooks) == 1


def test_uncertainty_env_zero_suppresses(monkeypatch):
    monkeypatch.setenv("GAMA_UNCERTAINTY_GATE", "0")
    _gate(monkeypatch)
    ns = _ns()
    assert ags.agent_stop_check(ns, {"ok": True, "trajectory": []}, "t", "s") == ""
    assert len(ns.hooks) == 1


# (9)
def test_hook_blocked_reason():
    ns = _ns(hook_result={"blocked": True, "reason": " nastavi "})
    out = {"ok": True, "say": "done", "tests": {"n": 1},
           "trajectory": [{"tool": "x", "args": {"path": "/a"}}, {"tool": "y", "args": {"file": "/b"}}]}
    assert ags.agent_stop_check(ns, out, "t", "sid1") == "nastavi"
    ev, payload, tool = ns.hooks[0]
    assert ev == "AgentStop" and tool == ""
    assert payload["sid"] == "sid1" and payload["ok"] is True and payload["say"] == "done"
    assert payload["touched"] == ["/a", "/b"] and payload["tests"] == {"n": 1}
    assert payload["cwd"] == os.getcwd()


def test_hook_blocked_context_fallback():
    ns = _ns(hook_result={"blocked": True, "reason": "", "context": ["a", "b"]})
    assert ags.agent_stop_check(ns, {"ok": True}, "t", "s") == "a | b"


def test_hook_blocked_without_reason_or_context_returns_empty():
    ns = _ns(hook_result={"blocked": True})
    assert ags.agent_stop_check(ns, {"ok": True}, "t", "s") == ""


def test_hook_unblocked_returns_empty():
    ns = _ns(hook_result={"blocked": False, "reason": "ignored"})
    assert ags.agent_stop_check(ns, {"ok": True}, "t", "s") == ""
    assert any("GATE_PROBE" in m for m in ns.logs)


def test_hook_exception_returns_empty():
    ns = _ns()

    def boom(*a, **k):
        raise RuntimeError("x")

    ns._run_hooks = boom
    assert ags.agent_stop_check(ns, {"ok": True}, "t", "s") == ""
    assert any("AGENT_STOP_HOOK_V1 skip" in m for m in ns.logs)


# (10)
def test_wrapper_delegates_to_core(monkeypatch):
    calls = []

    def fake(h, out, text, sid):
        calls.append((h, out, text, sid))
        return "SENTINEL"

    monkeypatch.setattr(g, "_agent_stop_check_core", fake)
    o = {"ok": True}
    assert g._agent_stop_check(o, "txt", "sid") == "SENTINEL"
    assert len(calls) == 1
    assert calls[0][0] is sys.modules[g.__name__]
    assert calls[0][1] is o and calls[0][2:] == ("txt", "sid")


def test_wrapper_uses_live_harness_context(monkeypatch):
    monkeypatch.setattr(g, "_harbor_bridge_active", lambda sid: True)
    assert g._agent_stop_check({"ok": True}, "t", "s") == ""
    seen = []
    monkeypatch.setattr(g, "_harbor_bridge_active", lambda sid: False)
    monkeypatch.setattr(g, "_run_hooks",
                        lambda ev, p, tool="": seen.append(ev) or {"blocked": True, "reason": "live"})
    monkeypatch.setattr(g, "log", lambda m: None)
    _fake_mod(monkeypatch, "gama_uncertainty", verdict=lambda t, text="": {"level": "ok"})
    assert g._agent_stop_check({"ok": True, "trajectory": []}, "t", "s") == "live"
    assert seen == ["AgentStop"]
