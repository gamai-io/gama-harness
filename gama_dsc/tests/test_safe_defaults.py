# -*- coding: utf-8 -*-
"""SAFE_DEFAULT_2181: public/desktop default permission mode and docs checks."""
from pathlib import Path

import gama_permission_modes as pm

ROOT = Path(__file__).resolve().parents[2]


def test_public_desktop_defaults_to_accept_edits(monkeypatch):
    monkeypatch.delenv("GAMA_PERMISSION_MODE", raising=False)
    monkeypatch.delenv("GAMA_DEFAULT_PERMISSION_MODE", raising=False)
    monkeypatch.setenv("GAMA_PROFILE", "external")
    monkeypatch.delenv("GAMA_PRODUCT_STRICT", raising=False)
    assert pm.current_mode("") == "acceptEdits"
    assert pm.current_profile("")["permission_mode"] == "acceptEdits"
    assert pm.apply_mode("acceptEdits", "shell", {}, {"effect": "allow"})["effect"] == "ask"
    assert pm.apply_mode("acceptEdits", "fs_write", {}, {"effect": "allow"})["effect"] == "allow"


def test_explicit_env_and_default_override(monkeypatch):
    monkeypatch.setenv("GAMA_PROFILE", "external")
    monkeypatch.setenv("GAMA_PERMISSION_MODE", "yolo")
    assert pm.current_mode("") == "yolo"
    monkeypatch.delenv("GAMA_PERMISSION_MODE")
    monkeypatch.setenv("GAMA_DEFAULT_PERMISSION_MODE", "ask")
    assert pm.current_mode("") == "ask"
    monkeypatch.setenv("GAMA_DEFAULT_PERMISSION_MODE", "yolo")
    assert pm.current_mode("") == "yolo"


def test_per_session_mode_beats_default(monkeypatch):
    monkeypatch.delenv("GAMA_PERMISSION_MODE", raising=False)
    monkeypatch.setenv("GAMA_PROFILE", "external")
    pm.set_mode("safe-default-test-sid", "plan")
    try:
        assert pm.current_mode("safe-default-test-sid") == "plan"
    finally:
        pm.clear_mode("safe-default-test-sid")


def test_ui_default_selected_and_docs(monkeypatch):
    html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
    assert '<option value="acceptEdits" selected>Accept edits</option>' in html
    app = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
    assert 'var cur = sel ? sel.value : "acceptEdits";' in app
    sec = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "2.18.x" in sec and "acceptEdits" in sec
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "default `acceptEdits`" in readme


def test_public_and_strict_and_frozen_defaults(monkeypatch):
    monkeypatch.delenv("GAMA_PERMISSION_MODE", raising=False)
    monkeypatch.delenv("GAMA_DEFAULT_PERMISSION_MODE", raising=False)
    monkeypatch.delenv("GAMA_PRODUCT_STRICT", raising=False)
    monkeypatch.setenv("GAMA_PROFILE", "general")
    monkeypatch.setenv("GAMA_PUBLIC", "1")
    assert pm.current_mode("") == "acceptEdits"
    monkeypatch.setenv("GAMA_PRODUCT_STRICT", "1")
    assert pm.current_mode("") == "default"
    monkeypatch.delenv("GAMA_PRODUCT_STRICT")
    monkeypatch.setenv("GAMA_PROFILE", "external")
    monkeypatch.setenv("GAMA_PERMISSION_MODE", "default")
    assert pm.current_mode("") == "default"


def test_accept_edits_profile_prompts_network_and_mcp(monkeypatch):
    monkeypatch.delenv("GAMA_PERMISSION_MODE", raising=False)
    monkeypatch.setenv("GAMA_PROFILE", "external")
    import gama_permission_modes as pm
    import gama_permission_profiles as pp
    prof = pm.current_profile("")
    assert prof["permission_mode"] == "acceptEdits"
    assert pp.check_tool(prof, "web_search", {"query": "x"})["effect"] == "ask"
    assert pp.check_tool(prof, "shell", {"cmd": "pytest -q"})["effect"] == "ask"
    assert pp.check_tool(prof, "fs_write", {"path": str(ROOT / "x.py")})["effect"] == "allow"


def test_config_does_not_pin_rules_only_for_external(monkeypatch):
    import gama_config as gc
    e = {"GAMA_PROFILE": "external", "GAMA_PUBLIC": "1"}
    s = gc.Settings.from_env(e)
    assert s.permission_mode == "acceptEdits"
    s2 = gc.Settings.from_env({"GAMA_PROFILE": "external", "GAMA_PERMISSION_MODE": "yolo"})
    assert s2.permission_mode == "yolo"
    s3 = gc.Settings.from_env({"GAMA_PROFILE": "external", "GAMA_DEFAULT_PERMISSION_MODE": "ask"})
    assert s3.permission_mode == "ask"
