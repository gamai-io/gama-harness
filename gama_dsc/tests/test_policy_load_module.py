"""Offline characterization tests for gama_policy_load.policy_load and the harness wrapper."""
import json
import os
import re
import threading
import types
from pathlib import Path

import gama_policy_load

DEFAULT = {
    "version": 1,
    "rules": [],
    "deny": ["rm -rf"],
    "ask": [],
    "allow_read": True,
    "read_tools": ["read_file", "ls"],
}


def make_h(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    proj.mkdir()
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(proj))
    h = types.SimpleNamespace()
    h.POLICY_FILE = str(tmp_path / "policy.json")
    h._POLICY = {}
    h._POLICY_DEFAULT = json.loads(json.dumps(DEFAULT))
    h._POLICY_ERR = {"v": ""}
    h._POLICY_LOCK = threading.RLock()
    h._POLICY_MTIME = {"v": None}
    h.json = json
    h.os = os
    h.proj = proj
    return h


def write(h, obj):
    Path(h.POLICY_FILE).write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")


def write_proj(h, obj):
    d = h.proj / ".gama"
    d.mkdir(exist_ok=True)
    (d / "policy.json").write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")


def test_missing_file_uses_default(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    out = gama_policy_load.policy_load(h)
    assert out is h._POLICY
    assert out == DEFAULT
    assert h._POLICY_ERR["v"] == ""
    assert h._POLICY_MTIME["v"] == (None, str(h.proj / ".gama" / "policy.json"), None) or \
        h._POLICY_MTIME["v"][0] is None


def test_valid_json_load_and_shapes(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, {
        "version": 3,
        "rules": [
            {"tool": " bash ", "pattern": "", "decision": "ALLOW"},
            {"tool": "x", "decision": "maybe"},
            {"tool": "", "decision": "deny"},
            "junk",
        ],
        "deny": ["a", "  ", "b"],
        "ask": ["c"],
        "allow_read": False,
        "read_tools": ["r1"],
    })
    out = gama_policy_load.policy_load(h)
    assert out == {
        "version": 3,
        "rules": [{"tool": "bash", "pattern": "*", "decision": "allow"}],
        "deny": ["a", "b"],
        "ask": ["c"],
        "allow_read": False,
        "read_tools": ["r1"],
    }
    assert h._POLICY_ERR["v"] == ""
    assert set(out) == {"version", "rules", "deny", "ask", "allow_read", "read_tools"}


def test_empty_object_uses_default_read_tools(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, {})
    out = gama_policy_load.policy_load(h)
    assert out["read_tools"] == ["read_file", "ls"]
    assert out["version"] == 1 and out["allow_read"] is True
    assert out["deny"] == [] and out["rules"] == []


def test_corrupt_json_sets_error_and_default(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, "{not json")
    out = gama_policy_load.policy_load(h)
    assert h._POLICY_ERR["v"].startswith("policy.json: ")
    assert len(h._POLICY_ERR["v"]) <= len("policy.json: ") + 160
    assert out == DEFAULT


def test_non_object_json_error(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, "[1, 2]")
    out = gama_policy_load.policy_load(h)
    assert h._POLICY_ERR["v"] == "policy.json nije objekat; koristim default"
    assert out == DEFAULT


def test_default_not_mutated_and_independent(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    out = gama_policy_load.policy_load(h)
    out["deny"].append("zzz")
    assert h._POLICY_DEFAULT["deny"] == ["rm -rf"]


def test_schema_error_falls_back_to_default(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, {"version": "abc"})
    out = gama_policy_load.policy_load(h)
    assert out == DEFAULT
    assert h._POLICY_ERR["v"].startswith("policy.json sema: ")


def test_mtime_cache_skips_reload(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, {"deny": ["a"]})
    gama_policy_load.policy_load(h)
    key = h._POLICY_MTIME["v"]
    assert key is not None
    h._POLICY["marker"] = 1  # survives only if no reload happens
    out = gama_policy_load.policy_load(h)
    assert out is h._POLICY and out["marker"] == 1
    # content change with identical mtime is not picked up
    st = os.stat(h.POLICY_FILE)
    write(h, {"deny": ["b"]})
    os.utime(h.POLICY_FILE, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert gama_policy_load.policy_load(h)["deny"] == ["a"]


def test_mtime_change_reloads(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, {"deny": ["a"]})
    gama_policy_load.policy_load(h)
    write(h, {"deny": ["b"]})
    st = os.stat(h.POLICY_FILE)
    os.utime(h.POLICY_FILE, (st.st_atime + 10, st.st_mtime + 10))
    assert gama_policy_load.policy_load(h)["deny"] == ["b"]


def test_force_reload(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, {"deny": ["a"]})
    gama_policy_load.policy_load(h)
    st = os.stat(h.POLICY_FILE)
    write(h, {"deny": ["b"]})
    os.utime(h.POLICY_FILE, ns=(st.st_atime_ns, st.st_mtime_ns))
    out = gama_policy_load.policy_load(h, force=True)
    assert out["deny"] == ["b"]
    assert "marker" not in out


def test_project_policy_merge(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, {
        "rules": [{"tool": "g", "pattern": "p", "decision": "deny"}],
        "deny": ["a"], "ask": ["x"], "read_tools": ["r"],
    })
    write_proj(h, {
        "rules": [{"tool": "pj", "decision": "ask"}],
        "deny": ["a", "b"], "ask": ["y", "x"], "read_tools": ["r", "r2"],
    })
    out = gama_policy_load.policy_load(h)
    assert out["rules"] == [
        {"tool": "g", "pattern": "p", "decision": "deny"},
        {"tool": "pj", "pattern": "*", "decision": "ask"},
    ]
    assert out["deny"] == ["a", "b"]
    assert out["ask"] == ["x", "y"]
    assert out["read_tools"] == ["r", "r2"]
    assert h._POLICY_ERR["v"] == ""


def test_corrupt_project_policy_ignored_with_error(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, {"deny": ["a"]})
    write_proj(h, "{bad")
    out = gama_policy_load.policy_load(h)
    assert out["deny"] == ["a"]
    assert h._POLICY_ERR["v"].startswith("project policy: ")


def test_combined_errors_joined(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, "{bad")
    write_proj(h, "{bad")
    gama_policy_load.policy_load(h)
    err = h._POLICY_ERR["v"]
    assert err.startswith("policy.json: ") and " | project policy: " in err


def test_project_cache_key_changes(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    write(h, {"deny": ["a"]})
    gama_policy_load.policy_load(h)
    write_proj(h, {"deny": ["p"]})
    assert gama_policy_load.policy_load(h)["deny"] == ["a", "p"]


def test_lock_is_held_during_load_and_released(tmp_path, monkeypatch):
    events = []

    class SpyLock:
        def __enter__(self):
            events.append("enter")

        def __exit__(self, *a):
            events.append("exit")
            return False

    h = make_h(tmp_path, monkeypatch)
    h._POLICY_LOCK = SpyLock()
    gama_policy_load.policy_load(h)
    gama_policy_load.policy_load(h)  # cached path also locks
    assert events == ["enter", "exit", "enter", "exit"]


def test_lock_released_on_exception(tmp_path, monkeypatch):
    h = make_h(tmp_path, monkeypatch)
    h._POLICY_DEFAULT = None  # forces TypeError inside locked region (missing file -> deepcopy default)
    try:
        gama_policy_load.policy_load(h)
    except Exception:
        pass
    assert h._POLICY_LOCK.acquire(blocking=False)
    h._POLICY_LOCK.release()


def test_wrapper_forwards_force():
    src = (Path(__file__).resolve().parents[2] / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_policy_load import policy_load as _policy_load_core" in src
    assert re.search(
        r"def _policy_load\(force=False\):\n\s+return _policy_load_core\(sys\.modules\[__name__\], force=force\)",
        src,
    )


def test_wrapper_pattern_with_fake_core(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(gama_policy_load, "policy_load", lambda h, force=False: calls.append((h, force)) or "ok")
    ns = types.SimpleNamespace()
    assert gama_policy_load.policy_load(ns, force=True) == "ok"
    assert calls == [(ns, True)]
