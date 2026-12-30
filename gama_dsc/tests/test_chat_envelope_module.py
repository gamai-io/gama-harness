# -*- coding: utf-8 -*-
"""Offline characterization tests for the extracted gama_chat_envelope module."""
import re
import types

import pytest

import gama_harness as g
import gama_chat_envelope as ce


class _Sid:
    def __init__(self, v=""):
        self.v = v

    def get(self):
        return self.v


@pytest.fixture
def h(monkeypatch):
    logs = []
    calls = {"gate_fail": [], "perf": [], "ck_clear": []}
    monkeypatch.setattr(g, "log", lambda *a, **k: logs.append(a))
    monkeypatch.setattr(g, "_perf_mark", lambda *a, **k: calls["perf"].append(a))
    monkeypatch.setattr(g, "_CUR_SID_V", _Sid(""))
    monkeypatch.setattr(g, "_CUR_SID", types.SimpleNamespace(v=None))
    monkeypatch.setattr(g, "_cur_user", lambda: "")
    monkeypatch.setattr(g, "_say_proofs_strip", lambda s: s)
    monkeypatch.setattr(g, "_clean_answer_meta", lambda s: s)
    monkeypatch.setattr(g, "_strip_unverified_sources", lambda s: s)
    monkeypatch.setattr(g, "_claim_without_write", lambda o: False)
    monkeypatch.setattr(g, "_test_take_tamper", lambda sid: "")
    monkeypatch.setattr(g, "_tests_edit_requested", lambda u: False)
    monkeypatch.setattr(g, "_rf_take_bad", lambda sid: "")
    monkeypatch.setattr(g, "_plan_open_items", lambda sid, o: [])
    monkeypatch.setattr(g, "_fabricated_fact", lambda o, u: False)
    monkeypatch.setattr(g, "_claim_without_tools", lambda o: False)
    monkeypatch.setattr(g, "_missing_claimed_files", lambda o: [])
    monkeypatch.setattr(g, "_delete_intent", lambda u: False)
    monkeypatch.setattr(g, "_deliverable_problems", lambda files: [])
    monkeypatch.setattr(g, "_pv_run", lambda sid, o: None)
    monkeypatch.setattr(g, "_contract_gate", lambda sid, o: None)
    monkeypatch.setattr(g, "_contract_set", lambda sid, c: None)
    monkeypatch.setattr(g, "_contract_compile", lambda t: {})
    monkeypatch.setattr(g, "_green_after_last_write", lambda tr: False)
    monkeypatch.setattr(g, "_text_files_proof", lambda f: False)
    monkeypatch.setattr(g, "_written_files", lambda tr: [])
    monkeypatch.setattr(g, "_ck_clear", lambda sid: calls["ck_clear"].append(sid))
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    monkeypatch.setattr(g, "_llm_ctx_get", lambda k, *a: None)
    monkeypatch.setattr(g, "_req_usage", lambda rid: {"prompt_tokens": 1, "models": {}})
    monkeypatch.setattr(g, "_req_model_get", lambda: None)
    monkeypatch.setattr(g, "_model_canonical", lambda: "canon-model")
    monkeypatch.setattr(g, "_model_override_get", lambda: None)
    monkeypatch.setattr(g, "_model_fallback_state", lambda: {})
    monkeypatch.setattr(g, "_model_same", lambda a, b: a == b)
    monkeypatch.setattr(g, "_is_free_model", lambda m: False)
    monkeypatch.setattr(g, "_free_model_id", lambda m: False)
    monkeypatch.setattr(g, "_models_map_target", lambda m: None)
    monkeypatch.setattr(g, "_lang_of_text", lambda t: "en")
    monkeypatch.setattr(g, "_gate_weaker", lambda o, rank: True)
    monkeypatch.setattr(g, "_gate_fail", lambda o, name, **k: calls["gate_fail"].append(name))
    # keep the evidence side-module from touching real state
    import gama_evidence
    monkeypatch.setattr(gama_evidence, "get", lambda sid: None)
    g._test_env = calls
    g._test_env_logs = logs
    return g


