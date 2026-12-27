from __future__ import annotations

import os
from pathlib import Path

import gama_memory_bank as mb


def test_init_is_idempotent(tmp_path: Path):
    first = mb.init_memory_bank(tmp_path)
    second = mb.init_memory_bank(tmp_path)
    assert first["ok"] and len(first["created"]) == 5
    assert second["ok"] and second["created"] == []
    assert set(second["skipped"]) == set(mb.MEMORY_FILES)


def test_update_replace_append_and_redaction(tmp_path: Path):
    mb.init_memory_bank(tmp_path)
    replaced = mb.update_memory_bank(tmp_path, "progress.md", "token=secret sk-12345678 password: hunter2")
    assert replaced["ok"]
    appended = mb.update_memory_bank(tmp_path, "progress.md", "github_pat_12345678", mode="append")
    assert appended["ok"]
    text = (tmp_path / ".gama/memory-bank/progress.md").read_text()
    assert "[REDACTED]" in text
    assert "secret" not in text and "hunter2" not in text
    assert "## Update " in text


def test_path_traversal_and_unknown_name_rejected(tmp_path: Path):
    assert not mb.update_memory_bank(tmp_path, "../bad.md", "x")["ok"]
    assert not mb.update_memory_bank(tmp_path, "unknown.txt", "x")["ok"]


def test_symlink_rejected(tmp_path: Path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / ".gama").symlink_to(outside, target_is_directory=True)
    assert not mb.init_memory_bank(tmp_path)["ok"]


def test_focus_set_get_and_prompt(tmp_path: Path):
    mb.init_memory_bank(tmp_path)
    result = mb.set_focus(tmp_path, "Ship feature", ["gama_memory_bank.py"], ["run tests"])
    assert result["ok"]
    focus = mb.get_focus(tmp_path)
    assert focus["task"] == "Ship feature"
    assert focus["files"] == ["gama_memory_bank.py"]
    assert focus["next_steps"] == ["run tests"]
    block = mb.prompt_block(tmp_path, max_chars=120)
    assert len(block) <= 120 and "Memory Bank" in block


def test_read_cap(tmp_path: Path):
    mb.init_memory_bank(tmp_path)
    mb.update_memory_bank(tmp_path, "projectbrief.md", "x" * 1000)
    result = mb.read_memory_bank(tmp_path, max_chars=80)
    assert result["ok"]
    assert len(result["combined"]) <= 80
