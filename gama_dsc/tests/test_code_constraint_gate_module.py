"""Offline characterization tests for gama_code_constraint_gate and its harness wrapper."""
import inspect
import os
import types

import gama_code_constraint_gate as mod
import gama_harness as g


def make_h(*, mode="enforce", wants=None, target=None, original=None,
           checked=([], []), logs=None, gate_fail=None):
    calls = []
    logs = [] if logs is None else logs

    def cc_mode():
        calls.append(("mode",))
        return mode() if callable(mode) else mode

    def cc_wants(text):
        calls.append(("wants", text))
        return wants(text) if callable(wants) else (set() if wants is None else wants)

    def cc_target(sid, out, since):
        calls.append(("target", sid, out, since))
        return target(sid, out, since) if callable(target) else target

    def cc_original(sid, path, out):
        calls.append(("original", sid, path, out))
        return original(sid, path, out) if callable(original) else (None, "unknown")

    def cc_check(old, new, text, requested):
        calls.append(("check", old, new, text, requested))
        return checked() if callable(checked) else checked

    def fail(out, name):
        calls.append(("gate_fail", out, name))
        return gate_fail(out, name) if callable(gate_fail) else gate_fail

    return types.SimpleNamespace(
        _cc_check_source=cc_check,
        _cc_mode=cc_mode,
        _cc_original_source=cc_original,
        _cc_target_py=cc_target,
        _cc_wants=cc_wants,
        _gate_fail=fail,
        log=lambda message, level="info": logs.append((message, level)),
        os=os,
        calls=calls,
        logs=logs,
    )


def test_extracted_signature_is_exact():
    sig = inspect.signature(mod.code_constraint_gate)
    assert list(sig.parameters) == ["harness", "text", "out", "sid", "since"]
    assert sig.parameters["sid"].default is None
    assert sig.parameters["since"].default is None


def test_success_reads_target_and_records_sorted_request(tmp_path):
    path = tmp_path / "changed.py"
    path.write_text("new source\n", encoding="utf-8")
    old_out = {"say": "done"}
    h = make_h(target=str(path), original=lambda sid, p, out: ("old source", "session_read"),
               wants={"z rule", "a rule"})

    assert mod.code_constraint_gate(h, "request", old_out, "sid-1", 12.5) is None
    assert old_out == {
        "say": "done",
        "code_constraint": {
            "mode": "enforce", "file": str(path), "origin": "session_read",
            "requested": ["a rule", "z rule"], "problems": [], "warnings": [],
        },
    }
    assert ("target", "sid-1", old_out, 12.5) in h.calls
    assert h.calls[-1] == ("check", "old source", "new source\n", "request",
                           {"z rule", "a rule"})
    assert h.logs == []


def test_text_out_sid_since_are_forwarded_without_coercion(tmp_path):
    path = tmp_path / "x.py"
    path.write_text("x = 1", encoding="utf-8")
    text = object()
    out = {}
    h = make_h(target=str(path), wants={"rule"})
    mod.code_constraint_gate(h, text, out, sid=0, since=False)
    assert ("wants", text) in h.calls
    assert ("target", 0, out, False) in h.calls
    assert h.calls[-1][3] is text


def test_early_returns_cover_mode_out_wants_and_target(tmp_path):
    path = tmp_path / "x.py"
    path.write_text("x", encoding="utf-8")
    cases = [
        (make_h(mode="off", wants={"rule"}, target=str(path)), "txt", {}, [("mode",)]),
        (make_h(wants={"rule"}, target=str(path)), "txt", [], [("mode",)]),
        (make_h(wants=set(), target=str(path)), "txt", {}, [("mode",), ("wants", "txt")]),
        (make_h(wants={"rule"}, target=None), "txt", {}, [("mode",), ("wants", "txt"),
                                                           ("target", None, {}, None)]),
    ]
    for h, text, out, expected_calls in cases:
        assert mod.code_constraint_gate(h, text, out) is None
        assert h.calls == expected_calls


def test_target_read_error_is_silent(tmp_path):
    h = make_h(wants={"rule"}, target=str(tmp_path))
    out = {}
    assert mod.code_constraint_gate(h, "txt", out) is None
    assert out == {}
    assert h.logs == []
    assert not any(call[0] in {"original", "check", "gate_fail"} for call in h.calls)