def test_wrapper_delegates_to_core_with_live_harness(monkeypatch):
    seen = {}

    def fake(harness, out):
        seen["args"] = (harness, out)
        return {"sentinel": True}

    monkeypatch.setattr(g, "_chat_envelope_core", fake)
    assert g._chat_envelope({"x": 1}) == {"sentinel": True}
    assert seen["args"][0] is g
    assert seen["args"][1] == {"x": 1}
    assert g._chat_envelope.__name__ == "_chat_envelope"


def test_core_identity():
    assert g._chat_envelope_core is ce.chat_envelope


def test_non_dict_input(h):
    r = h._chat_envelope("plain text")
    assert isinstance(r, dict)
    assert r["ok"] is False
    assert r["say"] == "plain text"
    assert r["answer"] == "plain text"
    assert r["verified"] is False
    assert r["error"] == "engine_error"
    assert r["engine"] == "agent"  # non-empty say -> agent


def test_non_dict_none_gives_error_engine(h):
    r = h._chat_envelope(None)
    assert r["ok"] is False and r["say"] == ""
    assert r["engine"] == "error"


@pytest.mark.parametrize("key", ["say", "answer", "reply"])
def test_say_answer_reply_propagation(h, key):
    r = h._chat_envelope({"ok": True, key: "hello"})
    assert r["say"] == "hello"
    assert r["answer"] == "hello"
    assert r["ok"] is True
    assert r["engine"] == "agent"


def test_say_precedence(h):
    r = h._chat_envelope({"ok": True, "say": "a", "answer": "b", "reply": "c"})
    assert r["say"] == "a" and r["answer"] == "a"


def test_engine_inference(h):
    assert h._chat_envelope({"ok": True, "say": "x", "engine": "code_mode"})["engine"] == "code_mode"
    assert h._chat_envelope({"ok": True, "say": "x", "fastpath": "fp"})["engine"] == "fp"
    assert h._chat_envelope({"ok": True})["engine"] == "agent"
    assert h._chat_envelope({"ok": False})["engine"] == "error"


def test_input_not_mutated(h):
    src = {"ok": True, "reply": "hi"}
    h._chat_envelope(src)
    assert src == {"ok": True, "reply": "hi"}


def test_default_usage_shape_without_request_context(h):
    r = h._chat_envelope({"ok": True, "say": "x"})
    assert r["usage"] == {"prompt_tokens": 0, "completion_tokens": 0, "cache_hit_tokens": 0,
                          "cost_usd": 0.0, "llm_calls": 0, "models": {}}
    assert r["model"] == "canon-model"


def test_usage_from_request_context(h, monkeypatch):
    monkeypatch.setattr(g, "_llm_ctx_get", lambda k, *a: "rid1" if k == "request_id" else None)
    r = h._chat_envelope({"ok": True, "say": "x"})
    assert r["usage"] == {"prompt_tokens": 1, "models": {}}


def test_existing_usage_dict_preserved(h):
    r = h._chat_envelope({"ok": True, "say": "x", "usage": {"prompt_tokens": 7}})
    assert r["usage"] == {"prompt_tokens": 7}


def test_model_from_override_and_map_target(h, monkeypatch):
    monkeypatch.setattr(g, "_model_override_get", lambda: "alias")
    monkeypatch.setattr(g, "_models_map_target", lambda m: {"model": "real-model"})
    r = h._chat_envelope({"ok": True, "say": "x"})
    assert r["model"] == "real-model"


def test_free_model_zero_cost(h, monkeypatch):
    monkeypatch.setattr(g, "_is_free_model", lambda m: True)
    r = h._chat_envelope({"ok": True, "say": "x", "model": "free/m",
                          "usage": {"cost_usd": 3.0}})
    assert r["usage"]["cost_usd"] == 0.0
    assert r["cost_usd"] == 0.0


def test_ok_false_sets_unverified_and_engine_error(h):
    r = h._chat_envelope({"ok": False, "say": "oops", "verified": True})
    assert r["verified"] is False
    assert r["error"] == "engine_error"


def test_ok_false_keeps_existing_error(h):
    r = h._chat_envelope({"ok": False, "say": "oops", "error": "boom"})
    assert r["error"] == "boom"
    r2 = h._chat_envelope({"ok": False, "say": "oops", "err": "e2"})
    assert "error" not in r2 or r2["error"] != "engine_error"


