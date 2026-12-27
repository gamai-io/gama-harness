# -*- coding: utf-8 -*-
import json
from pathlib import Path

import gama_plugin_sdk as sdk
import gama_plugins as legacy


def _write_plugin(root: Path, name: str, manifest: dict):
    d = root / name
    d.mkdir(parents=True)
    (d / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    return d


def test_legacy_and_canonical_plugin_manifest_unified(tmp_path):
    _write_plugin(tmp_path, "legacyplugin", {
        "name": "legacyplugin", "version": "0.1.0",
        "hooks": [{"event": "before_tool", "cmd": "hook.py"}]})
    _write_plugin(tmp_path, "canon", {
        "apiVersion": "1", "name": "canon", "version": "1.0.0",
        "description": "canonical test plugin", "hotReload": True,
        "permissions": {"net": False, "self_sandbox": False},
        "tools": [{"name": "echo", "description": "Echo text",
                   "parameters": {"type": "object", "properties": {}},
                   "command": ["python3", "tool.py"], "side_effect": "read", "timeout_s": 10}],
        "hooks": [{"event": "session_start", "cmd": "hook.py"}]})
    rep = legacy.validate(plugins_dir=str(tmp_path))
    assert rep["ok"] and len(rep["plugins"]) == 2
    by = {p["name"]: p for p in rep["plugins"]}
    assert by["legacyplugin"]["schema"] == "legacy-hooks" and by["legacyplugin"]["legacy"] is True
    assert by["legacyplugin"]["tool_count"] == 0
    assert rep.get("warnings")  # legacy warning
    assert by["canon"]["schema"] == "canonical" and by["canon"]["legacy"] is False
    assert by["canon"]["tool_count"] == 1 and by["canon"]["hotReload"] is True
    assert by["canon"]["permissions"]["net"] is False
    c = sdk.check_plugin(str(tmp_path / "legacyplugin"))
    assert c["ok"] and c["legacy"] is True and c["schema"] == "legacy-hooks"
    c2 = sdk.check_plugin(str(tmp_path / "canon"))
    assert c2["ok"] and c2["schema"] == "canonical" and c2["tool_count"] == 1


def test_plugin_manifest_validation_rejects_bad_canonical(tmp_path):
    mf = {"apiVersion": "1", "name": "bad", "version": "1.0.0", "description": "d",
          "hotReload": "yes", "tools": [{"name": "t", "description": "d",
                                         "parameters": {"type": "object"}, "command": ["x.py"]}],
          "hooks": [{"event": "nope", "cmd": "../escape.py"}]}
    canon, errs, warnings = sdk.canonical_manifest(mf, dirname="bad")
    assert errs and any("hotReload" in e for e in errs)
    assert any("event invalid" in e for e in errs)
    assert any("safe relative" in e or "unsafe path" in e or "cmd" in e for e in errs)
    # path traversal is rejected by safe path helper
    assert not sdk.is_safe_rel_path("../escape.py")
    # legacy normalization fills canonical metadata
    c, e, w = sdk.canonical_manifest({"name": "old", "version": "0.1", "hooks": []})
    assert not e and c["apiVersion"] == "1" and c["schema"] == "legacy-hooks" and w
