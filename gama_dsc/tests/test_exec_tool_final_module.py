"""Offline characterization tests for gama_exec_tool_final and the harness wrapper."""
import os
import sys
import threading
import types

import pytest

import gama_exec_tool_final as etf
import gama_harness as g
import gama_sigil_guard as sigil


class _Cur:
    def __init__(self, v="sid1"):
        self.v = v

    def get(self):
        return self.v


class _Ledger:
    def __init__(self, sig=True, require=False):
        self.records = []
        self.require_signature = require
        self.sig = sig

    def record(self, name, args, r, ok, status, elapsed_ms, extra):
        rec = {"name": name, "ok": ok, "status": status, "extra": extra,
               "signature": {"sig": "s"} if self.sig else {}}
        self.records.append(rec)
        return rec

    def compact(self, rec):
        return {"status": rec["status"]}


def _ns(**kw):
    calls = []
    led = _Ledger()
    h = types.SimpleNamespace(
        calls=calls, led=led,
        _CUR_SID_V=_Cur("sid1"),
        _GTL_WRAPPED_EXEC=lambda n, a: {"ok": True, "out": "done"},
        _MUTATING={"fs_write", "fs_edit", "shell"},
        _ORIG_EXEC_TOOL=lambda n, a: {"ok": True, "count": 0},
        _ci_status=lambda a: {"ok": True, "tool": "ci"},
        _ct_tool_changes=lambda a: {"ok": True, "tool": "changes"},
        _cur_sid_any=lambda: "sid1",
        _deadline_hit=lambda sid: False,
        _debug_run=lambda a: {"ok": True, "tool": "dbg"},
        _get_cur_decision=lambda: None,
        _gtl_ledger=lambda: led,
        _idem_check=lambda sid, n, a: None,
        _idem_store=lambda sid, n, a, r: calls.append(("store", n)),
        _jr_append=lambda *a: calls.append(("jr", a[1], a[2])),
        _read_before_edit=lambda n, a: None,
        _read_hash_set=lambda sid, p: calls.append(("hash_set", p)),
        _read_hash_stale=lambda sid, p: False,
        _schema_check=lambda n, a: None,
        _superadmin=lambda sid: False,
        _tool_diff_hunks=lambda a: {"ok": True, "tool": "hunks"},
        _tool_pty=lambda a: {"ok": True, "tool": "pty"},
        _tool_watch=lambda a: {"ok": True, "tool": "watch"},
        _view_gate=lambda n, a: None,
        emit_event=lambda e: calls.append(("event", e)),
        log=lambda *a, **k: calls.append(("log", a[0])),
        os=os, threading=threading,
    )
    for k, v in kw.items():
        setattr(h, k, v)
    return h


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for k in ("SIGIL_GUARD_ENFORCE", "GAMA_LIVE_SHADOW", "GAMA_LIVE_SHADOW_TOOLS",
              "GAMA_POSTEDIT_DIAG_SYNC"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GAMA_CLAIM_VERIFY_LIVE", "0")
    monkeypatch.setattr(sigil, "authorize", lambda *a, **k: None)


def test_basic_dispatch_adds_receipt_and_journal():
    h = _ns()
    r = etf.exec_tool_final(h, "echo", {"x": 1})
    assert r["ok"] and r["out"] == "done"
    assert r["_gtl_receipt"] == {"status": "ok"}
    assert ("store", "echo") in h.calls and ("jr", "echo", True) in h.calls


def test_read_before_edit_gate_short_circuits():
    h = _ns(_read_before_edit=lambda n, a: {"ok": False, "gate": "rbe"})
    assert etf.exec_tool_final(h, "fs_edit", {}) == {"ok": False, "gate": "rbe"}
    assert not h.calls


def test_read_before_edit_exception_ignored():
    def boom(n, a):
        raise RuntimeError("x")
    h = _ns(_read_before_edit=boom)
    assert etf.exec_tool_final(h, "echo", {})["ok"]


def test_view_gate_short_circuits_and_exception_ignored():
    h = _ns(_view_gate=lambda n, a: {"ok": False, "gate": "view"})
    assert etf.exec_tool_final(h, "echo", {})["gate"] == "view"

    def boom(n, a):
        raise RuntimeError
    assert etf.exec_tool_final(_ns(_view_gate=boom), "echo", {})["ok"]


@pytest.mark.parametrize("name,tool", [
    ("changes", "changes"), ("diff_hunks", "hunks"), ("ci_status", "ci"),
    ("debug_run", "dbg"), ("pty", "pty"), ("watch", "watch")])
def test_builtin_tool_hooks(name, tool):
    h = _ns(_GTL_WRAPPED_EXEC=lambda n, a: pytest.fail("must not dispatch"))
    assert etf.exec_tool_final(h, name, {}) == {"ok": True, "tool": tool}


def test_builtin_hook_non_dict_args_become_empty_dict():
    seen = []
    h = _ns(_ct_tool_changes=lambda a: seen.append(a) or {"ok": True})
    etf.exec_tool_final(h, "changes", "bad")
    assert seen == [{}]


def test_deadline_blocks_mutating_only():
    h = _ns(_deadline_hit=lambda sid: True)
    r = etf.exec_tool_final(h, "fs_write", {})
    assert r["blocked"] == "deadline" and r["ok"] is False
    assert etf.exec_tool_final(h, "echo", {})["ok"]


def test_sigil_denied_blocks(monkeypatch):
    monkeypatch.setattr(sigil, "authorize", lambda *a, **k: {"denied": True, "err": "nope"})
    r = etf.exec_tool_final(_ns(), "echo", {})
    assert r["blocked"] == "sigil" and r["err"] == "nope"


def test_sigil_denied_superadmin_bypass(monkeypatch):
    monkeypatch.setattr(sigil, "authorize", lambda *a, **k: {"denied": True, "err": "nope"})
    h = _ns(_superadmin=lambda sid: True)
    r = etf.exec_tool_final(h, "echo", {})
    assert r["ok"] and "_sigil" not in r
    assert any(c[0] == "log" and "SUPERADMIN_AUDIT_V1" in c[1] for c in h.calls)


def test_sigil_exception_enforce_fail_closed(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(sigil, "authorize", boom)
    assert etf.exec_tool_final(_ns(), "echo", {})["ok"]
    monkeypatch.setenv("SIGIL_GUARD_ENFORCE", "1")
    r = etf.exec_tool_final(_ns(), "echo", {})
    assert r["blocked"] == "sigil" and "down" in r["err"]


def test_sigil_record_attached(monkeypatch):
    monkeypatch.setattr(sigil, "authorize", lambda *a, **k: {"ctx": 1})
    monkeypatch.setattr(sigil, "record", lambda ctx, res, ok: {
        "receipt": {"receipt_id": "rid"}, "receipt_hash": "rh", "verified": True})
    r = etf.exec_tool_final(_ns(), "echo", {})
    assert r["_sigil"]["receipt_id"] == "rid" and r["_sigil"]["receipt_hash"] == "rh"


def test_sigil_record_error_sets_sigil_error(monkeypatch):
    monkeypatch.setattr(sigil, "authorize", lambda *a, **k: {"ctx": 1})

    def boom(*a, **k):
        raise RuntimeError("rec")
    monkeypatch.setattr(sigil, "record", boom)
    r = etf.exec_tool_final(_ns(), "echo", {})
    assert r["_sigil_error"] == "rec"


def test_schema_check_blocks():
    h = _ns(_schema_check=lambda n, a: {"ok": False, "err": "bad schema"})
    r = etf.exec_tool_final(h, "echo", {})
    assert r == {"ok": False, "err": "bad schema"}


def test_schema_check_exception_logged_and_continues():
    def boom(n, a):
        raise ValueError("s")
    h = _ns(_schema_check=boom)
    assert etf.exec_tool_final(h, "echo", {})["ok"]
    assert any(c[0] == "log" and "SCHEMA_ARGS_V1 skip" in c[1] for c in h.calls)


def test_stale_read_blocks_unless_force(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("x")
    h = _ns(_read_hash_stale=lambda sid, path: True)
    r = etf.exec_tool_final(h, "fs_write", {"path": str(p)})
    assert r["gate"] == "stale_read" and r["ok"] is False
    r = etf.exec_tool_final(h, "fs_write", {"path": str(p), "force": True})
    assert r["ok"]


def test_stale_read_skips_missing_file(tmp_path):
    h = _ns(_read_hash_stale=lambda sid, path: True)
    assert etf.exec_tool_final(h, "fs_write", {"path": str(tmp_path / "no")})["ok"]


def test_idempotent_hit_skips_dispatch_and_store():
    h = _ns(_idem_check=lambda sid, n, a: {"ok": True, "out": "cached"},
            _GTL_WRAPPED_EXEC=lambda n, a: pytest.fail("no dispatch"))
    r = etf.exec_tool_final(h, "echo", {})
    assert r["out"] == "cached"
    assert ("store", "echo") not in h.calls


def test_read_hash_set_after_successful_read(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("x")
    h = _ns()
    etf.exec_tool_final(h, "fs_read", {"path": str(p)})
    assert ("hash_set", str(p)) in h.calls


def test_read_hash_not_set_on_failure(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("x")
    h = _ns(_GTL_WRAPPED_EXEC=lambda n, a: {"ok": False, "err": "e"})
    r = etf.exec_tool_final(h, "fs_read", {"path": str(p)})
    assert not any(c[0] == "hash_set" for c in h.calls)
    assert r["_gtl_receipt"] == {"status": "error"}


def test_exec_exception_wrapped():
    def boom(n, a):
        raise RuntimeError("kaboom")
    r = etf.exec_tool_final(_ns(_GTL_WRAPPED_EXEC=boom), "echo", {})
    assert r["ok"] is False and r["err"] == "exec_exception:kaboom" and r["tool"] == "echo"


def test_jr_append_failure_ignored():
    def boom(*a):
        raise RuntimeError
    assert etf.exec_tool_final(_ns(_jr_append=boom), "echo", {})["ok"]


def test_live_shadow_wraps_real_call(monkeypatch):
    import gama_live_shadow as ls
    seen = []

    def shadow(name, args, fn):
        seen.append(name)
        return fn()
    monkeypatch.setattr(ls, "shadow_exec", shadow)
    monkeypatch.setenv("GAMA_LIVE_SHADOW", "1")
    monkeypatch.setenv("GAMA_LIVE_SHADOW_TOOLS", "echo")
    assert etf.exec_tool_final(_ns(), "echo", {})["ok"]
    assert seen == ["echo"]
    seen.clear()
    etf.exec_tool_final(_ns(), "other", {})
    assert seen == []


@pytest.mark.parametrize("res,status", [
    ({"ok": False, "blocked": "x"}, "blocked"),
    ({"ok": False, "denied": "x"}, "denied"),
    ({"ok": False}, "error"),
    ({"ok": True}, "ok")])
def test_gtl_status_mapping(res, status):
    h = _ns(_GTL_WRAPPED_EXEC=lambda n, a: dict(res))
    etf.exec_tool_final(h, "echo", {})
    assert h.led.records[0]["status"] == status


def test_gtl_receipt_not_duplicated():
    h = _ns(_GTL_WRAPPED_EXEC=lambda n, a: {"ok": True, "_gtl_receipt": {"pre": 1}})
    r = etf.exec_tool_final(h, "echo", {})
    assert r["_gtl_receipt"] == {"pre": 1} and not h.led.records


def test_gtl_signature_required_fails_result():
    h = _ns()
    h.led.require_signature = True
    h.led.sig = False
    r = etf.exec_tool_final(h, "echo", {})
    assert r["ok"] is False and r["gtl_error"] == "signing_required"


def test_gtl_ledger_error_logged_result_kept():
    def boom():
        raise RuntimeError("led")
    h = _ns(_gtl_ledger=boom)
    r = etf.exec_tool_final(h, "echo", {})
    assert r["ok"] and "_gtl_receipt" not in r
    assert any(c[0] == "log" and "GTL_RECEIPT_V1" in c[1] for c in h.calls)


def test_gtl_artifact_extra_for_file_writes(tmp_path):
    p = tmp_path / "f.txt"
    p.write_text("hello")
    h = _ns()
    etf.exec_tool_final(h, "fs_write", {"path": str(p)})
    art = h.led.records[0]["extra"]["artifact"]
    assert art["path"] == str(p) and art["bytes"] == 5 and len(art["sha256"]) == 32


def test_decision_gate3_blocks_unverified(monkeypatch):
    import gama_decision_l0 as D
    monkeypatch.setattr(D, "verify_evidence", lambda d, n, r: {
        "verified": False, "reasons": ["missing"], "receipt_hash": "rh"})
    h = _ns(_get_cur_decision=lambda: {"decision_id": "d1", "decision_hash": "dh"})
    r = etf.exec_tool_final(h, "echo", {})
    assert r["ok"] is False and r["blocked"] == "bh_decision_gate3"
    assert r["reason"] == "Gate3: missing" and r["verified"] is False
    ex = h.led.records[0]["extra"]
    assert h.led.records[0]["status"] == "blocked"
    assert ex["decision_id"] == "d1" and ex["evidence_receipt_hash"] == "rh"
    assert ex["evidence_verified"] is False


def test_decision_verified_keeps_ok(monkeypatch):
    import gama_decision_l0 as D
    monkeypatch.setattr(D, "verify_evidence", lambda d, n, r: {"verified": True, "receipt_hash": "rh"})
    h = _ns(_get_cur_decision=lambda: {"decision_id": "d1"})
    r = etf.exec_tool_final(h, "echo", {})
    assert r["ok"] and h.led.records[0]["extra"]["evidence_verified"] is True


def test_claim_verify_attached(monkeypatch):
    import gama_claim_verify as C
    monkeypatch.setenv("GAMA_CLAIM_VERIFY_LIVE", "1")
    monkeypatch.setattr(C, "verify_claim", lambda ev, ok: {"verified": True, "reason": "fine"})
    r = etf.exec_tool_final(_ns(), "shell", {})
    assert r["_claim"] == {"verified": True, "reason": "fine"}
    r = etf.exec_tool_final(_ns(), "echo", {})
    assert "_claim" not in r


def test_claim_verify_exception_ignored(monkeypatch):
    import gama_claim_verify as C
    monkeypatch.setenv("GAMA_CLAIM_VERIFY_LIVE", "1")

    def boom(*a, **k):
        raise RuntimeError
    monkeypatch.setattr(C, "verify_claim", boom)
    assert etf.exec_tool_final(_ns(), "shell", {})["ok"]


def test_postedit_diag_sync_uses_orig_exec(tmp_path, monkeypatch):
    p = tmp_path / "m.py"
    p.write_text("x=1\n")
    monkeypatch.setenv("GAMA_POSTEDIT_DIAG_SYNC", "1")
    seen = []

    def orig(n, a):
        seen.append((n, a))
        return {"ok": True, "count": 2, "errors": 1, "warnings": 1, "items": list(range(9))}
    h = _ns(_ORIG_EXEC_TOOL=orig)
    r = etf.exec_tool_final(h, "fs_write", {"path": str(p)})
    assert seen == [("lsp_diagnostics", {"file": str(p), "timeout": 20})]
    assert r["diag"]["count"] == 2 and len(r["diag"]["items"]) == 5
    assert "2 problema" in r["hint"]


def test_postedit_diag_disabled_or_non_code(tmp_path, monkeypatch):
    p = tmp_path / "m.txt"
    p.write_text("x")
    monkeypatch.setenv("GAMA_POSTEDIT_DIAG_SYNC", "1")
    h = _ns(_ORIG_EXEC_TOOL=lambda n, a: pytest.fail("no diag"))
    assert "diag" not in etf.exec_tool_final(h, "fs_write", {"path": str(p)})
    q = tmp_path / "m.py"
    q.write_text("x")
    monkeypatch.setenv("GAMA_POSTEDIT_DIAG", "0")
    assert "diag" not in etf.exec_tool_final(h, "fs_write", {"path": str(q)})


def test_postedit_diag_async_emits_event(tmp_path):
    p = tmp_path / "m.py"
    p.write_text("x=1\n")
    done = threading.Event()
    h = _ns(_ORIG_EXEC_TOOL=lambda n, a: {"ok": True, "count": 3, "errors": 3, "items": [1]})
    h.emit_event = lambda e: (h.calls.append(("event", e)), done.set())
    r = etf.exec_tool_final(h, "fs_edit", {"path": str(p)})
    assert "diag" not in r
    assert done.wait(5)
    ev = [c[1] for c in h.calls if c[0] == "event"][0]
    assert ev["type"] == "diag" and ev["count"] == 3 and ev["sid"] == "sid1"


def test_postedit_diag_sync_orig_exception_ignored(tmp_path, monkeypatch):
    p = tmp_path / "m.py"
    p.write_text("x")
    monkeypatch.setenv("GAMA_POSTEDIT_DIAG_SYNC", "1")

    def boom(n, a):
        raise RuntimeError
    r = etf.exec_tool_final(_ns(_ORIG_EXEC_TOOL=boom), "fs_write", {"path": str(p)})
    assert r["ok"] and "diag" not in r


def test_harness_wrapper_delegates(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_exec_tool_final_core",
                        lambda mod, n, a: seen.append((mod, n, a)) or "R")
    assert g._exec_tool_final("echo", {"a": 1}) == "R"
    assert seen == [(sys.modules[g.__name__], "echo", {"a": 1})]


def test_harness_wrapper_uses_module_function():
    assert g._exec_tool_final_core is etf.exec_tool_final