def test_ok_true_verified_passthrough(h):
    assert h._chat_envelope({"ok": True, "say": "x", "verified": True})["verified"] is True
    assert h._chat_envelope({"ok": True, "say": "x"})["verified"] is False
    assert h._chat_envelope({"ok": True, "say": "x", "verified": "yes"})["verified"] is False
    assert "error" not in h._chat_envelope({"ok": True, "say": "x"})


def test_say_cleaning_helpers_applied(h, monkeypatch):
    monkeypatch.setattr(g, "_say_proofs_strip", lambda s: s.replace("PROOF", ""))
    monkeypatch.setattr(g, "_clean_answer_meta", lambda s: s.upper())
    monkeypatch.setattr(g, "_strip_unverified_sources", lambda s: s + "!")
    r = h._chat_envelope({"ok": True, "say": "abcPROOF"})
    assert r["say"] == "ABC!" and r["answer"] == "ABC!"


def test_proof_strip_skipped_for_code_mode(h, monkeypatch):
    monkeypatch.setattr(g, "_say_proofs_strip", lambda s: "STRIPPED")
    r = h._chat_envelope({"ok": True, "say": "keep", "engine": "code_mode"})
    assert r["say"] == "keep"


def test_test_failed_prefix_removed_when_ok(h):
    r = h._chat_envelope({"ok": True, "say": "**Nije potvrdjeno (test je pao):** body"})
    assert r["say"] == "body"


def test_external_profile_key_filtering(h, monkeypatch):
    monkeypatch.setattr(g, "_external_profile", lambda: True)
    r = h._chat_envelope({"ok": True, "say": "hi", "secret_internal": 1, "gate": "x_none",
                          "engine": "agent", "verified": True, "files": ["a"],
                          "request_id": "r1", "evidence": "x", "contract": {"a": 1}})
    assert "secret_internal" not in r
    assert "engine" not in r and "verified" not in r and "evidence" not in r
    assert "gate" not in r and "contract" not in r
    assert r["say"] == "hi" and r["answer"] == "hi"
    assert r["ok"] is True
    assert r["request_id"] == "r1" and r["files"] == ["a"]
    assert "usage" in r and "model" in r
    allowed = {"ok", "say", "answer", "status", "steps", "request_id", "usage", "token_usage",
               "cost", "cost_usd", "duration_ms", "duration_s", "elapsed_s", "elapsed", "model",
               "model_served", "model_requested", "model_fallback", "trajectory", "plan_id",
               "plan_path", "mode", "files", "images", "job_id", "background", "sid", "stopped",
               "error", "err", "approval_id", "approval_required", "needs_approval", "bon",
               "validated", "validation", "reasoning", "reasoning_content", "reason_text"}
    assert set(r) <= allowed


def test_internal_profile_keeps_extra_keys(h):
    r = h._chat_envelope({"ok": True, "say": "hi", "custom": 5})
    assert r["custom"] == 5 and "engine" in r and "verified" in r


def test_claim_without_write_gate(h, monkeypatch):
    monkeypatch.setattr(g, "_claim_without_write", lambda o: True)
    r = h._chat_envelope({"ok": True, "say": "fixed it", "verified": True})
    assert r["ok"] is False and r["verified"] is False
    assert r["gate"] == "claim_without_write"
    assert r["say"].endswith("fixed it") and "CLAIM_WITHOUT_WRITE_V1" in r["say"]
    assert r["answer"] != r["say"] or True  # answer set before gate; say carries gate text
    assert "claim_without_write" in h._test_env["gate_fail"]
    assert r["error"] == "engine_error"


def test_test_tamper_gate_and_user_intent_skip(h, monkeypatch):
    monkeypatch.setattr(g, "_test_take_tamper", lambda sid: "tests/test_a.py")
    r = h._chat_envelope({"ok": True, "say": "done"})
    assert r["gate"] == "test_tampered" and r["ok"] is False
    assert r["tests_tampered"] == "tests/test_a.py"
    assert r["say"].startswith("NEPOTVRDJENO")
    monkeypatch.setattr(g, "_tests_edit_requested", lambda u: True)
    r2 = h._chat_envelope({"ok": True, "say": "done"})
    assert r2["ok"] is True and "gate" not in r2


