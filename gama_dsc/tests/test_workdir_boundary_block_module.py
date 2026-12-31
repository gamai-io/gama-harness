"""Offline characterization tests for gama_workdir_boundary_block and its wrapper."""

import re
import types

import pytest

import gama_workdir_boundary_block as mod


def _harness(root, allowed=True, log=None, directive_error=None, allowed_error=None):
    calls = []

    def directive_root():
        if directive_error:
            raise directive_error
        return root, "prompt text"

    def target_allowed(target, got_root, txt):
        calls.append((target, got_root, txt))
        if allowed_error:
            raise allowed_error
        return allowed

    return types.SimpleNamespace(
        _workdir_directive_root=directive_root,
        _workdir_target_allowed=target_allowed,
        log=log if log is not None else (lambda *args: None),
        re=re,
        calls=calls,
    )


def test_non_dict_args_and_unknown_names_are_noops(tmp_path):
    h = _harness(str(tmp_path))
    for name in (None, "", "unknown"):
        for args in (None, "", [], {}, {"cmd": "echo /outside"}):
            assert mod.workdir_boundary_block(h, name, args) is None
    assert h.calls == []


def test_missing_directive_root_short_circuits_all_inputs(tmp_path):
    h = _harness("")
    assert mod.workdir_boundary_block(h, "fs_write", {"path": str(tmp_path / "outside")}) is None
    assert h.calls == []


def test_directive_root_present_checks_all_path_field_variants(tmp_path):
    root = str(tmp_path / "work")
    h = _harness(root, allowed=True)
    args = {
        "path": "a",
        "file": "b",
        "filepath": "c",
        "filename": "d",
        "edits": [
            {"path": "e", "file": "f", "filepath": "g"},
            "ignored",
            {},
        ],
    }
    assert mod.workdir_boundary_block(h, "fs_write", args) is None
    assert [item[0] for item in h.calls] == ["a", "b", "c", "d", "e", "f", "g"]
    assert all(item[1:] == (root, "prompt text") for item in h.calls)


def test_false_target_allowed_returns_fixed_denial_and_logs(tmp_path):
    root = str(tmp_path / "work")
    logs = []
    h = _harness(root, allowed=False, log=lambda *args: logs.append(args))
    result = mod.workdir_boundary_block(
        h, "multi_file_edit", {"path": "/outside/a", "edits": [{"file": "/outside/a"}]}
    )
    assert result == {
        "ok": False,
        "gate": "workdir_boundary",
        "denied": "workdir_boundary",
        "err": "WORKDIR_BOUNDARY_V1: radi isključivo u direktoriju %s; odbijen target van njega: /outside/a" % root,
    }
    assert logs == [
        ("WORKDIR_BOUNDARY_V1: blokiran multi_file_edit van %s (targets=/outside/a)" % root[:80], "warn")
    ]


def test_path_fields_apply_to_each_filesystem_write_tool(tmp_path):
    h = _harness(str(tmp_path), allowed=False)
    for name in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file"):
        result = mod.workdir_boundary_block(h, name, {"filename": "/outside/%s" % name})
        assert result["gate"] == "workdir_boundary"
    assert len(h.calls) == 6


@pytest.mark.parametrize("name", ("run", "shell", "bash", "exec", "sandbox_shell", "gama_shell"))
def test_shell_write_command_extracts_paths_and_ignores_special_paths(tmp_path, name):
    h = _harness(str(tmp_path), allowed=False)
    result = mod.workdir_boundary_block(h, name, {"command": "touch /outside/a; echo /dev/null; rm /proc/x"})
    assert result["denied"] == "workdir_boundary"
    assert [item[0] for item in h.calls] == ["/outside/a"]


def test_shell_read_only_command_and_missing_command_are_noops(tmp_path):
    h = _harness(str(tmp_path), allowed=False)
    assert mod.workdir_boundary_block(h, "run", {"cmd": "printf /outside/a"}) is None
    assert mod.workdir_boundary_block(h, "run", {}) is None
    assert h.calls == []


def test_allowed_and_prompt_exception_paths_return_none(tmp_path):
    root = str(tmp_path)
    assert mod.workdir_boundary_block(_harness(root, allowed=True), "fs_write", {"path": "/outside"}) is None
    assert mod.workdir_boundary_block(_harness(root, directive_error=RuntimeError("root")), "fs_write", {}) is None
    assert mod.workdir_boundary_block(_harness(root, allowed_error=RuntimeError("target")), "fs_write", {"path": "/outside"}) is None


def test_denial_deduplicates_and_truncates_targets(tmp_path):
    root = str(tmp_path)
    long_target = "/outside/" + ("x" * 180)
    logs = []
    h = _harness(root, allowed=False, log=lambda *args: logs.append(args))
    result = mod.workdir_boundary_block(
        h, "fs_write", {"path": long_target, "file": long_target, "filepath": "/outside/second"}
    )
    expected_targets = (long_target + ", /outside/second")[:160]
    assert result["err"].endswith(expected_targets)
    assert logs[0][0].endswith("targets=" + expected_targets + ")")


def test_log_error_is_swallowed(tmp_path):
    h = _harness(str(tmp_path), allowed=False, log=lambda *args: (_ for _ in ()).throw(RuntimeError("log")))
    assert mod.workdir_boundary_block(h, "fs_write", {"path": "/outside"}) is None


def test_harness_wrapper_forwards_and_preserves_return_shapes(monkeypatch):
    import gama_harness as harness

    seen = []
    shapes = ({"ok": False}, None, "sentinel")

    for expected in shapes:
        def fake_core(harness_obj, name, args, expected=expected):
            seen.append((harness_obj, name, args))
            return expected

        monkeypatch.setattr(harness, "_workdir_boundary_block_core", fake_core)
        args = {"path": "/outside"}
        assert harness._workdir_boundary_block("fs_write", args) is expected
        assert seen[-1][0] is harness
        assert seen[-1][1:] == ("fs_write", args)
