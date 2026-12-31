"""Offline characterization tests for gama_nt3_code_pack and its harness wrapper."""

import json as _real_json
import os as _real_os
import sys
import types

import pytest

sys.path.insert(0, _real_os.path.dirname(_real_os.path.dirname(_real_os.path.dirname(_real_os.path.abspath(__file__)))))

import gama_nt3_code_pack as mod  # noqa: E402


class _Clock:
    def __init__(self, now=100.0):
        self.now = now
        self.calls = 0

    def time(self):
        self.calls += 1
        return self.now


class _Env:
    def __init__(self, values=None):
        self.values = dict(values or {})

    def get(self, name, default=None):
        return self.values.get(name, default)


def _h(tmp_path, *, now=100.0, env=None):
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    clock = _Clock(now)
    h = types.SimpleNamespace(
        json=_real_json,
        os=types.SimpleNamespace(environ=_Env(env)),
        time=clock,
    )
    return h, str(work), clock


def test_empty_output_success_and_failure_shapes_include_allowlist_and_duration(tmp_path):
    h, directory, clock = _h(tmp_path, now=10.0)
    result = mod.nt3_code_pack(h, "", "warning", 0, directory, {"z", "a"}, 9.5, 7)
    assert result == {
        "ok": True,
        "rc": 0,
        "ms": 500,
        "dir": directory,
        "tools": ["a", "z"],
        "token_ttl_s": 600,
        "stdout": "",
        "stdout_truncated": False,
        "via": "code_mode",
        "stderr": "warning",
    }
    assert clock.calls == 1

    failed = mod.nt3_code_pack(h, None, "e", 124, directory, [], 9.0, 1)
    assert failed["ok"] is False and failed["rc"] == 124
    assert failed["stdout"] == "" and failed["stdout_truncated"] is False
    assert failed["stderr"] == "e" and failed["via"] == "code_mode"
    assert failed["dir"] == directory and failed["tools"] == []


def test_timeout_argument_is_forwarded_by_signature_but_does_not_change_pack(tmp_path):
    h, directory, _ = _h(tmp_path, now=20.0)
    first = mod.nt3_code_pack(h, "plain", "", 1, directory, ["b", "a"], 20.0, 0)
    second = mod.nt3_code_pack(h, "plain", "", 1, directory, ["b", "a"], 20.0, 9999)
    assert first == second
    assert first["rc"] == 1 and first["ok"] is False


def test_json_dict_uses_defaults_preserves_fields_and_limits_stderr(tmp_path):
    h, directory, clock = _h(tmp_path, now=12.25)
    payload = {"answer": 3, "ok": "provided", "dir": "provided-dir", "ms": 88, "tools": ["provided"]}
    result = mod.nt3_code_pack(h, _real_json.dumps(payload), "E" * 1601, 9, directory, {"x"}, 10.0, 60)
    assert result == {
        "answer": 3,
        "ok": "provided",
        "dir": "provided-dir",
        "ms": 88,
        "tools": ["provided"],
        "via": "code_mode",
        "rc": 9,
        "stderr": "E" * 1500,
    }
    assert clock.calls == 2  # initial result timing and the dict default expression


def test_json_list_is_wrapped_as_result_and_non_json_line_is_recovered(tmp_path):
    h, directory, _ = _h(tmp_path, now=30.0)
    listed = mod.nt3_code_pack(h, "\n [1, {\"x\": true}] \n", "", 0, directory, ("one",), 29.0, 60)
    assert listed == {
        "ok": True, "rc": 0, "ms": 1000, "dir": directory,
        "tools": ["one"], "token_ttl_s": 600,
        "result": [1, {"x": True}], "via": "code_mode",
    }

    recovered = mod.nt3_code_pack(h, "noise\n{\"value\": 4}\nnot-json", "", 0, directory, [], 30.0, 60)
    assert recovered["value"] == 4
    assert recovered["via"] == "code_mode" and recovered["ok"] is True
    assert recovered["rc"] == 0 and recovered["dir"] == directory and recovered["tools"] == []


def test_output_cap_and_environment_failure_fallback(tmp_path):
    h, directory, _ = _h(tmp_path, now=40.0, env={"GAMA_CODE_MODE_OUTPUT_MAX": "10000"})
    output = "x" * 10001
    result = mod.nt3_code_pack(h, output, "", 0, directory, [], 40.0, 60)
    assert result["stdout_truncated"] is True
    assert result["stdout"].startswith("... [code_mode stdout truncated 1 chars] ...\n")
    assert result["stdout"].endswith("x" * 10000)

    h, directory, _ = _h(tmp_path, now=40.0, env={"GAMA_CODE_MODE_OUTPUT_MAX": "not-an-int"})
    result = mod.nt3_code_pack(h, "short", "", 0, directory, [], 40.0, 60)
    assert result["stdout"] == "short" and result["stdout_truncated"] is False


def test_allowlist_is_sorted_and_path_like_values_are_only_reported(tmp_path):
    h, directory, _ = _h(tmp_path)
    outside = tmp_path.parent / "outside-never-read"
    values = {"../escape", str(outside), "denied", "nested/file"}
    result = mod.nt3_code_pack(h, "", "", 2, directory, values, 100.0, 1)
    assert result["tools"] == sorted(values)
    assert result["dir"] == directory and not outside.exists()


def test_harness_wrapper_forwards_every_argument(monkeypatch):
    import gama_harness as harness

    seen = {}

    def fake_core(*args):
        seen["args"] = args
        return {"sentinel": True}

    monkeypatch.setattr(harness, "_nt3_code_pack_core", fake_core)
    answer = harness._nt3_code_pack("out", "err", 7, "dir", ["t"], 1.5, 33)
    assert answer == {"sentinel": True}
    assert seen["args"][0] is harness
    assert seen["args"][1:] == ("out", "err", 7, "dir", ["t"], 1.5, 33)
