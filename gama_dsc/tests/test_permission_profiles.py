import os
import pytest
import gama_permission_profiles as pp


def test_all_profiles_and_checks():
    for mode in ("plan", "ask", "acceptEdits", "yolo", "default"):
        p = pp.get_profile(mode)
        assert os.path.isabs(p["fs_roots"][0])
    p = pp.get_profile("plan", {"fs_roots": [os.getcwd()]})
    assert pp.check_tool(p, "fs_read", {"path": os.path.join(os.getcwd(), "x")})["effect"] == "allow"
    assert pp.check_tool(p, "fs_write", {"path": os.path.join(os.getcwd(), "x")})["effect"] == "deny"
    assert pp.check_tool(p, "shell")["effect"] == "deny"
    assert pp.check_tool(p, "mail")["effect"] == "deny"
    assert pp.check_tool(p, "web_search")["effect"] == "deny"
    assert pp.check_tool(p, "fs_read", {"path": "/etc/passwd"})["effect"] == "deny"


def test_child_no_escalation_and_env():
    p = pp.get_profile("acceptEdits", {"fs_roots": [os.getcwd()]})
    c = pp.child_profile(p, "subagent", {"network": True, "fs_roots": ["/"]})
    assert not c["network"] and c["fs_roots"] == p["fs_roots"]
    assert pp.to_env(c)["GAMA_SANDBOX_LEVEL"] == "workspace"


def test_validation():
    with pytest.raises(ValueError): pp.get_profile("default", {"timeout_s": 1})
    with pytest.raises(ValueError): pp.get_profile("default", {"fs_roots": ["../escape"]})


def test_profile_context_gate_and_modes_integration():
    import gama_permission_modes as pm
    import gama_permission_profiles as pp
    p = pp.get_profile("plan", {"fs_roots": [os.getcwd()]})
    tok = pp.set_active_profile(p)
    try:
        assert pm.apply_profile_gate("sid", "fs_write", {"path": os.path.join(os.getcwd(), "x")})["effect"] == "deny"
        assert pm.apply_profile_gate("sid", "shell", {})["effect"] == "deny"
        assert pm.apply_profile_gate("sid", "web_search", {})["effect"] == "deny"
        c = pm.child_profile_for_sid("sid", parent_profile=p, kind="subagent",
                                     overrides={"network": True, "write": True})
        assert c["network"] is False and c["write"] is False
        c2 = pm.child_profile_for_sid("sid", parent_profile=p, kind="plugin")
        assert c2["network"] is False
        assert pm.child_profile_for_sid("sid", parent_profile=p, kind="plugin", overrides={"network": True})["network"] is False
    finally:
        pp.reset_active_profile(tok)
    assert pp.get_active_profile() is None


def test_harness_exec_tool_profile_gate_everywhere(monkeypatch):
    import gama_harness as g
    import gama_permissions as gp
    monkeypatch.setenv("GAMA_PERMISSION_MODE", "yolo")
    monkeypatch.setattr(gp, "check", lambda *a, **k: {"effect": "allow", "action": "tool",
                                                       "resource": "", "rule": None})
    p = pp.get_profile("plan", {"fs_roots": [os.getcwd()]})
    tok = pp.set_active_profile(p)
    try:
        r = g.exec_tool_hooks("fs_write", {"path": os.path.join(os.getcwd(), "x_pg_never"), "content": "x"})
        assert r.get("ok") is False
        assert r.get("profile", {}).get("reason") == "write_profile"
        r2 = g.exec_tool_hooks("web_search", {"query": "x"})
        assert r2.get("ok") is False and r2.get("profile", {}).get("reason") == "network_disabled"
    finally:
        pp.reset_active_profile(tok)
    assert not os.path.exists(os.path.join(os.getcwd(), "x_pg_never"))
