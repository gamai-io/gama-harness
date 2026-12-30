# -*- coding: utf-8 -*-
"""PERM_SYMLINK_SAFE_V1: permission rule store must not follow symlinks."""
import json
import os
import pathlib

import gama_permissions as gp


def test_add_rule_rejects_symlinked_gama_dir(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    proj.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    os.symlink(str(outside), str(proj / ".gama"))
    monkeypatch.chdir(proj)
    r = gp.add_rule("shell", "git *", "allow", scope="project")
    assert r["ok"] is False
    assert not (outside / "permissions.json").exists()


def test_add_rule_rejects_symlinked_file(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    (proj / ".gama").mkdir(parents=True)
    target = tmp_path / "victim.json"
    target.write_text('{"rules": []}', encoding="utf-8")
    os.symlink(str(target), str(proj / ".gama" / "permissions.json"))
    monkeypatch.chdir(proj)
    r = gp.add_rule("shell", "git *", "allow", scope="project")
    assert r["ok"] is False
    assert json.loads(target.read_text(encoding="utf-8")) == {"rules": []}


def test_add_remove_rule_roundtrip_mode(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    proj.mkdir()
    monkeypatch.chdir(proj)
    r = gp.add_rule("shell", "git status*", "allow", scope="project")
    assert r["ok"] is True and r["path"] == str(proj / ".gama" / "permissions.json")
    p = proj / ".gama" / "permissions.json"
    assert p.exists() and (p.stat().st_mode & 0o777) == 0o600
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["rules"][0]["resource"] == "git status*"
    rm = gp.remove_rule("shell", "git status*", scope="project")
    assert rm["ok"] is True and rm["removed"] == 1
    assert json.loads(p.read_text(encoding="utf-8"))["rules"] == []


def test_remove_rule_does_not_follow_symlink(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    (proj / ".gama").mkdir(parents=True)
    target = tmp_path / "victim.json"
    target.write_text('{"rules":[{"action":"shell","resource":"x","effect":"allow"}]}', encoding="utf-8")
    os.symlink(str(target), str(proj / ".gama" / "permissions.json"))
    monkeypatch.chdir(proj)
    rm = gp.remove_rule("shell", "x", scope="project")
    assert rm["ok"] is True and rm["removed"] == 0
    assert "x" in target.read_text(encoding="utf-8")