def test_warning_mutates_say_and_logs_without_enforcing(tmp_path):
    path = tmp_path / "warn.py"
    path.write_text("new", encoding="utf-8")
    out = {"say": "existing"}
    h = make_h(mode="warn", wants={"rule"}, target=str(path),
               original=lambda sid, p, out: ("old", "git_head"),
               checked=(['problem'], ['warning']))
    mod.code_constraint_gate(h, "txt", out, sid="s")
    assert out["say"] == "existing\n\n⚠️ Provjera: problem\n⚠️ Provjera: warning"
    assert "ok" not in out
    assert out["code_constraint"] == {
        "mode": "warn", "file": str(path), "origin": "git_head", "requested": ["rule"],
        "problems": ["problem"], "warnings": ["warning"],
    }
    assert h.logs == [("CODE_CONSTRAINT_GATE_V1 sid=s file=warn.py mode=warn origin=git_head problems=problem", "info")]
    assert not any(c[0] == "gate_fail" for c in h.calls)


def test_enforce_problem_sets_failure_and_preserves_verify_fields(tmp_path):
    path = tmp_path / "bad.py"
    path.write_text("new", encoding="utf-8")
    out = {"verify": {"evidence": "kept"}, "say": ""}
    h = make_h(wants={"rule"}, target=str(path), checked=(['not met'], []),
               original=("old", "unknown"), gate_fail="ignored return")
    mod.code_constraint_gate(h, "txt", out, sid="s")
    assert out["ok"] is False
    assert out["verified"] is False
    assert out["verify"] == {"evidence": "kept", "verdict": "failed", "reason": "code_constraint_unmet"}
    assert out["code_constraint"]["problems"] == ["not met"]
    assert out["say"] == "⚠️ Provjera: not met"
    assert h.logs[0][0].startswith("CODE_CONSTRAINT_GATE_V1 sid=s file=bad.py")


def test_syntax_warning_calls_gate_fail_and_sets_gate_shape(tmp_path):
    path = tmp_path / "syntax.py"
    path.write_text("new", encoding="utf-8")
    out = {"say": "already"}
    h = make_h(wants={"rule"}, target=str(path), checked=([], ["kod se ne moze parsirati (x)"]),
               gate_fail=lambda result, name: {"return": "ignored"})
    mod.code_constraint_gate(h, "txt", out, sid="s")
    assert out["ok"] is False
    assert out["gate"] == "py_syntax_error"
    assert out["verified"] is False
    assert [(c[0], c[2]) for c in h.calls if c[0] == "gate_fail"] == [("gate_fail", "py_syntax_error")]
    assert out["code_constraint"]["warnings"] == ["kod se ne moze parsirati (x)"]


def test_dependency_errors_are_logged_and_swallowed(tmp_path):
    path = tmp_path / "dependency.py"
    path.write_text("new", encoding="utf-8")
    for dependency in ("mode", "wants", "target", "original", "check"):
        def boom(*args, **kwargs):
            raise RuntimeError(dependency)

        h = make_h(wants={"rule"}, target=str(path),
                   original=lambda sid, p, out: ("old", "x"), checked=([], []))
        if dependency == "mode":
            h._cc_mode = boom
        elif dependency == "wants":
            h._cc_wants = boom
        elif dependency == "target":
            h._cc_target_py = boom
        elif dependency == "original":
            h._cc_original_source = boom
        else:
            h._cc_check_source = boom
        # A target that is not a file is sufficient because only the selected
        # dependency is expected to be reached before the exception.
        assert mod.code_constraint_gate(h, "txt", {}) is None
        assert h.logs == [("CODE_CONSTRAINT_GATE_V1 skip: %s" % dependency, "warn")]


def test_harness_wrapper_defaults_and_keyword_forwarding(monkeypatch):
    calls = []

    def fake(harness, text, out, sid=None, since=None):
        calls.append((harness, text, out, sid, since))
        return {"result": len(calls)}

    monkeypatch.setattr(g, "_code_constraint_gate_core", fake)
    out = {"x": 1}
    assert g._code_constraint_gate("a", out) == {"result": 1}
    assert g._code_constraint_gate("b", out, "sid-2", 4) == {"result": 2}
    assert g._code_constraint_gate("c", out, sid="sid-3", since=5) == {"result": 3}
    assert calls == [
        (g, "a", out, None, None),
        (g, "b", out, "sid-2", 4),
        (g, "c", out, "sid-3", 5),
    ]
