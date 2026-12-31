"""Offline characterization tests for stream_meta_from_res and its harness wrapper."""

import types

import pytest

import gama_harness as g
import gama_stream_meta_from_res as mod


def _harness(external):
    return types.SimpleNamespace(_external_profile=lambda: external)


def test_none_non_dict_and_empty_results_have_only_say():
    for result in (None, [], "text", 0, False, {}):
        assert mod.stream_meta_from_res(_harness(False), result) == {"say": ""}


def test_base_fields_preserve_values_and_say_is_stringified():
    result = {
        "ok": False,
        "steps": 0,
        "engine": ["engine"],
        "fastpath": True,
        "provider": {"name": "provider"},
        "verified": False,
        "request_id": 0,
        "usage": [1, 2],
        "error": "",
        "plan_id": 17,
        "plan_path": False,
        "mode": {"kind": "mode"},
        "say": 123,
    }
    assert mod.stream_meta_from_res(_harness(False), result) == {
        "ok": False,
        "steps": 0,
        "engine": ["engine"],
        "fastpath": True,
        "provider": {"name": "provider"},
        "verified": False,
        "request_id": 0,
        "usage": [1, 2],
        "error": "",
        "plan_id": 17,
        "plan_path": False,
        "mode": {"kind": "mode"},
        "say": "123",
    }


def test_missing_and_none_base_fields_are_omitted_but_false_values_remain():
    result = {
        "ok": None,
        "steps": None,
        "engine": None,
        "fastpath": None,
        "provider": None,
        "verified": False,
        "request_id": None,
        "usage": None,
        "error": None,
        "plan_id": None,
        "plan_path": None,
        "mode": None,
        "say": None,
    }
    assert mod.stream_meta_from_res(_harness(False), result) == {
        "verified": False,
        "say": "",
    }


@pytest.mark.parametrize("external", [True, False, None])
def test_external_profile_truthiness_controls_public_field_filter(external):
    result = {
        "ok": True,
        "steps": 2,
        "engine": "ignored externally",
        "fastpath": "ignored externally",
        "provider": "ignored externally",
        "verified": True,
        "request_id": "req",
        "usage": {"total_tokens": 9},
        "error": "problem",
        "plan_id": "plan",
        "plan_path": "/tmp/plan",
        "mode": "write",
        "status": "not in the base key list",
        "say": "answer",
        "gate": "blocked",
        "gate_rank": 3,
        "truth": {"gate": "blocked", "rank": 3, "gates": [{"name": "g", "rank": 3}]},
    }
    out = mod.stream_meta_from_res(_harness(external), result)
    if external:
        assert out == {
            "ok": True,
            "steps": 2,
            "verified": True,
            "request_id": "req",
            "usage": {"total_tokens": 9},
            "error": "problem",
            "say": "answer",
            "plan_id": "plan",
            "plan_path": "/tmp/plan",
            "mode": "write",
        }
    else:
        assert out["engine"] == "ignored externally"
        assert out["fastpath"] == "ignored externally"
        assert out["provider"] == "ignored externally"
        assert out["gate"] == "blocked"
        assert out["gate_rank"] == 3
        assert out["truth"] == {"n": 1, "gates": [{"name": "g", "rank": 3}], "gate": "blocked", "rank": 3}
        assert "status" not in out


def test_external_profile_exception_falls_back_to_internal_shape():
    calls = []

    def raises():
        calls.append("called")
        raise RuntimeError("profile unavailable")

    result = {"engine": "engine", "say": "answer", "gate": "gate", "gate_rank": "4"}
    assert mod.stream_meta_from_res(types.SimpleNamespace(_external_profile=raises), result) == {
        "engine": "engine",
        "say": "answer",
        "gate": "gate",
        "gate_rank": 4,
    }
    assert calls == ["called"]


@pytest.mark.parametrize(
    ("gate", "gate_rank", "expected"),
    [
        (None, None, {}),
        ("", True, {}),
        (0, False, {}),
        ("gate", "7", {"gate": "gate", "gate_rank": 7}),
        (123, 8.9, {"gate": "123", "gate_rank": 8}),
    ],
)
def test_gate_values_are_independently_coerced(gate, gate_rank, expected):
    result = mod.stream_meta_from_res(_harness(False), {"gate": gate, "gate_rank": gate_rank})
    assert result == {"say": "", **expected}


def test_truth_summary_filters_entries_caps_at_eight_and_coerces_ranks():
    gates = [{"name": i, "rank": i} for i in range(10)]
    result = {"truth": {"gates": gates, "gate": "truth-gate", "rank": "6"}}
    assert mod.stream_meta_from_res(_harness(False), result) == {
        "say": "",
        "truth": {
            "n": 10,
            "gates": [{"name": str(i) if i else "", "rank": i} for i in range(8)],
            "gate": "truth-gate",
            "rank": 6,
        },
    }


def test_truth_summary_malformed_gate_entry_is_swallowed():
    result = {"truth": {"gates": [{"name": "good", "rank": 1}, {"name": "bad", "rank": "nope"}]}}
    assert mod.stream_meta_from_res(_harness(False), result) == {"say": ""}


def test_truth_summary_omits_falsey_optional_values_and_bool_rank():
    result = {"truth": {"gates": [{"name": 0, "rank": False}, {"rank": 2}], "gate": 0, "rank": True}}
    assert mod.stream_meta_from_res(_harness(False), result) == {
        "say": "",
        "truth": {"n": 2, "gates": [{"name": "", "rank": 0}, {"name": "", "rank": 2}]},
    }


def test_nested_meta_usage_model_choices_content_and_extra_keys_are_ignored():
    result = {
        "meta": {"ok": "nested"},
        "usage": {"prompt_tokens": 1},
        "model": "model",
        "choices": [{"message": {"content": "content"}}],
        "content": "content",
        "unexpected": "extra",
    }
    assert mod.stream_meta_from_res(_harness(False), result) == {"usage": {"prompt_tokens": 1}, "say": ""}


def test_harness_wrapper_forwards_result_to_extracted_core(monkeypatch):
    seen = []
    sentinel = {"forwarded": True}

    def fake_core(harness, result):
        seen.append((harness, result))
        return sentinel

    monkeypatch.setattr(g, "_stream_meta_from_res_core", fake_core)
    result = {"say": "wrapper input"}
    assert g._stream_meta_from_res(result) is sentinel
    assert seen == [(g, result)]