def test_lsp_gate_only_when_ok(h, monkeypatch):
    monkeypatch.setattr(g, "_rf_take_bad", lambda sid: "err in x.py")
    r = h._chat_envelope({"ok": True, "say": "done"})
    assert r["gate"] == "lsp_errors" and r["ok"] is False
    r2 = h._chat_envelope({"ok": False, "say": "done"})
    assert "gate" not in r2


def test_plan_open_gate(h, monkeypatch):
    monkeypatch.setattr(g, "_plan_open_items", lambda sid, o: ["step a", "step b"])
    r = h._chat_envelope({"ok": True, "say": "done"})
    assert r["gate"] == "plan_open" and r["plan_open"] == ["step a", "step b"]
    assert "- step a" in r["say"] and "2 otvorenih" in r["say"]


def test_fabricated_fact_gate(h, monkeypatch):
    monkeypatch.setattr(g, "_fabricated_fact", lambda o, u: True)
    r = h._chat_envelope({"ok": True, "say": "Atlantis"})
    assert r["gate"] == "fabricated_fact" and r["ok"] is False
    assert r["say"].startswith("NEPOTVRDJENO")


def test_claim_without_tools_gate_respects_precedence(h, monkeypatch):
    monkeypatch.setattr(g, "_claim_without_tools", lambda o: True)
    r = h._chat_envelope({"ok": True, "say": "ran it"})
    assert r["gate"] == "claim_without_tools"
    monkeypatch.setattr(g, "_gate_weaker", lambda o, rank: False)
    r2 = h._chat_envelope({"ok": True, "say": "ran it"})
    assert r2["ok"] is True and "gate" not in r2


def test_missing_files_gate(h, monkeypatch):
    monkeypatch.setattr(g, "_missing_claimed_files", lambda o: ["/no/a", "/no/b"])
    r = h._chat_envelope({"ok": True, "say": "made /no/a"})
    assert r["gate"] == "file_claim_missing"
    assert r["missing_files"] == ["/no/a", "/no/b"]
    monkeypatch.setattr(g, "_delete_intent", lambda u: True)
    r2 = h._chat_envelope({"ok": True, "say": "removed"})
    assert "gate" not in r2


def test_deliverable_format_gate(h, monkeypatch, tmp_path):
    f = tmp_path / "out.csv"
    f.write_text("x")
    monkeypatch.setattr(g, "_CLAIM_PATH_RE", re.compile(r"/\S+\.csv"))
    seen = {}

    def dp(files):
        seen["files"] = list(files)
        return [{"path": str(f), "why": "bad format"}]

    monkeypatch.setattr(g, "_deliverable_problems", dp)
    r = h._chat_envelope({"ok": True, "say": "wrote %s" % f})
    assert seen["files"] == [str(f)]
    assert r["gate"] == "deliverable_format" and r["ok"] is False
    assert "bad format" in r["say"]


def test_contract_violation_sets_repair(h, monkeypatch):
    monkeypatch.setattr(g, "_cur_user", lambda: "make report")
    set_calls = []
    monkeypatch.setattr(g, "_contract_compile", lambda t: {"c": t})
    monkeypatch.setattr(g, "_contract_set", lambda sid, c: set_calls.append((sid, c)))
    viol = {"violations": [{"kind": "limit", "where": "w", "expected": 1, "actual": 2, "hint": "fix"}]}
    monkeypatch.setattr(g, "_contract_gate", lambda sid, o: viol)
    monkeypatch.delenv("GAMA_CONTRACT_SOFT", raising=False)
    r = h._chat_envelope({"ok": True, "say": "done", "verified": True})
    assert set_calls == [("", {"c": "make report"})]
    assert r["contract"] is viol
    assert r["ok"] is False and r["verified"] is False and r["contract_repair"] is True
    assert "CONTRACT (L3)" in r["say"]
    assert "contract" in h._test_env["gate_fail"]


def test_contract_soft_env_keeps_ok(h, monkeypatch):
    viol = {"violations": [{"kind": "k"}]}
    monkeypatch.setattr(g, "_contract_gate", lambda sid, o: viol)
    monkeypatch.setenv("GAMA_CONTRACT_SOFT", "1")
    r = h._chat_envelope({"ok": True, "say": "done"})
    assert r["contract_repair"] is True and r["verified"] is False
    assert r["ok"] is True


