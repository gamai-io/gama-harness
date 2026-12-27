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