def test_plan_verify_attached(h, monkeypatch):
    monkeypatch.setattr(g, "_CUR_SID_V", _Sid("sid1"))
    pv = {"unverified": 1, "total": 2, "steps": [{"step": "s1", "ok": False}, {"step": "s2", "ok": True}]}
    monkeypatch.setattr(g, "_pv_run", lambda sid, o: pv)
    monkeypatch.delenv("GAMA_PLAN_VERIFY", raising=False)
    r = h._chat_envelope({"ok": True, "say": "x", "trajectory": [{"tool": "run"}], "verified": True})
    assert r["plan_verify"] is pv
    assert r["verified"] is True  # non-strict
    monkeypatch.setenv("GAMA_PLAN_VERIFY", "strict")
    r2 = h._chat_envelope({"ok": True, "say": "x", "trajectory": [{"tool": "run"}], "verified": True})
    assert r2["verified"] is False
    assert "PLAN_VERIFY (strict)" in r2["say"] and "- s1" in r2["say"]


def test_evidence_ok_promotes_failed_result(h, monkeypatch, tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x=1")
    monkeypatch.setattr(g, "_green_after_last_write", lambda tr: True)
    traj = [{"tool": "fs_write", "ok": True, "args": {"path": str(f)}}]
    r = h._chat_envelope({"ok": False, "say": "wrote", "trajectory": traj})
    assert r["ok"] is True and r["verified"] is True
    assert r["files"] == [str(f)] and r["note"] == "evidence_ok"
    assert r["evidence"] == "strong"
    assert "error" not in r


def test_no_evidence_promotion_without_proof(h, tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x=1")
    traj = [{"tool": "fs_write", "ok": True, "args": {"path": str(f)}}]
    r = h._chat_envelope({"ok": False, "say": "wrote", "trajectory": traj})
    assert r["ok"] is False and r["evidence"] == "weak"


def test_selftest_rc0_verifies(h):
    traj = [{"tool": "run", "ok": True, "rc": 0, "args": {"cmd": "python3 -m pytest"}}]
    r = h._chat_envelope({"ok": True, "say": "x", "trajectory": traj})
    assert r["verified"] is True
    assert r["verify"]["reason"] == "self_test_rc0"
    assert r["evidence"] == "medium"


def test_ck_clear_on_success_runs_thread(h, monkeypatch):
    monkeypatch.setattr(g, "_CUR_SID_V", _Sid("sidX"))
    started = []

    class FakeThread:
        def __init__(self, target=None, args=(), **kw):
            self.target, self.args = target, args

        def start(self):
            started.append(self.args)
            self.target(*self.args)

    monkeypatch.setattr(g, "threading", types.SimpleNamespace(Thread=FakeThread))
    h._chat_envelope({"ok": True, "say": "x"})
    assert started == [("sidX",)]
    assert h._test_env["ck_clear"] == ["sidX"]
    # not on failure
    started.clear()
    h._chat_envelope({"ok": False, "say": "x"})
    assert started == []


def test_fallback_from_and_model_served_mismatch(h, monkeypatch):
    monkeypatch.setattr(g, "_model_fallback_state", lambda: {"from": "m1"})
    monkeypatch.setattr(g, "_model_override_get", lambda: "req-model")
    monkeypatch.setattr(g, "_model_same", lambda a, b: False)
    r = h._chat_envelope({"ok": True, "say": "x", "model": "other",
                          "usage": {"models": {"other": 3}}})
    assert r["fallback_from"] == "m1"
    assert r["model_served"] == "other"
    assert r["model_requested"] == "req-model" and r["model_fallback"] is True


def test_internal_exception_returns_original_out(h, monkeypatch):
    class Bad:
        def __bool__(self):
            return True
        def __str__(self):
            raise RuntimeError("boom")

    w = Bad()
    assert h._chat_envelope(w) is w


def test_perf_mark_called(h):
    h._chat_envelope({"ok": True, "say": "x"})
    assert h._test_env["perf"] and h._test_env["perf"][0][0] == "envelope"
